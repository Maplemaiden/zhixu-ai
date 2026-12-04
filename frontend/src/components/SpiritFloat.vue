<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from "vue";
import { api } from "../api";
import { useSpeech } from "../composables/useSpeech";
import { findTopic, resolveTopicRef } from "../data/catalog";
import { renderRichText } from "../utils/renderRichText";
import { answerToSpeakLines } from "../utils/speakPlain";
import SpiritAvatarClip from "./SpiritAvatarClip.vue";

const props = defineProps({
  visible: { type: Boolean, default: true },
  contextId: { type: String, default: "lecture_ch2" },
  backendOk: { type: Boolean, default: true },
  externalSpeaking: { type: Boolean, default: false },
  externalPaused: { type: Boolean, default: false },
  externalLine: { type: String, default: "" },
  bottomPad: { type: Number, default: 24 },
  defaultExpanded: { type: Boolean, default: false },
  scene: { type: String, default: "" },
  /** Q 版竖版成片 */
  videoSrc: { type: String, default: "/avatar/zhizhi-q-g01a.webm" },
  videoPoster: { type: String, default: "/avatar/idle/gen-reading.webp" },
  clipPlaying: { type: Boolean, default: false },
  clipMuted: { type: Boolean, default: false },
});

const emit = defineEmits(["open-qa", "open-topic", "stop-external", "clip-ended", "toggle-play"]);

const POS_KEY = "zhixu_spirit_dock_v5";
const MIN_KEY = "zhixu_spirit_minimized_v1";
const { speaking, paused, currentLine, stop, pause, resume, speakLines } = useSpeech();

/** 收起：9:16 竖窗（含花边） */
const DOCK_W = 108;
const DOCK_H = 192;
/** 最小化：头像小球 */
const BALL_W = 56;
const BALL_H = 56;
/** 展开：左视频 + 右侧栏，整体更扁 */
const PANEL_W = 360;
const PANEL_H = 280;

const expanded = ref(false);
/** 最小化：只留头像球，停视频/口播；触发口播/短片时才再打开 */
const minimized = ref(
  typeof localStorage !== "undefined" && localStorage.getItem(MIN_KEY) === "1"
);
const input = ref("");
const loading = ref(false);
const error = ref("");
const lastReply = ref("");
const rootEl = ref(null);
const clipRef = ref(null);

function idleSize() {
  if (minimized.value) return { w: BALL_W, h: BALL_H };
  return { w: DOCK_W, h: DOCK_H };
}

const pos = ref({ x: 0, y: 0 });
const dockPos = ref({ x: 0, y: 0 });
const dragging = ref(false);
const dragMoved = ref(false);
let dragOffset = { x: 0, y: 0 };
let ptrId = null;

const contextMeta = computed(() => resolveTopicRef(props.contextId) || findTopic("lecture_ch2"));
const methodId = computed(
  () => contextMeta.value?.topic?.methodId || contextMeta.value?.topic?.id || "expected_value"
);

const isSpeaking = computed(() => props.externalSpeaking || speaking.value);
const isPaused = computed(() => (props.externalSpeaking ? props.externalPaused : paused.value));
const line = computed(() => {
  if (loading.value) return "知知思考中…";
  // 外部口播（含说完后的定格句）优先；勿回落到「第N讲学习台」课标题
  let raw = "";
  if (props.externalLine) raw = props.externalLine;
  else if (currentLine.value) raw = currentLine.value;
  else if (lastReply.value) raw = lastReply.value;
  else return "知知";
  // 浮层字幕区固定高度，过长只截断展示，避免把整块面板撑大
  const plain = String(raw).replace(/\s+/g, " ").trim();
  return plain.length > 72 ? `${plain.slice(0, 72)}…` : plain;
});

const statusLabel = computed(() => {
  if (props.clipPlaying) return "短片播放中";
  if (isSpeaking.value) return isPaused.value ? "已暂停" : "讲话中";
  return "在线";
});

