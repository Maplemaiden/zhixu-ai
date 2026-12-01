<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue';
import { api } from '../api';
import { renderRichText } from '../utils/renderRichText';

const props = defineProps({
  enabled: Boolean,
  contextKey: String,
  contextTitle: String,
  methodId: { type: String, default: 'course' },
  section: { type: Number, default: null },
  sectionLabel: String,
  bottomReserve: { type: Number, default: 72 },
  canListen: Boolean,
  speaking: Boolean,
  paused: Boolean,
  line: String,
  backendOk: Boolean,
});
const emit = defineEmits(['hide', 'listen', 'stop']);
const POSITION = 'zhixu_mobile_spirit_position_v1';
const SIZE = 48;
const GAP = 8;
const inputEl = ref(null);
const dialog = ref(null);
const open = ref(false);
const saved = ref(null);
const live = ref(null);
const dragging = ref(false);
const viewport = ref({ x: 0, y: 0, w: window.innerWidth, h: window.innerHeight });
const question = ref('');
const reply = ref('');
const error = ref('');
const loading = ref(false);
let request = null;
let gesture = null;
let suppressClick = false;
let suppressTimer;
let ownsPlayback = false;

function toggleListening() {
  if (!props.speaking) ownsPlayback = true;
  emit('listen');
}
function stopListening() {
  ownsPlayback = false;
  emit('stop');
}

function updateViewport() {
  const v = window.visualViewport;
  viewport.value = { x: v?.offsetLeft ?? 0, y: v?.offsetTop ?? 0, w: v?.width ?? window.innerWidth, h: v?.height ?? window.innerHeight };
}
function clamp(p) {
  const { x, y, w, h } = viewport.value;
  return {
    x: Math.round(Math.min(x + Math.max(GAP, w - SIZE - GAP), Math.max(x + GAP, p.x))),
    y: Math.round(Math.min(y + Math.max(GAP, h - SIZE - props.bottomReserve - GAP), Math.max(y + GAP, p.y))),
  };
}
const dockPosition = computed(() => clamp(live.value ?? saved.value ?? { x: Infinity, y: Infinity }));
const dockStyle = computed(() => ({ left: `${dockPosition.value.x}px`, top: `${dockPosition.value.y}px` }));
const sheetStyle = computed(() => {
  const { x, y, w, h } = viewport.value;
  return { left: `${x}px`, top: `${y}px`, width: `${w}px`, height: `${h}px` };
});

