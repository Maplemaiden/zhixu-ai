<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { api } from "../api";
import { abortBackgroundTts, prefetchLinesSerial, useSpeech } from "../composables/useSpeech";
import { renderRichText } from "../utils/renderRichText";
import { answerToSpeakLines, stripAskSourceCitations } from "../utils/speakPlain";
import PptMarkWheel from "./PptMarkWheel.vue";

/** 课件设计稿尺寸（16:9），主舞台与缩略图按此等比缩放 */
const SLIDE_W = 1280;
const SLIDE_H = 720;

const props = defineProps({
  deck: { type: Object, required: true },
  userId: { type: [String, Number], default: "" },
  startPage: { type: Number, default: 0 },
});

const emit = defineEmits(["back", "open-topic", "speech", "snapshot"]);

const current = ref(Math.max(0, Number(props.startPage) || 0));
const markWheel = ref(null);
const mode = ref("ppt");
const autoPlay = ref(false);
const askInput = ref("");
const askLoading = ref(false);
const thumbRail = ref(null);
const stageSlot = ref(null);
const stageScale = ref(1);
/** 右侧缩略图：按实际槽宽 / 1280 算出的缩放比 */
const thumbScale = ref(0.16);
const lastCaption = ref("");
const captionExpanded = ref(false);
const dockCollapsed = ref(false);
const askOpen = ref(false);
const askMessages = ref([]);
const askThreadEl = ref(null);
/** 问答口播时不要改课件字幕 */
const askSpeaking = ref(false);
const thumbWindowMax = ref(12);
const { speaking, paused, currentLine, stop: stopSpeech, speakLines, pause, resume, setPlaybackRate } = useSpeech();

const RATE_KEY = "zhixu_classroom_rate_v1";
const RATE_OPTIONS = [0.75, 1, 1.25, 1.5, 2];
function loadSpeechRate() {
  try {
    const n = Number(localStorage.getItem(RATE_KEY));
    if (RATE_OPTIONS.includes(n)) return n;
  } catch {
    /* ignore */
  }
  return 1;
}
const speechRate = ref(loadSpeechRate());
setPlaybackRate(speechRate.value);

function formatRate(r) {
  return Number(r) === 1 ? "1.0×" : `${r}×`;
}
function onRateChange(e) {
  const n = Number(e?.target?.value);
  const next = RATE_OPTIONS.includes(n) ? n : 1;
  speechRate.value = next;
  setPlaybackRate(next);
  try {
    localStorage.setItem(RATE_KEY, String(next));
  } catch {
    /* ignore */
  }
}
let advanceTimer = null;
let nextPagePrefetchTimer = null;
/** @type {(() => void) | null} */
let cancelNextPagePrefetch = null;
/** 连点缩略图时：只对「停住的那一页」开口播，避免中间页把百炼堵死 */
let narrateTimer = null;
let narrateGen = 0;
let lastManualGoAt = 0;
let stageRo = null;
let thumbRo = null;
let askSeq = 0;

const slides = computed(() => props.deck?.slides || []);
const slide = computed(() => slides.value[current.value] || null);
const caption = computed(() =>
  askSpeaking.value ? lastCaption.value || "" : currentLine.value || lastCaption.value || ""
);
const canExpandCaption = computed(() => caption.value.length > 72 || caption.value.includes("\n"));

function shouldLoadThumb(i) {
  return i <= thumbWindowMax.value || Math.abs(i - current.value) <= 6;
}

function onThumbScroll(e) {
  const el = e.target;
  if (!el) return;
  const ratio = (el.scrollTop + el.clientHeight * 2) / Math.max(1, el.scrollHeight);
  const target = Math.ceil(slides.value.length * ratio) + 6;
  if (target > thumbWindowMax.value) thumbWindowMax.value = Math.min(slides.value.length, target);
}

function emitSpeech() {
  emit("speech", {
    speaking: speaking.value,
    paused: paused.value,
    line: currentLine.value || "",
  });
}

/** 这一页要讲的话；来自 knowledge/narration（已按句拆好），未导入时只报页码 */
function lectureLines(s, pageIndex = 0) {
  if (!s) return [];
  if (Array.isArray(s.narration) && s.narration.length) {
    return s.narration.map((x) => String(x).trim()).filter(Boolean);
  }
  return [`请看第 ${pageIndex + 1} 页。`];
}

function pageNarrationText(s) {
  const lines = Array.isArray(s?.narration) ? s.narration : [];
  const joined = lines.map((x) => String(x).trim()).filter(Boolean).join("");
  return joined.slice(0, 480);
}

function say(text) {
  const lines = String(text || "")
    .split(/\n+/)
    .map((x) => x.trim())
    .filter(Boolean);
  if (!lines.length) return;
  // 课件坚持知知云音色，失败也不掉系统音（避免中途突然换声）
  speakLines(lines, { preferCloud: true });
}

function narrateCurrent() {
  beginNarrationFor(current.value);
}