const SIDEBAR_RAIL = 84;
function minX() {
  return window.innerWidth > 720 ? SIDEBAR_RAIL : 8;
}
function clampToSize(x, y, w, h) {
  const gap = 8;
  const lo = minX();
  const maxX = Math.max(lo, window.innerWidth - w - gap);
  const maxY = Math.max(8, window.innerHeight - h - props.bottomPad);
  return {
    x: Math.min(maxX, Math.max(lo, x)),
    y: Math.min(maxY, Math.max(8, y)),
  };
}

function clampPos(x, y) {
  const idle = idleSize();
  const w = rootEl.value?.offsetWidth || (expanded.value ? PANEL_W : idle.w);
  const h = rootEl.value?.offsetHeight || (expanded.value ? PANEL_H : idle.h);
  return clampToSize(x, y, w, h);
}

function nudgeAwayFromChrome(x, y, w = DOCK_W, h = DOCK_H) {
  let ny = y;
  const nav = document.querySelector(".m-bottom-nav");
  if (nav) {
    const pr = nav.getBoundingClientRect();
    if (pr.width && pr.height) {
      const overlapsX = x + w > pr.left - 8 && x < pr.right + 8;
      const overlapsY = ny + h > pr.top - 8 && ny < pr.bottom + 8;
      if (overlapsX && overlapsY) ny = Math.max(8, pr.top - h - 12);
    }
  }
  return clampToSize(x, ny, w, h);
}

function saveDock() {
  try {
    localStorage.setItem(POS_KEY, JSON.stringify(dockPos.value));
  } catch {
    /* ignore */
  }
}

function defaultDock() {
  const gap = 16;
  return clampToSize(
    window.innerWidth - DOCK_W - gap,
    window.innerHeight - DOCK_H - gap,
    DOCK_W,
    DOCK_H
  );
}

function loadPos() {
  try {
    const raw = localStorage.getItem(POS_KEY);
    if (raw) {
      const p = JSON.parse(raw);
      const dock = clampToSize(Number(p.x) || 0, Number(p.y) || 0, DOCK_W, DOCK_H);
      dockPos.value = dock;
      pos.value = { ...dock };
      return;
    }
  } catch {
    /* ignore */
  }
  const dock = defaultDock();
  dockPos.value = dock;
  pos.value = { ...dock };
}

function placeExpandedNearDock() {
  const dock = dockPos.value;
  const idle = idleSize();
  // 用设计尺寸，不用 offset（停播瞬间 DOM 未稳态时会被内容撑大导致整块「变大」）
  const w = PANEL_W;
  const h = PANEL_H;
  let x = dock.x + idle.w - w;
  let y = dock.y + idle.h - h;

  for (const sel of [".thumb-rail", ".anno-toolbar"]) {
    const el = document.querySelector(sel);
    if (!el) continue;
    const pr = el.getBoundingClientRect();
    if (!pr.width || !pr.height) continue;
    const overlapsX = x + w > pr.left - 8 && x < pr.right + 8;
    const overlapsY = y + h > pr.top - 8 && y < pr.bottom + 8;
    if (!(overlapsX && overlapsY)) continue;
    if (sel === ".thumb-rail") x = Math.max(minX(), pr.left - w - 12);
    else {
      const above = pr.top - h - 10;
      y = above >= 8 ? above : Math.min(pr.bottom + 10, window.innerHeight - h - props.bottomPad);
    }
  }
  pos.value = clampToSize(x, y, w, h);
}

function restoreIdle() {
  const idle = idleSize();
  pos.value = nudgeAwayFromChrome(dockPos.value.x, dockPos.value.y, idle.w, idle.h);
}

function onResize() {
  if (expanded.value) placeExpandedNearDock();
  else restoreIdle();
}

function shouldIgnoreDrag(target) {
  if (!target?.closest) return false;
  if (target.closest("textarea, input, a, .no-drag")) return true;
  return false;
}

function onPointerDown(e) {
  if (e.button != null && e.button !== 0) return;
  if (shouldIgnoreDrag(e.target)) return;
  dragging.value = true;
  dragMoved.value = false;
  ptrId = e.pointerId;
  try {
    rootEl.value?.setPointerCapture?.(ptrId);
  } catch {
    /* ignore */
  }
  dragOffset = { x: e.clientX - pos.value.x, y: e.clientY - pos.value.y };
  e.preventDefault();
}

