<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from "vue";
import { api } from "../api";
import { useSpeech } from "../composables/useSpeech";
import { findTopic, resolveTopicRef } from "../data/catalog";
import { renderRichText } from "../utils/renderRichText";
import { answerToSpeakLines, stripAskSourceCitations } from "../utils/speakPlain";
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

/** 收起：5:8 竖窗，与展开时取景一致 */
const DOCK_W = 120;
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
/** 浮层刚问过：字幕跟回答走，不被课件/学习台定格句盖住 */
const holdingReply = ref(false);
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
const rawLine = computed(() => {
  if (loading.value) return "知知思考中…";
  if (holdingReply.value) return lastReply.value || currentLine.value || "";
  // 外部口播（含说完后的定格句）优先；勿回落到「第N讲学习台」课标题
  return props.externalLine || currentLine.value || lastReply.value || "";
});
const line = computed(() => {
  const raw = String(rawLine.value || "").trim();
  return raw || "知知";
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
  holdingReply.value = true;
  lastReply.value = "";
  if (!expanded.value) {
    expanded.value = true;
    nextTick(() => placeExpandedNearDock());
  }
  emit("stop-external");
  stop();
  try {
    const res = await api.ask(q, methodId.value, {
      section: null,
      sectionLabel: "浮层知知",
    });
    const answer = stripAskSourceCitations(res.answer || "这次没答上来，换个问法试试。");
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
    holdingReply.value = false;
    lastReply.value = "";
    if (!v) return;
    nextTick(applyOpenState);
  }
);

/** 仅当已最小化、且用户触发了短片/口播时，才打开竖窗；其它情况不自动弹出 */
watch(
  () => [props.clipPlaying, props.externalSpeaking],
  ([clipOn, speakOn]) => {
    if (!props.visible) return;
    // 课件/短片重新开口：放下浮层回答，字幕回到当前口播
    if (clipOn || (speakOn && !speaking.value)) holdingReply.value = false;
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
          <span class="spirit-ornament" aria-hidden="true" />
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

          <div
            class="spirit-line"
            :title="rawLine && rawLine !== '知知思考中…' ? '可滚动查看全文' : undefined"
            v-html="renderRichText(line, { math: true })"
          />

          <textarea
            v-model="input"
            rows="2"
            placeholder="提问…" aria-label="向知知提问"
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
        <div class="spirit-dock-hover no-drag" @pointerdown.stop>
          <button
            class="icon-btn play-btn"
            type="button"
            :title="isSpeaking && !isPaused ? '暂停' : '从暂停处继续 / 播放'"
            :aria-label="isSpeaking && !isPaused ? '停止' : '播放'"
            @click.stop="togglePlay"
          >
            {{ isSpeaking && !isPaused ? "停止" : "播放" }}
          </button>
          <button class="icon-btn" type="button" title="关闭" aria-label="关闭" @click.stop="minimize">×</button>
        </div>
        <span v-if="(isSpeaking && !isPaused) || clipPlaying" class="spirit-pulse" />
      </template>
    </div>
  </div>
</template>

<style scoped>
.spirit-float { position: fixed; z-index: 200; touch-action: none; user-select: none; }
.spirit-ball, .spirit-dock, .spirit-panel { position: relative; cursor: grab; }
.dragging :is(.spirit-ball, .spirit-dock, .spirit-panel) { cursor: grabbing; }
.spirit-ball { width: 56px; height: 56px; padding: 0; background: var(--primary-soft); border: 1px solid var(--control-line); border-radius: var(--radius); overflow: hidden; box-shadow: var(--shadow-float); }
.spirit-ball-face { display: block; width: 100%; height: 100%; object-fit: cover; object-position: center 18%; pointer-events: none; user-select: none; }
/* 与 DOCK_W/DOCK_H、PANEL_W/PANEL_H 和最小化球的脚本规格同步。 */
.spirit-dock { width: 120px; height: 192px; border-radius: 14px; }
.spirit-dock-stage { width: 100%; height: 100%; border-radius: inherit; }
/* 相框同宽：待命深紫，讲话叠彩虹。 */
.spirit-frame {
  position: relative;
  box-sizing: border-box;
  width: 100%;
  height: 100%;
  padding: 5px;
  border-radius: inherit;
  background: linear-gradient(165deg, #53307a 0%, #3b1d5c 52%, #271242 100%);
  box-shadow:
    0 10px 24px rgba(20, 28, 22, 0.3),
    0 0 12px rgba(72, 36, 110, 0.38);
  transition: box-shadow 0.35s ease;
}
.spirit-frame::after {
  content: "";
  position: absolute;
  inset: 0;
  z-index: 0;
  border-radius: inherit;
  background: conic-gradient(
    from 150deg,
    #ff5d8a 0deg,
    #ffb14a 58deg,
    #ffe15a 110deg,
    #6ee7a8 168deg,
    #5ec8ff 228deg,
    #9b7dff 292deg,
    #ff5d8a 360deg
  );
  opacity: 0;
  pointer-events: none;
  transition: opacity 0.35s ease;
}
.spirit-float.speaking .spirit-frame::after { opacity: 1; }
.spirit-float.speaking .spirit-frame {
  box-shadow:
    0 10px 24px rgba(20, 28, 22, 0.3),
    0 0 16px rgba(155, 125, 255, 0.28);
}
.spirit-frame::before {
  content: "";
  position: absolute;
  inset: 3px;
  z-index: 2;
  border-radius: 10px;
  border: 1px solid rgba(255, 255, 255, 0.78);
  box-shadow: inset 0 0 0 1px rgba(255, 255, 255, 0.28);
  pointer-events: none;
}
.spirit-ornament {
  position: absolute;
  inset: 0;
  z-index: 3;
  pointer-events: none;
}
.spirit-ornament::before,
.spirit-ornament::after {
  content: "";
  position: absolute;
  width: 11px;
  height: 11px;
  border: 1.5px solid rgba(255, 255, 255, 0.92);
  border-radius: 2px;
  opacity: 0.9;
}
.spirit-ornament::before { top: 6px; left: 6px; border-right: 0; border-bottom: 0; }
.spirit-ornament::after { right: 6px; bottom: 6px; border-left: 0; border-top: 0; }
.spirit-frame :deep(.spirit-clip) {
  position: relative;
  z-index: 1;
  height: 100%;
  width: 100%;
  aspect-ratio: auto;
  border-radius: 8px;
}
.spirit-pulse { position: absolute; inset: 0; border-radius: inherit; box-shadow: inset 0 0 0 2px var(--ok); pointer-events: none; }
.spirit-dock-hover {
  position: absolute;
  z-index: 2;
  top: 6px;
  left: 4px;
  right: 4px;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 2px;
  opacity: 0;
  pointer-events: none;
  transition: opacity .15s ease;
}
.spirit-dock:hover .spirit-dock-hover,
.spirit-dock:focus-within .spirit-dock-hover {
  opacity: 1;
  pointer-events: auto;
}
.dragging .spirit-dock-hover { opacity: 0; pointer-events: none; }
.spirit-panel {
  width: 360px;
  height: 280px;
  max-height: calc(100dvh - 24px);
  padding: 10px;
  border: 1px solid var(--control-line);
  border-radius: 4px;
  background: var(--surface);
  box-shadow: var(--shadow-float);
  display: grid;
  grid-template-columns: 120px minmax(0, 1fr);
  grid-template-rows: minmax(0, 1fr);
  gap: 10px;
}
.spirit-stage {
  min-height: 0;
  min-width: 0;
  width: 100%;
  max-height: 100%;
  aspect-ratio: 5 / 8;
  align-self: center;
  border-radius: 14px;
}
.spirit-side { min-width: 0; min-height: 0; display: flex; flex-direction: column; gap: 6px; cursor: default; overflow-y: auto; padding: 4px; }
.spirit-side-head, .spirit-head-actions { display: flex; align-items: center; gap: 4px; }
.spirit-side-head { justify-content: space-between; }
.spirit-side-head strong { display: block; font-size: .9375rem; }
.spirit-side-head small { display: block; color: var(--ok); font-size: .75rem; }
button { flex: none; border: 0; border-radius: var(--radius); min-height: var(--tool); font-size: .875rem; font-weight: 600; color: var(--primary); background: var(--surface); }
button:focus-visible, .spirit-side textarea:focus-visible { outline-offset: 0; }
.icon-btn { width: var(--tool); line-height: 1; color: var(--text); font-size: 1.125rem; background: var(--bg); }
.icon-btn.play-btn { width: auto; min-width: 48px; font-size: .875rem; }
.spirit-dock-hover .icon-btn {
  min-height: 28px;
  width: 28px;
  padding: 0;
  font-size: .8125rem;
  box-shadow: var(--shadow-float);
}
.spirit-dock-hover .icon-btn.play-btn {
  width: auto;
  min-width: 36px;
  padding-inline: 6px;
  font-size: .75rem;
}
.spirit-line { flex: 1; min-height: 48px; padding: 6px 8px; border-top: 1px solid var(--border); font-size: .875rem; line-height: 1.55; overflow-y: auto; overflow-wrap: anywhere; color: var(--text); }
.spirit-line :deep(.md-p) { margin: 0; }
.spirit-side textarea { flex: none; width: 100%; font-size: 1rem; line-height: 1.4; padding: 4px 8px; resize: none; border: 1px solid var(--control-line); border-radius: var(--radius); background: var(--surface); cursor: text; }
.spirit-actions { display: grid; gap: 4px; grid-template-columns: repeat(2, minmax(0, 1fr)); }
.btn:not(.ghost) { grid-column: 1 / -1; background: var(--primary); color: #fff; }
.btn:disabled { color: var(--muted); background: var(--disabled); }
.err { margin: 0; color: var(--bad); font-size: .8125rem; }
@media (hover: hover) and (pointer: fine) {
  button:enabled:hover { color: white; background: var(--primary-hover); }
}
</style>