function clearNextPagePrefetch() {
  if (nextPagePrefetchTimer) {
    clearTimeout(nextPagePrefetchTimer);
    nextPagePrefetchTimer = null;
  }
  cancelNextPagePrefetch?.();
  cancelNextPagePrefetch = null;
}

function clearNarrateTimer() {
  if (narrateTimer) {
    clearTimeout(narrateTimer);
    narrateTimer = null;
  }
}

/** 进当前页后：串行按句预取下一页（低优先级，不堵本页首句；不整页并行） */
function schedulePrefetchNextPage(pageIndex) {
  clearNextPagePrefetch();
  const next = slides.value[pageIndex + 1];
  if (!next) return;
  const lines = lectureLines(next, pageIndex + 1);
  if (!lines.length) return;
  // 本页首句先出声；再晚一点预取下一页，避免和当前页抢百炼
  nextPagePrefetchTimer = setTimeout(() => {
    nextPagePrefetchTimer = null;
    cancelNextPagePrefetch = prefetchLinesSerial(lines, { allowCloud: false });
  }, 1800);
}

function clearAdvance() {
  if (advanceTimer) {
    clearTimeout(advanceTimer);
    advanceTimer = null;
  }
}

/** 立刻停旧播 + 取消一切后台合成；页面可先切过去 */
function haltSpeechPipeline() {
  clearNarrateTimer();
  clearNextPagePrefetch();
  clearAdvance();
  narrateGen += 1;
  abortBackgroundTts();
  stopSpeech();
  emitSpeech();
}

function beginNarrationFor(pageIndex) {
  const lines = lectureLines(slides.value[pageIndex], pageIndex);
  if (!lines.length) return;
  askSpeaking.value = false;
  captionExpanded.value = false;
  speakLines(lines, { preferCloud: true, staticOnly: true });
  schedulePrefetchNextPage(pageIndex);
}

function scrollActiveThumb() {
  nextTick(() => {
    const el = thumbRail.value?.querySelector(".thumb.active");
    el?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  });
}

function fitStage() {
  const el = stageSlot.value;
  if (!el) return;
  const { clientWidth: w, clientHeight: h } = el;
  if (!w || !h) return;
  stageScale.value = Math.min(w / SLIDE_W, h / SLIDE_H);
}

function toggleDock() {
  dockCollapsed.value = !dockCollapsed.value;
  nextTick(() => fitStage());
}

function fitThumbs() {
  const rail = thumbRail.value;
  if (!rail) return;
  const sample = rail.querySelector(".thumb-viewport");
  const w = sample?.clientWidth || rail.clientWidth;
  if (!w) return;
  // 留出 4px 边框，避免裁切
  thumbScale.value = Math.max(0.05, (w - 4) / SLIDE_W);
}

/**
 * @param {number} i
 * @param {{ immediate?: boolean, silent?: boolean }} [opts] immediate=自动连播，立刻口播；
 *   silent=只翻页不开口；手动切页：停住才打 TTS；连跳时中间页不请求，避免百炼排队。
 */
function go(i, opts = {}) {
  if (i < 0 || i >= slides.value.length) return;

  const immediate = opts.immediate === true;
  const silent = opts.silent === true;
  const now = typeof performance !== "undefined" ? performance.now() : Date.now();
  const rapid = !immediate && !silent && lastManualGoAt > 0 && now - lastManualGoAt < 480;
  if (!immediate && !silent) lastManualGoAt = now;

  haltSpeechPipeline();
  current.value = i;
  if (i + 8 > thumbWindowMax.value) thumbWindowMax.value = Math.min(slides.value.length, i + 8);
  lastCaption.value = "";
  captionExpanded.value = false;
  if (!immediate) autoPlay.value = false;
  scrollActiveThumb();

  if (silent) return;

  if (immediate || !rapid) {
    beginNarrationFor(i);
    return;
  }
  // 连点缩略图：等停住再讲，中间页不打 TTS
  const my = narrateGen;
  narrateTimer = setTimeout(() => {
    narrateTimer = null;
    if (my !== narrateGen || current.value !== i) return;
    beginNarrationFor(i);
  }, 340);
}

function advance() {
  if (!autoPlay.value) return;
  if (current.value >= slides.value.length - 1) {
    autoPlay.value = false;
    mode.value = "ppt";
    say("这一段讲完了。可以回看任一页，或在下面提问。");
    return;
  }
  go(current.value + 1, { immediate: true });
}

function stopAuto() {
  autoPlay.value = false;
  haltSpeechPipeline();
}

function play() {
  if (autoPlay.value) {
    stopAuto();
    mode.value = "ppt";
    return;
  }
  if (current.value >= slides.value.length - 1) current.value = 0;
  mode.value = "video";
  autoPlay.value = true;
  narrateCurrent();
}

function setMode(m) {
  mode.value = m;
  if (m === "video") {
    if (!autoPlay.value) play();
    return;
  }
  autoPlay.value = false;
  clearAdvance();
}