function onPointerMove(e) {
  if (!dragging.value) return;
  if (ptrId != null && e.pointerId !== ptrId) return;
  const next = clampPos(e.clientX - dragOffset.x, e.clientY - dragOffset.y);
  if (Math.abs(next.x - pos.value.x) > 3 || Math.abs(next.y - pos.value.y) > 3) dragMoved.value = true;
  pos.value = next;
}

function onPointerUp(e) {
  if (!dragging.value) return;
  if (ptrId != null && e.pointerId !== ptrId) return;
  const wasDrag = dragMoved.value;
  dragging.value = false;
  try {
    rootEl.value?.releasePointerCapture?.(ptrId);
  } catch {
    /* ignore */
  }
  ptrId = null;

  if (wasDrag) {
    if (expanded.value) {
      const w = rootEl.value?.offsetWidth || PANEL_W;
      const h = rootEl.value?.offsetHeight || PANEL_H;
      const idle = idleSize();
      dockPos.value = clampToSize(pos.value.x + w - idle.w, pos.value.y + h - idle.h, idle.w, idle.h);
    } else {
      dockPos.value = { ...pos.value };
    }
    saveDock();
    return;
  }

  // 小球：单击只恢复竖窗，不自动播；竖窗单击才展开面板
  if (minimized.value) {
    dockPos.value = { ...pos.value };
    saveDock();
    setMinimized(false);
    expanded.value = false;
    nextTick(() => restoreIdle());
    return;
  }
  if (!expanded.value) {
    dockPos.value = { ...pos.value };
    saveDock();
    expanded.value = true;
    nextTick(() => placeExpandedNearDock());
  }
}

function setMinimized(on) {
  minimized.value = !!on;
  try {
    localStorage.setItem(MIN_KEY, minimized.value ? "1" : "0");
  } catch {
    /* ignore */
  }
}

function expandFromKeyboard() {
  if (expanded.value) return;
  dockPos.value = { ...pos.value };
  saveDock();
  setMinimized(false);
  expanded.value = true;
  nextTick(() => placeExpandedNearDock());
}

function onDocKeydown(e) {
  if (e.key === "Escape" && expanded.value) collapse();
}
function onDocPointerDown(e) {
  if (!expanded.value) return;
  // 短片 / 口播中不要被外部点击收起：收起会瞬移浮层，听感上像「突然跳到别处」
  if (props.clipPlaying || props.externalSpeaking) return;
  const t = e.target;
  if (rootEl.value && t instanceof Node && rootEl.value.contains(t)) return;
  collapse();
}

/** 收起为 9:16 竖窗（仍可显示形象） */
function collapse() {
  setMinimized(false);
  expanded.value = false;
  nextTick(() => restoreIdle());
}

/** 最小化：头像小球，停视频与口播；之后只有触发才会再打开 */
function minimize() {
  stopAll();
  clipRef.value?.pauseClip?.();
  expanded.value = false;
  setMinimized(true);
  nextTick(() => restoreIdle());
}

/** 已最小化时，用户触发口播/短片才恢复竖窗（不自动展开对话面板） */
function revealIfMinimized() {
  if (!minimized.value) return;
  setMinimized(false);
  expanded.value = false;
  nextTick(() => restoreIdle());
}

/** 仅停浮层自己的 TTS，不回传 App（供切页 hardStop 调用） */
function stopLocalSpeech() {
  stop();
}

function pauseLocalSpeech() {
  if (!speaking.value || paused.value) return false;
  pause();
  return true;
}

function resumeLocalSpeech() {
  if (!paused.value) return false;
  resume();
  return true;
}

function pauseClipInPlace() {
  if (clipRef.value?.pauseInPlace) clipRef.value.pauseInPlace();
  else clipRef.value?.pauseClip?.();
}

function resumeClipInPlace() {
  return clipRef.value?.resumeInPlace?.();
}

function getClipRemainingMs() {
  return Number(clipRef.value?.getRemainingMs?.()) || 0;
}

function isLocalSpeaking() {
  return !!speaking.value && !paused.value;
}