function down(e) {
  if (!e.isPrimary || e.button !== 0 || gesture) return;
  gesture = { id: e.pointerId, x: e.clientX, y: e.clientY, start: dockPosition.value };
  e.currentTarget.setPointerCapture(e.pointerId);
}
function move(e) {
  if (gesture?.id !== e.pointerId) return;
  const dx = e.clientX - gesture.x, dy = e.clientY - gesture.y;
  if (!dragging.value && Math.hypot(dx, dy) < 7) return;
  dragging.value = true;
  live.value = clamp({ x: gesture.start.x + dx, y: gesture.start.y + dy });
}
function finish(e, commit = false) {
  if (!gesture || (e && gesture.id !== e.pointerId)) return;
  if (dragging.value) {
    if (commit && live.value) {
      saved.value = live.value;
      try { localStorage.setItem(POSITION, JSON.stringify(saved.value)); } catch { /* local storage optional */ }
    }
    suppressClick = true;
    clearTimeout(suppressTimer);
    suppressTimer = setTimeout(() => { suppressClick = false; }, 0);
  }
  gesture = null;
  dragging.value = false;
  live.value = null;
}
function expand(e) {
  if (suppressClick && e.detail !== 0) return;
  if (dialog.value && !dialog.value.open) {
    dialog.value.showModal();
    open.value = true;
  }
}
function close() {
  if (dialog.value?.open) dialog.value.close();
  open.value = false;
}
function resetConversation() {
  request?.abort(); request = null;
  question.value = ''; reply.value = ''; error.value = ''; loading.value = false;
}
function hide() {
  close();
  emit('hide');
  nextTick(() => document.querySelector('.mobile-spirit-toggle')?.focus({ preventScroll: true }));
}
async function ask() {
  const text = question.value.trim();
  if (!text || loading.value || !props.backendOk) return;
  const ctrl = new AbortController();
  request = ctrl;
  loading.value = true;
  error.value = '';
  try {
    const res = await api.ask(text, props.methodId, { section: props.section, sectionLabel: props.sectionLabel, signal: ctrl.signal });
    if (request !== ctrl) return;
    reply.value = res.answer || '暂时没有生成回答，请换个问法再试。';
    question.value = '';
  } catch (err) {
    if (request === ctrl && err?.name !== 'AbortError') error.value = err?.message || '提问失败，请重试。';
  } finally {
    if (request === ctrl) { loading.value = false; request = null; }
  }
}
function retainInputFocus(e) {
  if (document.activeElement === inputEl.value) e.preventDefault();
}
function onKeydown(e) {
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && e.keyCode !== 229) { e.preventDefault(); ask(); }
}
watch(() => props.contextKey, () => { ownsPlayback = false; close(); resetConversation(); });
watch(() => props.speaking, speaking => { if (!speaking) ownsPlayback = false; });
watch(() => props.enabled, enabled => {
  if (!enabled) {
    if (ownsPlayback) stopListening();
    close(); finish(); resetConversation();
  }
});
onMounted(() => {
  try {
    const p = JSON.parse(localStorage.getItem(POSITION));
    if (Number.isFinite(p?.x) && Number.isFinite(p?.y)) saved.value = p;
  } catch { /* invalid or unavailable saved position */ }
  updateViewport();
  window.addEventListener('resize', updateViewport);
  window.visualViewport?.addEventListener('resize', updateViewport);
  window.visualViewport?.addEventListener('scroll', updateViewport);
});
onUnmounted(() => {
  request?.abort();
  clearTimeout(suppressTimer);
  window.removeEventListener('resize', updateViewport);
  window.visualViewport?.removeEventListener('resize', updateViewport);
  window.visualViewport?.removeEventListener('scroll', updateViewport);
});
</script>

<template>
  <Teleport to="body">
    <button v-if="enabled" v-show="!open" class="mobile-spirit-dock" type="button"
      :style="dockStyle" :class="{ dragging }" aria-label="展开知知" title="点按展开，可以拖动"
      @pointerdown="down" @pointermove="move" @pointerup="finish($event, true)"
      @pointercancel="finish($event)" @lostpointercapture="finish($event)" @click="expand">
      <span class="mobile-spirit-face" aria-hidden="true"><i /><i /><b /></span>
    </button>
    <dialog ref="dialog" class="mobile-spirit-dialog" :style="sheetStyle" aria-labelledby="mobile-spirit-heading"
      @cancel.prevent="close" @close="open = false" @click.self="close">
      <section class="mobile-spirit-sheet">
        <header class="sheet-head">
          <div><h2 id="mobile-spirit-heading">知知</h2><p>{{ contextTitle }}</p></div>
          <button class="sheet-btn" type="button" autofocus @click="close">收起</button>
        </header>
        <div v-if="canListen" class="sheet-actions">
          <button class="sheet-btn" type="button" @click="toggleListening">{{ speaking ? (paused ? '继续听讲' : '暂停听讲') : '听讲' }}</button>
          <button v-if="speaking" class="sheet-btn" type="button" @click="stopListening">停止</button>
        </div>
        <details v-if="canListen" class="sheet-transcript">
          <summary>讲解字幕</summary>
          <div v-html="renderRichText(line || '点击听讲后，可在这里查看字幕。')" />
        </details>
        <form class="sheet-form" @submit.prevent="ask">
          <label for="mobile-spirit-question">问知知</label>
          <div class="sheet-input">
            <textarea id="mobile-spirit-question" ref="inputEl" v-model="question" rows="2" placeholder="有什么没听懂？" @keydown="onKeydown" />
            <button class="sheet-btn sheet-primary" type="submit" @pointerdown="retainInputFocus" :disabled="!backendOk || loading || !question.trim()">{{ loading ? '思考中…' : '发送' }}</button>
          </div>
        </form>
        <p v-if="error" class="sheet-error" role="alert">{{ error }}</p>
        <div v-if="reply" class="sheet-reply" role="status" v-html="renderRichText(reply)" />
        <button class="sheet-hide" type="button" @click="hide">隐藏知知</button>
      </section>
    </dialog>
  </Teleport>