function pageAskQuestion(userText) {
  const s = slide.value;
  const spoken = pageNarrationText(s);
  return [
    `【课件页】${props.deck.chapterTitle} · ${s?.meta || ""} · ${s?.title || ""}`,
    s?.intro ? `本页导语：${s.intro}` : "",
    spoken ? `本页口播：${spoken}` : "",
    `学生问题：${userText}`,
  ]
    .filter(Boolean)
    .join("\n");
}

function scrollAskThread() {
  nextTick(() => {
    const el = askThreadEl.value;
    if (el) el.scrollTop = el.scrollHeight;
  });
}

async function askAboutPage(userText) {
  const s = slide.value;
  const text = String(userText || "").trim();
  if (!s || !text || askLoading.value) return;

  autoPlay.value = false;
  haltSpeechPipeline();
  askSpeaking.value = true;

  const history = askMessages.value
    .filter((m) => m.role === "user" || m.role === "assistant")
    .slice(-6)
    .map((m) => ({ role: m.role, text: String(m.text || "") }));

  const mySeq = ++askSeq;
  askLoading.value = true;
  askOpen.value = true;
  askMessages.value.push({ role: "user", text });
  scrollAskThread();
  try {
    const res = await api.ask(pageAskQuestion(text), props.deck.methodId, {
      section: 0,
      sectionLabel: `课件讲解 · ${s?.meta || ""}`,
      history,
    });
    if (mySeq !== askSeq) return;
    const ans = stripAskSourceCitations(
      res.answer || res.text || "我这边暂时没有生成出回答，请换个问法，或进入本讲学习台。"
    );
    askMessages.value.push({ role: "assistant", text: ans });
    scrollAskThread();
    const lines = answerToSpeakLines(ans);
    if (lines.length) speakLines(lines, { preferCloud: true });
  } catch (e) {
    if (mySeq !== askSeq) return;
    const fallback = `先看本页标题和要点。（在线答疑暂不可用：${e.message || "网络错误"}。）`;
    askMessages.value.push({ role: "assistant", text: fallback });
    scrollAskThread();
    speakLines([fallback], { preferCloud: true });
  } finally {
    if (mySeq === askSeq) askLoading.value = false;
  }
}

function sendAsk() {
  const text = askInput.value.trim();
  if (!text || askLoading.value) return;
  askInput.value = "";
  askAboutPage(text);
}

function toggleAskThread() {
  askOpen.value = !askOpen.value;
  if (askOpen.value) scrollAskThread();
}

function clampPage(i) {
  const n = slides.value.length;
  if (!n) return 0;
  return Math.max(0, Math.min(n - 1, Math.floor(Number(i) || 0)));
}

function bootDeck() {
  askSeq += 1;
  askLoading.value = false;
  haltSpeechPipeline();
  autoPlay.value = false;
  current.value = clampPage(props.startPage);
  thumbWindowMax.value = Math.max(12, current.value + 8);
  mode.value = "ppt";
  lastCaption.value = "";
  captionExpanded.value = false;
  askOpen.value = false;
  askMessages.value = [];
  if (current.value === 0) beginNarrationFor(0);
  scrollActiveThumb();
  nextTick(() => {
    fitStage();
    fitThumbs();
  });
}

watch(speaking, (now, prev) => {
  emitSpeech();
  if (!(prev && !now && autoPlay.value)) return;
  clearAdvance();
  advanceTimer = setTimeout(() => {
    if (autoPlay.value && !speaking.value) advance();
  }, 700);
});

watch(paused, () => {
  emitSpeech();
});

watch(currentLine, (v) => {
  if (v && !askSpeaking.value) lastCaption.value = v;
  emitSpeech();
});

watch(
  () => props.deck?.chapterId,
  () => {
    bootDeck();
  },
  { immediate: true }
);

watch(
  () => props.startPage,
  (p) => {
    const i = clampPage(p);
    if (current.value !== i) go(i, { silent: true });
  }
);

watch(stageSlot, (el) => {
  stageRo?.disconnect();
  stageRo = null;
  if (!el) return;
  fitStage();
  if (typeof ResizeObserver === "undefined") return;
  stageRo = new ResizeObserver(() => fitStage());
  stageRo.observe(el);
});

watch(thumbRail, (el) => {
  thumbRo?.disconnect();
  thumbRo = null;
  if (!el) return;
  nextTick(() => {
    fitThumbs();
    if (typeof ResizeObserver === "undefined") return;
    thumbRo = new ResizeObserver(() => fitThumbs());
    thumbRo.observe(el);
    const vp = el.querySelector(".thumb-viewport");
    if (vp) thumbRo.observe(vp);
  });
});

function onWinResize() {
  fitStage();
  fitThumbs();
}

onMounted(() => {
  window.addEventListener("resize", onWinResize);
  nextTick(onWinResize);
});

onBeforeUnmount(() => {
  haltSpeechPipeline();
  autoPlay.value = false;
  emit("speech", { speaking: false, line: "" });
  stageRo?.disconnect();
  thumbRo?.disconnect();
  window.removeEventListener("resize", onWinResize);
});

function onSnapshot(payload) {
  emit("snapshot", payload);
}