function isLocalPaused() {
  return !!speaking.value && !!paused.value;
}

function stopAll(e) {
  e?.stopPropagation?.();
  e?.preventDefault?.();
  stopLocalSpeech();
  pauseClipInPlace();
  emit("stop-external");
}

/** 合并「停止 / 播放」：讲话中暂停；空闲从暂停点继续或默认重播 */
function togglePlay(e) {
  e?.stopPropagation?.();
  e?.preventDefault?.();
  emit("toggle-play");
}

defineExpose({
  stopLocalSpeech,
  pauseLocalSpeech,
  resumeLocalSpeech,
  pauseClipInPlace,
  resumeClipInPlace,
  getClipRemainingMs,
  isLocalSpeaking,
  isLocalPaused,
  revealIfMinimized,
  isMinimized: () => minimized.value,
});

async function sendQuick() {
  const q = input.value.trim();
  if (!q || loading.value) return;
  loading.value = true;
  error.value = "";
  emit("stop-external");
  stop();
  try {
    const res = await api.ask(q, methodId.value, {
      section: null,
      sectionLabel: "浮层知知",
    });
    const answer = res.answer || "这次没答上来，换个问法试试。";
    lastReply.value = answer;
    input.value = "";
    // 与答疑空间一致：按句云 TTS（Cherry），失败不掉浏览器系统音
    const lines = answerToSpeakLines(answer);
    if (lines.length) speakLines(lines, { preferCloud: true });
  } catch (e) {
    error.value = e.message || String(e);
    lastReply.value = error.value;
  } finally {
    loading.value = false;
  }
}

function openQa() {
  emit("open-qa");
}
function goTopic() {
  const id = contextMeta.value?.topic?.id;
  if (id) emit("open-topic", id);
}
function onClipEnded(payload) {
  emit("clip-ended", payload || {});
}

function applyOpenState() {
  loadPos();
  // 默认永远是无字幕竖窗；功能栏/字幕只在用户点击后出现，切页不带回展开态
  expanded.value = false;
  nextTick(() => restoreIdle());
}

watch(
  () => [props.visible, props.scene],
  ([v]) => {
    expanded.value = false;
    if (!v) return;
    nextTick(applyOpenState);
  }
);

/** 仅当已最小化、且用户触发了短片/口播时，才打开竖窗；其它情况不自动弹出 */
watch(
  () => [props.clipPlaying, props.externalSpeaking],
  ([clipOn, speakOn]) => {
    if (!props.visible) return;
    if (!(clipOn || speakOn)) return;
    revealIfMinimized();
  }
);

function onSpiritKeydown(e) {
  if (e.isComposing || e.keyCode === 229) return;
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    sendQuick();
  }
}

function settlePos() {
  requestAnimationFrame(() => {
    requestAnimationFrame(() => {
      if (expanded.value) placeExpandedNearDock();
      else restoreIdle();
    });
  });
}

onMounted(() => {
  settlePos();
  window.addEventListener("resize", settlePos);
  document.addEventListener("keydown", onDocKeydown);
  document.addEventListener("pointerdown", onDocPointerDown, true);
  loadPos();
  if (props.visible) nextTick(applyOpenState);
  window.addEventListener("resize", onResize);
  window.addEventListener("pointermove", onPointerMove);
  window.addEventListener("pointerup", onPointerUp);
  window.addEventListener("pointercancel", onPointerUp);
});

onUnmounted(() => {
  window.removeEventListener("resize", settlePos);
  document.removeEventListener("keydown", onDocKeydown);
  document.removeEventListener("pointerdown", onDocPointerDown, true);
  window.removeEventListener("resize", onResize);
  window.removeEventListener("pointermove", onPointerMove);
  window.removeEventListener("pointerup", onPointerUp);
  window.removeEventListener("pointercancel", onPointerUp);
  stop();
});
</script>