</template>

<style scoped>
.mobile-spirit-dock {
  position: fixed; z-index: 35; width: 48px; height: 48px; padding: 0;
  display: grid; place-items: center; border-radius: 50%; border: 1px solid #dcd4fa;
  background: #eee9ff; box-shadow: 0 4px 14px #30205c33;
  touch-action: none; user-select: none; cursor: grab;
}
.mobile-spirit-dock.dragging { cursor: grabbing; }
:global(body:has(.anno-toolbar) .mobile-spirit-dock),
:global(body:has(textarea:focus, input:is(:not([type]), [type='text'], [type='search'], [type='number'], [type='email'], [type='url'], [type='tel'], [type='password']):focus, [contenteditable]:not([contenteditable='false']):focus) .mobile-spirit-dock) { display: none !important; }
.mobile-spirit-face { position: relative; width: 26px; height: 25px; border: 2px solid #343858; border-top-width: 6px; border-radius: 12px 12px 11px 11px; background: #ffe6d8; }
.mobile-spirit-face i { position: absolute; top: 5px; left: 4px; background: #343858; width: 3px; height: 4px; border-radius: 3px; }
.mobile-spirit-face i + i { left: auto; right: 4px; }
.mobile-spirit-face b { position: absolute; bottom: 4px; left: 8px; width: 6px; height: 3px; border-radius: 0 0 6px 6px; background: #9c5057; }
.mobile-spirit-dialog:not([open]) { display: none; }
.mobile-spirit-dialog[open] {
  position: fixed; right: auto; bottom: auto; max-width: none; max-height: none;
  display: flex; align-items: flex-end; justify-content: center; box-sizing: border-box;
  margin: 0; padding: 0; border: 0; background: transparent; overflow: hidden; color: var(--ink, #242942);
}
.mobile-spirit-dialog::backdrop { background: #18263f66; }
.mobile-spirit-sheet { box-sizing: border-box; width: min(100%, 520px); max-height: calc(100% - 16px); overflow: auto; overscroll-behavior: contain; padding: 14px 16px max(10px, env(safe-area-inset-bottom)); background: white; border: 1px solid #e7e5f2; border-radius: 20px 20px 0 0; }
.sheet-head, .sheet-actions, .sheet-input { display: flex; align-items: center; gap: 8px; }
.sheet-head { justify-content: space-between; margin-bottom: 10px; }
.sheet-head h2 { margin: 0; font-size: 18px; }
.sheet-head p { margin: 2px 0 0; font-size: 13px; color: #5c6380; overflow-wrap: anywhere; }
.sheet-btn { flex: none; min-height: 44px; padding: 6px 12px; border: 1px solid #ded8f5; border-radius: 10px; background: #f2edff; color: #514199; font: inherit; font-weight: 700; cursor: pointer; }
.sheet-primary { background: #5d50c6; color: #fff; }
.sheet-primary:disabled { opacity: .55; }
.sheet-transcript { margin: 6px 0 10px; color: #4e5671; font-size: 14px; }
.sheet-transcript summary { padding: 11px 0; cursor: pointer; }
.sheet-form label { display: block; margin-bottom: 4px; font-weight: 750; }
.sheet-input textarea { flex: 1; min-width: 0; border: 1px solid #dddbea; border-radius: 10px; padding: 8px; font: inherit; font-size: 16px; }
.sheet-error { color: #a12837; }
.sheet-reply { margin-top: 8px; padding: 8px; background: #f7f8fd; border-radius: 10px; overflow-wrap: anywhere; }
.sheet-reply :deep(.katex-display) { overflow-x: auto; }
.sheet-hide { min-height: 44px; border: 0; padding: 0 4px; background: none; color: #5746a8; font: inherit; cursor: pointer; }
</style>