function onStageClick(e) {
  if (e.target.closest("button, a, input, textarea, label, select, .ask-pane, .caption-bar")) return;
  const board = e.currentTarget;
  const rect = board.getBoundingClientRect();
  if (!rect.width) return;
  const x = e.clientX - rect.left;
  if (x < rect.width * 0.22) go(current.value - 1);
  else go(current.value + 1);
}

defineExpose({
  stopAll: stopAuto,
  goToPage: go,
  onSnapDone(ok, msg) {
    markWheel.value?.onSnapDone?.(ok, msg);
  },
  toggleNarration() {
    if (!speaking.value) narrateCurrent();
    else if (paused.value) resume();
    else pause();
  },
});
</script>

<template>
  <div class="ppt-shell" v-if="deck && slide">
    <header class="ppt-top">
      <div class="top-left">
        <button class="back-btn" type="button" @click="stopAuto(); $emit('back')">← 返回</button>
        <div class="brand"><i>知</i><span>知序 AI</span></div>
        <span class="crumb">{{ deck.chapterTitle }} · 课件讲解</span>
        <slot name="mobile-assistant" />
      </div>
      <div class="top-right">
        <div class="mode-switch">
          <button type="button" :class="{ active: mode === 'ppt' }" @click="setMode('ppt')">▣ PPT</button>
          <button type="button" :class="{ active: mode === 'video' }" @click="setMode('video')">▶ 自动</button>
        </div>
        <span class="pill">{{ String(current + 1).padStart(2, "0") }} / {{ String(slides.length).padStart(2, "0") }}</span>
        <button type="button" class="linkish" @click="$emit('open-topic', deck.topicId)">进入学习台 →</button>
      </div>
    </header>

    <div class="ppt-body">
      <section class="classroom">
          <div class="screen" :class="{ 'video-mode': mode === 'video', 'dock-collapsed': dockCollapsed }">
          <div class="screen-top">
            <span class="live">{{ speaking ? "知知讲解中" : autoPlay ? "自动演示 · 播放中" : "课件 · 正在学习" }}</span>
            <span>《决策理论与方法》</span>
          </div>

          <div class="stage-slot" ref="stageSlot">
            <div
              class="stage-board"
              :style="{
                width: `${SLIDE_W * stageScale}px`,
                height: `${SLIDE_H * stageScale}px`,
              }"
              @click="onStageClick"
            >
              <div
                class="slide-surface"
                :class="{ 'is-image': !!slide.image }"
                :style="{
                  width: `${SLIDE_W}px`,
                  height: `${SLIDE_H}px`,
                  transform: `scale(${stageScale})`,
                }"
              >
                <div class="video-badge">自动演示 · 课件轮播</div>
                <template v-if="slide.image">
                  <img class="slide-photo" :src="slide.image" :alt="slide.title" draggable="false" />
                </template>
                <template v-else>
                  <span class="slide-meta">{{ slide.meta }}</span>
                  <h2>{{ slide.title }}</h2>
                  <p class="slide-intro">{{ slide.intro }}</p>
                  <div class="slide-body" v-html="slide.body" />
                  <div class="slide-foot">
                    <span>{{ slide.footer }}</span>
                    <b>知序 AI · 决策理论助教</b>
                  </div>
                </template>
              </div>
              <PptMarkWheel
                ref="markWheel"
                :page-index="current"
                :chapter-id="deck.chapterId || ''"
                :user-id="userId"
                :slide-src="slide.image || ''"
                :slide-title="slide.title || ''"
                @snapshot="onSnapshot"
              />
            </div>
            <div id="ppt-mark-dock" class="ppt-mark-dock" />
          </div>

          <div class="screen-dock" :class="{ collapsed: dockCollapsed }">
            <button
              type="button"
              class="dock-fold"
              :aria-expanded="!dockCollapsed"
              :aria-label="dockCollapsed ? '展开讲解栏' : '折叠讲解栏'"
              :title="dockCollapsed ? '展开讲解栏' : '折叠讲解栏'"
              @click="toggleDock"
            >
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <path v-if="dockCollapsed" d="M5 15.2 12 8.8 19 15.2" />
                <path v-else d="M5 8.8 12 15.2 19 8.8" />
              </svg>
            </button>
            <div
              v-show="!dockCollapsed"
              class="caption-bar"
              :class="{ live: !!currentLine, empty: !caption, expanded: captionExpanded }"
            >
              <span class="caption-tag">知知</span>
              <div
                v-if="caption"
                class="caption-text"
                :class="{ expanded: captionExpanded }"
                v-html="renderRichText(caption, { math: true })"
              />
              <p v-else class="caption-text">点击课件翻页，听知知讲这一页</p>
              <label class="rate-ctl">
                <span class="rate-ctl-label">倍速</span>
                <select :value="speechRate" aria-label="口播倍速" @change="onRateChange">
                  <option v-for="r in RATE_OPTIONS" :key="r" :value="r">{{ formatRate(r) }}</option>
                </select>
              </label>
              <button
                v-if="canExpandCaption"
                type="button"
                class="caption-toggle"
                @click="captionExpanded = !captionExpanded"
              >
                {{ captionExpanded ? "收起" : "展开" }}
              </button>
            </div>

            <div v-show="!dockCollapsed" class="ask-pane">
              <div
                v-if="askOpen"
                ref="askThreadEl"
                class="ask-thread"
                role="log"
                aria-live="polite"
                aria-label="课件问答"
              >
                <div class="ask-thread-head">
                  <span>问答</span>
                  <button type="button" class="ask-thread-btn" :disabled="!askMessages.length" @click="askMessages = []">清空</button>
                </div>
                <p v-if="!askMessages.length && !askLoading" class="ask-empty">还没有问答。问一句，知知会记着这次对话。</p>
                <div
                  v-for="(m, i) in askMessages"
                  :key="i"
                  class="ask-bubble"
                  :class="m.role"
                >
                  <div
                    v-if="m.role === 'assistant'"
                    class="ask-bubble-body"
                    v-html="renderRichText(m.text, { math: true })"
                  />
                  <p v-else class="ask-bubble-body">{{ m.text }}</p>
                </div>
                <div v-if="askLoading" class="ask-bubble assistant">
                  <p class="ask-bubble-body">知知正在想…</p>
                </div>
              </div>
              <form class="ask-inline" @submit.prevent="sendAsk">
                <input
                  v-model="askInput"
                  :disabled="askLoading"
                  placeholder="问知知…"
                  aria-label="问知知"
                  @keydown.enter="(e) => { if (e.isComposing || e.keyCode === 229) e.preventDefault(); }"
                />
                <button type="submit" class="ask-send" :disabled="askLoading">{{ askLoading ? "…" : "问" }}</button>
                <button
                  type="button"
                  class="ask-expand"
                  :aria-expanded="askOpen"
                  :aria-label="askOpen ? '收起问答' : '展开问答'"
                  :title="askOpen ? '收起问答' : '展开问答'"
                  @click="toggleAskThread"
                >
                  {{ askOpen ? "收起" : "展开" }}
                </button>
              </form>
            </div>
          </div>
        </div>
      </section>

      <aside class="thumb-rail" ref="thumbRail" aria-label="课件缩略图" @scroll.passive="onThumbScroll">
        <button
          v-for="(s, i) in slides"
          :key="i"
          type="button"
          class="thumb"
          :class="{ active: i === current }"
          @click="go(i)"
        >
          <span class="thumb-num">{{ String(i + 1).padStart(2, "0") }}</span>
          <span class="thumb-title" aria-hidden="true">{{ s.title }}</span>
          <div class="thumb-viewport">
            <img
              v-if="s.image && shouldLoadThumb(i)"
              class="thumb-photo"
              :src="s.image"
              :alt="s.title"
              loading="lazy"
              draggable="false"
            />
            <div v-else-if="s.image" class="thumb-placeholder">{{ s.title || `第 ${i + 1} 页` }}</div>
            <div
              v-else
              class="slide-surface thumb-surface"
              :style="{
                width: `${SLIDE_W}px`,
                height: `${SLIDE_H}px`,
                transform: `scale(${thumbScale})`,
              }"
              aria-hidden="true"
            >
              <span class="slide-meta">{{ s.meta }}</span>
              <h2>{{ s.title }}</h2>
              <p class="slide-intro">{{ s.intro }}</p>
              <div class="slide-body" v-html="s.body" />
              <div class="slide-foot">
                <span>{{ s.footer }}</span>
                <b>知序 AI</b>
              </div>
            </div>
          </div>
        </button>
      </aside>
    </div>
  </div>