<template>
  <div
    v-show="visible"
    ref="rootEl"
    class="spirit-float"
    :class="{
      expanded,
      minimized,
      dragging,
      speaking: !minimized && isSpeaking && !isPaused,
      'clip-on': !minimized && clipPlaying,
    }"
    :style="{ left: `${pos.x}px`, top: `${pos.y}px` }"
    @pointerdown="onPointerDown"
    @pointermove="onPointerMove"
    @pointerup="onPointerUp"
    @pointercancel="onPointerUp"
  >
    <!-- 最小化：知知头像小球，不播视频 -->
    <div
      v-if="minimized"
      class="spirit-ball"
      title="拖动或点击展开"
      role="button"
      tabindex="0"
      aria-label="展开知知"
      @keydown.enter.prevent="expandFromKeyboard"
      @keydown.space.prevent="expandFromKeyboard"
    >
      <img class="spirit-ball-face" src="/avatar/idle/gen-open.webp" alt="" draggable="false" />
    </div>

    <!--
      收起/展开共用同一个 SpiritAvatarClip：短片阶段强制展开时不能拆掉带声 video，
      否则会出现「有字幕、无声音、干等到超时才接 TTS」。
    -->
    <div
      v-else
      :class="expanded ? 'spirit-panel' : 'spirit-dock'"
      :title="expanded ? undefined : '拖动；点击展开功能栏和字幕'"
      :role="expanded ? undefined : 'button'"
      :tabindex="expanded ? undefined : 0"
      :aria-label="expanded ? undefined : '展开知知功能栏和字幕'"
      @keydown.enter.prevent="!expanded && expandFromKeyboard()"
      @keydown.space.prevent="!expanded && expandFromKeyboard()"
    >
      <div :class="expanded ? 'spirit-stage' : 'spirit-dock-stage'">
        <div class="spirit-frame">
          <span class="spirit-frame-ornament" aria-hidden="true" />
          <SpiritAvatarClip
            ref="clipRef"
            :variant="expanded ? 'panel' : 'dock'"
            :src="videoSrc"
            :poster="videoPoster"
            :playing="clipPlaying"
            :speaking="isSpeaking"
            :muted="clipMuted"
            @ended="onClipEnded"
          />
        </div>
      </div>

      <template v-if="expanded">
        <div class="spirit-side no-drag" @pointerdown.stop>
          <div class="spirit-side-head">
            <div>
              <strong>知知</strong>
              <small>{{ statusLabel }}</small>
            </div>
            <div class="spirit-head-actions">
              <button
                class="icon-btn play-btn"
                type="button"
                :title="isSpeaking && !isPaused ? '暂停' : '从暂停处继续 / 播放'"
                :aria-label="isSpeaking && !isPaused ? '停止' : '播放'"
                @click.stop="togglePlay"
              >
                {{ isSpeaking && !isPaused ? "停止" : "播放" }}
              </button>
              <button class="icon-btn" type="button" title="收起竖窗" aria-label="收起竖窗" @click.stop="collapse">○</button>
              <button class="icon-btn" type="button" title="关闭" aria-label="关闭" @click.stop="minimize">×</button>
            </div>
          </div>

          <div class="spirit-line" v-html="renderRichText(line, { math: true })" />

          <textarea
            v-model="input"
            rows="2"
            placeholder="提问…"
            @keydown="onSpiritKeydown"
          />

          <div class="spirit-actions">
            <button class="btn" type="button" :disabled="loading || !backendOk || !input.trim()" @click.stop="sendQuick">
              {{ loading ? "…" : "发送" }}
            </button>
            <button class="btn ghost" type="button" @click.stop="openQa">答疑空间</button>
            <button class="btn ghost" type="button" @click.stop="goTopic">学习台</button>
          </div>
          <p v-if="error" class="err">{{ error }}</p>
        </div>
      </template>
      <template v-else>
        <span v-if="(isSpeaking && !isPaused) || clipPlaying" class="spirit-pulse" />
      </template>
    </div>
  </div>
</template>

<style scoped>
.spirit-float {
  position: fixed;
  z-index: 200;
  touch-action: none;
  user-select: none;
}
.spirit-float.dragging {
  cursor: grabbing;
}
.spirit-dock:focus-visible,
.spirit-ball:focus-visible {
  outline: 2px solid #6658df;
  outline-offset: 3px;
}

/* —— 最小化：头像小球 —— */
.spirit-ball {
  width: 56px;
  height: 56px;
  border: 0;
  padding: 0;
  border-radius: 50%;
  overflow: hidden;
  cursor: grab;
  position: relative;
  outline: none;
  background:
    linear-gradient(160deg, #f7f1ff 0%, #e4d4f6 100%);
  box-shadow:
    0 10px 24px rgba(72, 48, 120, 0.28),
    inset 0 0 0 2px rgba(255, 255, 255, 0.85),
    inset 0 0 0 3px rgba(155, 122, 216, 0.45);
}
.spirit-float.dragging .spirit-ball {
  cursor: grabbing;
}
.spirit-ball-face {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: cover;
  /* 裁到脸部附近 */
  object-position: center 18%;
  pointer-events: none;
  user-select: none;
}

/* —— 收起：保留背景 + 花边竖窗 —— */
.spirit-dock {
  width: 108px;
  height: 192px;
  border: 0;
  padding: 0;
  border-radius: 26px;
  background: transparent;
  color: #18263f;
  display: block;
  cursor: grab;
  position: relative;
  outline: none;
  overflow: visible;
}
.spirit-float.dragging .spirit-dock {
  cursor: grabbing;
}
.spirit-dock-stage {
  width: 100%;
  height: 100%;
}
.spirit-dock .spirit-frame {
  width: 100%;
  height: 100%;
}
.spirit-dock .spirit-frame :deep(.spirit-clip) {
  height: 100%;
  aspect-ratio: auto;
  border-radius: 18px;
}

/* 花边外框：双线 + 角饰 */
.spirit-frame {
  position: relative;
  box-sizing: border-box;
  padding: 5px;
  border-radius: 24px;
  background:
    linear-gradient(160deg, #f7f1ff 0%, #ebe1fb 42%, #d9c8f2 100%);
  box-shadow:
    0 14px 32px rgba(72, 48, 120, 0.22),
    inset 0 0 0 1px rgba(255, 255, 255, 0.75);
}
.spirit-frame::before {
  content: "";
  position: absolute;
  inset: 3px;
  border-radius: 20px;
  border: 1.5px solid rgba(124, 92, 196, 0.45);
  box-shadow: inset 0 0 0 1px rgba(255, 255, 255, 0.55);
  pointer-events: none;
  z-index: 2;
}
.spirit-frame-ornament {
  position: absolute;
  inset: 0;
  pointer-events: none;
  z-index: 3;
}
.spirit-frame-ornament::before,
.spirit-frame-ornament::after {
  content: "";
  position: absolute;
  width: 14px;
  height: 14px;
  border: 2px solid #9b7ad8;
  border-radius: 3px;
  opacity: 0.85;
}
.spirit-frame-ornament::before {
  top: 7px;
  left: 7px;
  border-right: 0;
  border-bottom: 0;
}
.spirit-frame-ornament::after {
  right: 7px;
  bottom: 7px;
  border-left: 0;
  border-top: 0;
}
.spirit-tag {
  position: absolute;
  left: 12px;
  right: 12px;
  bottom: 10px;
  z-index: 4;
  padding: 3px 0;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.9);
  border: 1px solid rgba(155, 122, 216, 0.35);
  box-shadow: 0 6px 14px rgba(72, 48, 120, 0.12);
  font-size: 11px;
  font-weight: 800;
  letter-spacing: 0.08em;
  text-align: center;
  pointer-events: none;
  color: #5448b8;
}
.spirit-pulse {
  position: absolute;
  inset: -6px;
  border-radius: 30px;
  border: 2px solid #9be2cd;
  animation: pulse 1.2s ease-out infinite;
  pointer-events: none;
  z-index: 5;
}
@keyframes pulse {
  from {
    opacity: 0.9;
    transform: scale(0.98);
  }
  to {
    opacity: 0;
    transform: scale(1.06);
  }
}

/* —— 展开：横向；宽高锁死，停播/长字幕不得把整块撑大 —— */
.spirit-panel {
  width: min(360px, calc(100vw - 24px));
  height: 280px;
  max-height: min(280px, calc(100vh - 24px));
  box-sizing: border-box;
  display: grid;
  grid-template-columns: 120px minmax(0, 1fr);
  gap: 10px;
  align-items: stretch;
  background: rgba(255, 255, 255, 0.96);
  border: 1px solid #e4e6f2;
  border-radius: 20px;
  box-shadow: 0 18px 48px rgba(18, 28, 48, 0.22);
  padding: 10px;
  cursor: grab;
  backdrop-filter: blur(8px);
  overflow: hidden;
}
.spirit-stage {
  width: 120px;
  height: 100%;
  border-radius: 24px;
  overflow: hidden;
  background: transparent;
  align-self: stretch;
}
.spirit-stage .spirit-frame {
  width: 100%;
  height: 100%;
}
.spirit-stage .spirit-frame :deep(.spirit-clip) {
  width: 100%;
  height: 100%;
  aspect-ratio: auto;
  border-radius: 18px;
}
.spirit-side {
  min-width: 0;
  min-height: 0;
  height: 100%;
  display: flex;
  flex-direction: column;
  gap: 6px;
  cursor: default;
  overflow: hidden;
}
.spirit-side-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 8px;
}
.spirit-side-head strong {
  display: block;
  font-size: 13px;
  color: #18263f;
}
.spirit-side-head small {
  display: block;
  margin-top: 2px;
  font-size: 11px;
  color: #6d7f8c;
}
.spirit-head-actions {
  display: inline-flex;
  gap: 6px;
  flex: none;
  align-items: center;
}
.icon-btn {
  width: 28px;
  height: 28px;
  border: 1px solid #dce6e1;
  border-radius: 8px;
  background: #f5f7fb;
  color: #456;
  font-size: 13px;
  line-height: 1;
  cursor: pointer;
  flex: none;
}
.icon-btn.play-btn {
  width: auto;
  min-width: 40px;
  padding: 0 8px;
  font-size: 12px;
  font-weight: 600;
}
.icon-btn:hover {
  background: #eef0ff;
  color: #5448b8;
}
.spirit-line {
  background: #f3f5fb;
  border-radius: 12px;
  padding: 8px 10px;
  font-size: 12px;
  line-height: 1.45;
  color: #2c4450;
  flex: 0 0 auto;
  height: 44px;
  max-height: 44px;
  overflow: hidden;
  word-break: break-word;
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}
.spirit-line :deep(.md-p) {
  margin: 0 0 4px;
}
.spirit-line :deep(.md-p:last-child) {
  margin-bottom: 0;
}
.spirit-side textarea {
  width: 100%;
  flex: 0 0 auto;
  border: 1px solid #d5e0db;
  border-radius: 10px;
  padding: 7px 9px;
  font: inherit;
  font-size: 12px;
  resize: none;
  background: #fafcfb;
  color: #18263f;
  cursor: text;
}
.spirit-actions {
  display: flex;
  flex-direction: column;
  gap: 4px;
  flex: 1 1 auto;
  min-height: 0;
  overflow: auto;
}
.btn {
  border: 0;
  border-radius: 10px;
  padding: 7px 10px;
  background: #18263f;
  color: #fff;
  font-size: 12px;
  font-weight: 750;
  cursor: pointer;
  text-align: left;
}
.btn.ghost {
  background: #eef0ff;
  color: #5448b8;
}
.btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
.err {
  margin: 0;
  color: #b95f51;
  font-size: 12px;
}

@media (max-width: 720px) {
  .spirit-dock {
    width: 96px;
    height: 170px;
  }
  .spirit-panel {
    width: min(320px, calc(100vw - 16px));
    height: 260px;
    max-height: min(260px, calc(100vh - 16px));
    grid-template-columns: 100px minmax(0, 1fr);
    gap: 8px;
    padding: 8px;
  }
  .spirit-stage {
    width: 100px;
  }
}

@media (max-height: 640px) {
  .spirit-line {
    min-height: 36px;
    max-height: 56px;
  }
  .spirit-actions {
    gap: 4px;
  }
  .btn {
    padding: 6px 9px;
  }
}
</style>