</template>

<style scoped>
/* 课件保留原 1280 × 720 教材坐标，壳层只给 stageSlot 和缩略图分配空间。 */
.ppt-shell {
  --navy: var(--rail);
  --paper: var(--bg);
  --sub: var(--muted);
  --line: var(--border);
  height: 100dvh;
  min-height: 340px;
  display: flex;
  flex-direction: column;
  background: var(--rail);
}
.ppt-top, .top-left, .top-right, .mode-switch, .brand, .caption-bar, .screen-top { display: flex; align-items: center; gap: 10px; }
.ppt-top {
  flex: none;
  justify-content: space-between;
  flex-wrap: wrap;
  min-height: 58px;
  padding: 6px clamp(12px, 2vw, 24px);
  background: var(--surface);
  border-bottom: 1px solid var(--border);
}
.top-left, .top-right { min-width: 0; }
button { flex: none; border: 0; padding: 6px 12px; border-radius: var(--radius); background: transparent; color: var(--primary); font-size: .875rem; font-weight: 600; line-height: 1.45; min-height: var(--hit); }
.back-btn { color: var(--text); border: 1px solid var(--control-line); }
.brand { flex: none; color: var(--ink); font-weight: 700; }
.brand i { display: none; }
.crumb { color: var(--muted); font-size: .875rem; }
.pill { color: var(--text); font-weight: 600; font-size: .9375rem; white-space: nowrap; }
.mode-switch { gap: 2px; border-radius: var(--radius); padding: 2px; background: transparent; }
.mode-switch button { color: var(--muted); }
.mode-switch button.active { color: var(--primary); background: var(--nav-active); font-weight: 700; }
.ppt-body {
  flex: 1;
  min-height: 0;
  display: grid;
  grid-template-columns: minmax(0, 1fr) clamp(190px, 17vw, 256px);
  grid-template-rows: minmax(0, 1fr);
}
.classroom { min-height: 0; min-width: 0; overflow: hidden; container: room / inline-size; }
.screen {
  --focus: var(--mint);
  display: flex;
  flex-direction: column;
  gap: 8px;
  height: 100%;
  min-height: 0;
  padding: 8px 16px 10px;
  color: white;
}
.screen-top { font-size: .8125rem; color: var(--rail-text); justify-content: space-between; flex-wrap: wrap; gap: 4px; }
.live { color: var(--mint); }
.stage-slot { position: relative; flex: 1; display: grid; grid-template-columns: minmax(0, 1fr); grid-template-rows: minmax(0, 1fr); place-items: center; min-height: 108px; }
.stage-board { position: relative; grid-area: 1 / 1; border-radius: 4px; overflow: hidden; background: #fff; cursor: pointer; }
.ppt-mark-dock {
  grid-area: 1 / 1;
  position: absolute;
  inset: 0;
  z-index: 5;
  pointer-events: none;
}
.slide-surface {
  position: absolute;
  left: 0;
  top: 0;
  transform-origin: top left;
  background: #fbfcf8;
  display: flex;
  flex-direction: column;
  padding: 42px 56px 36px;
  box-sizing: border-box;
  overflow: hidden;
  color: var(--ink);
}
.slide-surface.is-image {
  padding: 0;
  background: #0b1724;
}
.slide-photo {
  width: 100%;
  height: 100%;
  object-fit: contain;
  display: block;
  background: #0b1724;
  user-select: none;
}
.thumb-photo {
  width: 100%;
  height: 100%;
  object-fit: contain;
  display: block;
  background: #0b1724;
  user-select: none;
  pointer-events: none;
}
.video-badge {
  display: none;
  position: absolute;
  right: 28px;
  top: 24px;
  background: var(--rail);
  color: #fff;
  border-radius: var(--radius);
  padding: 6px 12px;
  font-size: 12px;
  font-weight: 800;
}
.video-mode .video-badge {
  display: block;
}
.slide-meta {
  font-size: 14px;
  font-weight: 900;
  color: var(--teal);
  letter-spacing: 0.16em;
  flex: 0 0 auto;
}
.slide-surface h2 {
  font-size: 44px;
  letter-spacing: -0.04em;
  line-height: 1.18;
  margin: 16px 0 10px;
  flex: 0 0 auto;
}
.slide-intro {
  font-size: 18px;
  color: #536579;
  line-height: 1.55;
  margin: 0;
  max-width: 920px;
  flex: 0 0 auto;
}
.slide-body {
  flex: 1;
  min-height: 0;
  display: flex;
  align-items: center;
  padding: 18px 0;
  overflow: hidden;
}
.slide-foot {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  font-size: 13px;
  color: #7b8b93;
  border-top: 1px solid #e5ece8;
  padding-top: 14px;
  flex: 0 0 auto;
}
.slide-foot b {
  color: var(--teal);
}
.screen-dock {
  flex: none;
  display: flex;
  flex-direction: column;
  align-items: stretch;
  gap: 6px;
  position: relative;
}
.dock-fold {
  position: relative;
  align-self: center;
  z-index: 3;
  display: grid;
  place-items: center;
  width: 52px;
  height: 18px !important;
  min-height: 0 !important;
  min-width: 0;
  margin: 0 0 -7px;
  padding: 0 !important;
  border-radius: 8px 8px 0 0 !important;
  border: 1px solid var(--control-line) !important;
  border-bottom: 0 !important;
  background: var(--rail-active) !important;
  color: var(--rail-text) !important;
  box-shadow: none;
  cursor: pointer;
  line-height: 0;
}
.dock-fold::before {
  content: "";
  position: absolute;
  inset: -8px -10px;
}
.dock-fold svg {
  width: 18px;
  height: 18px;
  fill: none;
  stroke: currentColor;
  stroke-width: 2.1;
  stroke-linecap: round;
  stroke-linejoin: round;
}
.screen-dock.collapsed {
  gap: 0;
}
.screen-dock.collapsed .dock-fold {
  margin: 0;
  height: 20px !important;
  border-bottom: 0 !important;
}
.screen.dock-collapsed {
  gap: 4px;
  padding-bottom: 0;
}
.caption-bar { flex: none; min-height: 40px; padding: 4px 12px; background: var(--rail-active); border: 1px solid var(--control-line); border-radius: var(--radius); }
.caption-bar.live { border-color: var(--mint); }
.caption-tag { flex: none; color: var(--mint); font-size: .875rem; padding: 4px; font-weight: 650; }
.caption-text {
  margin: 0;
  flex: 1;
  min-width: 0;
  font-size: .9375rem;
  line-height: 1.6;
  overflow-wrap: anywhere;
  max-height: 3.2em;
  overflow-y: auto;
  scroll-padding: 0;
}
.caption-text.expanded { max-height: min(22dvh, 160px); }
.caption-text :deep(.md-p), .caption-text :deep(.md-h) { margin: 0; color: inherit; }
.caption-toggle { padding-inline: 8px; color: var(--mint); text-decoration: underline; text-underline-offset: 3px; }
.rate-ctl { flex: none; display: flex; align-items: center; gap: 6px; color: var(--rail-text); font-size: .8125rem; }
.rate-ctl select {
  height: var(--tool);
  min-height: 32px;
  padding: 0 6px;
  border-radius: var(--radius);
  border: 1px solid var(--rail-text);
  background: var(--rail-active);
  color: #fff;
  font-size: .8125rem;
  font-weight: 650;
}
.ask-pane { position: relative; flex: none; display: flex; flex-direction: column; gap: 6px; z-index: 4; }
.ask-thread {
  display: flex;
  flex-direction: column;
  gap: 8px;
  max-height: min(36vh, 280px);
  overflow-y: auto;
  padding: 8px 10px 10px;
  border-radius: var(--radius);
  border: 1px solid var(--control-line);
  background: #1c2620;
  box-shadow: 0 -8px 22px rgba(0, 0, 0, 0.28);
}
.ask-thread-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  color: var(--mint);
  font-size: .8125rem;
  font-weight: 650;
  position: sticky;
  top: 0;
  background: #1c2620;
  padding-bottom: 4px;
  z-index: 1;
}
.ask-thread-btn {
  min-height: 28px !important;
  padding: 0 8px !important;
  color: var(--rail-text) !important;
  background: transparent !important;
  text-decoration: underline;
  text-underline-offset: 3px;
}
.ask-bubble { display: flex; }
.ask-bubble.user { justify-content: flex-end; }
.ask-bubble.assistant { justify-content: flex-start; }
.ask-bubble-body {
  margin: 0;
  max-width: 92%;
  padding: 7px 10px;
  border-radius: 10px;
  font-size: .875rem;
  line-height: 1.55;
  overflow-wrap: anywhere;
}
.ask-bubble.user .ask-bubble-body { background: var(--mint); color: var(--rail); }
.ask-bubble.assistant .ask-bubble-body { background: var(--rail-active); color: #edf6ee; }
.ask-bubble-body :deep(.md-p), .ask-bubble-body :deep(.md-h) { margin: 0; color: inherit; }
.ask-empty {
  margin: 0;
  color: var(--rail-text);
  font-size: .875rem;
  line-height: 1.5;
  padding: 4px 2px 6px;
}
.ask-inline { display: flex; gap: 6px; min-width: 0; }
.ask-inline input { flex: 1; width: 100%; min-width: 0; height: var(--hit); border-radius: var(--radius); border: 1px solid var(--rail-text); font-size: 1rem; color: white; padding-inline: 10px; background: var(--rail-active); }
.ask-inline input::placeholder { color: var(--rail-text); }
.ask-send { min-width: 44px; color: var(--rail); background: #fff; }
.ask-expand {
  min-width: 52px;
  color: #edf6ee;
  background: var(--rail-active);
  border: 1px solid var(--rail-text);
}
.ask-send:disabled { background: var(--rail-active); color: var(--rail-text); border-color: transparent; }
.thumb-rail {
  min-height: 0;
  display: flex;
  flex-direction: column;
  gap: 12px;
  overflow-y: auto;
  overscroll-behavior: contain;
  padding: 12px 12px 224px;
  scroll-padding: 12px 12px 224px;
  background: var(--bg);
}
.thumb { flex: none; min-width: 0; padding: 0; text-align: left; display: grid; grid-template-columns: auto minmax(0, 1fr); align-items: center; gap: 4px 8px; }
.thumb-num { color: var(--muted); font-size: .875rem; }
.thumb-title { font-size: .875rem; color: var(--text); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.thumb.active :is(.thumb-num, .thumb-title) { color: var(--primary); font-weight: 700; }
.thumb-viewport { grid-column: 1 / -1; width: 100%; position: relative; aspect-ratio: 16 / 9; border-radius: 2px; overflow: hidden; border: 2px solid var(--border); background: var(--surface); }
.thumb.active .thumb-viewport { border-color: var(--primary); outline: 1px solid var(--primary); }
.thumb-placeholder { width: 100%; height: 100%; display: grid; place-items: center; background: var(--rail); color: var(--rail-text); font-size: .8125rem; padding: 6px; }
.thumb-surface { position: absolute; left: 0; top: 0; transform-origin: top left; pointer-events: none; user-select: none; }
/* v-html 课件块（设计稿字号，靠外层 scale/zoom 缩小） */
.slide-surface :deep(.ppt-bullets) {
  margin: 0;
  padding-left: 1.2em;
  font-size: 24px;
  line-height: 1.55;
  color: #274b49;
}
.slide-surface :deep(.ppt-bullets li) {
  margin: 10px 0;
}
.slide-surface :deep(.condition) {
  display: flex;
  align-items: stretch;
  gap: 16px;
  max-width: 980px;
  width: 100%;
}
.slide-surface :deep(.condition .node) {
  border: 1px solid #d7e3db;
  background: #fff;
  border-radius: 14px;
  padding: 22px;
  flex: 1;
  min-height: 96px;
  display: flex;
  align-items: center;
  justify-content: center;
  text-align: center;
  font-size: 24px;
  font-weight: 800;
}
.slide-surface :deep(.condition .node.em) {
  background: #daf0e4;
  border-color: #a8d9bd;
  color: #125e55;
}
.slide-surface :deep(.condition .arrow) {
  align-self: center;
  font-size: 30px;
  color: var(--teal);
}
.slide-surface :deep(.data-table) {
  width: min(900px, 100%);
  border-collapse: separate;
  border-spacing: 0;
  font-size: 20px;
  border: 1px solid #d8e5df;
  border-radius: 12px;
  overflow: hidden;
  background: #fff;
}
.slide-surface :deep(.data-table th),
.slide-surface :deep(.data-table td) {
  padding: 14px 12px;
  text-align: center;
  border-bottom: 1px solid #e0e9e5;
}
.slide-surface :deep(.data-table th) {
  background: #e7f2eb;
  color: #205c54;
}
.slide-surface :deep(.data-table td:first-child) {
  font-weight: 800;
}
.slide-surface :deep(.equations) {
  display: grid;
  gap: 12px;
  max-width: 900px;
  width: 100%;
}
.slide-surface :deep(.equation) {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  border: 1px solid #dce7e0;
  background: #fff;
  border-radius: 12px;
  padding: 16px 20px;
  font-size: 22px;
  font-weight: 800;
}
.slide-surface :deep(.equation.highlight) {
  border-color: #79bfaa;
  background: #e2f3e8;
  color: #105b51;
}
.slide-surface :deep(.equation small) {
  font-size: 14px;
  color: #688076;
  font-weight: 500;
}
.slide-surface :deep(.result) {
  display: flex;
  align-items: center;
  gap: 18px;
  flex-wrap: wrap;
}
.slide-surface :deep(.big-number) {
  font-size: 72px;
  font-weight: 900;
  letter-spacing: -0.06em;
  color: var(--teal);
}
.slide-surface :deep(.result-rule) {
  font-size: 24px;
  font-weight: 800;
  max-width: 360px;
}
@media (hover: hover) and (pointer: fine) {
  .ppt-top button:enabled:hover { background: var(--primary-soft); color: var(--primary-hover); }
  .screen button:enabled:hover { background: #fff; color: var(--rail); }
  .screen .dock-fold:enabled:hover {
    background: #2e3a32 !important;
    color: #edf6ee !important;
  }
  .thumb:hover .thumb-viewport { border-color: var(--primary); }
}
@media (max-width: 980px) {
  .ppt-body { grid-template-columns: minmax(0, 1fr) 168px; }
  .crumb, .linkish { display: none; }
}
@container room (max-width: 840px) {
  .screen { padding: 8px; gap: 6px; }
  .ask-inline { flex-basis: 100%; max-width: none; }
  .caption-bar { padding: 4px 8px; gap: 6px; }
  .rate-ctl-label { display: none; }
}
@media (max-width: 720px), (orientation: landscape) and (max-height: 500px) and (max-width: 1000px) and (pointer: coarse) {
  .ppt-top { gap: 4px; min-height: 52px; padding: 4px 8px; }
  .top-left, .top-right { gap: 4px; }
  .brand, .crumb, .linkish { display: none; }
  .top-right { flex-wrap: wrap; justify-content: space-between; }
  .top-left button, .mode-switch button { padding: 4px 8px; }
  .back-btn { min-height: 44px; }
  .thumb-rail { padding: 8px; scroll-padding: 8px; }
}
@media (max-width: 640px) {
  .ppt-shell { min-height: 450px; }
  .ppt-body { grid-template-columns: minmax(0, 1fr); grid-template-rows: minmax(0, 1fr) 128px; }
  .thumb-rail { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 138px), 1fr)); padding: 8px 8px max(8px, env(safe-area-inset-bottom)); gap: 12px; }
  .thumb { min-width: 0; }
  .thumb-viewport { width: min(100%, 144px); }
  .screen-top { font-size: .75rem; }
  .caption-text { font-size: .875rem; }
}
@media (max-width: 360px) {
  .ppt-top { padding-inline: 4px; }
  .pill { font-size: .8125rem; }
  .mode-switch button, .top-left button { padding-inline: 4px; }
  .ask-inline { gap: 4px; }
}
@media (max-height: 500px) and (min-width: 641px) {
  .screen { gap: 4px; min-height: 0; padding: 4px 8px; }
  .screen-top { font-size: .75rem; }
  .ask-inline { flex-basis: 100%; max-width: none; }
  .caption-text.expanded { max-height: 80px; }
}
</style>
