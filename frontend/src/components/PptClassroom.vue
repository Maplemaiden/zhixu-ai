<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { api } from "../api";
import { abortBackgroundTts, prefetchLinesSerial, useSpeech } from "../composables/useSpeech";
import { renderRichText } from "../utils/renderRichText";
import { clipForSpeak } from "../utils/speakPlain";

/** 课件设计稿尺寸（16:9），主舞台与缩略图按此等比缩放 */
const SLIDE_W = 1280;
const SLIDE_H = 720;

const props = defineProps({
  deck: { type: Object, required: true },
});

const emit = defineEmits(["back", "open-topic", "speech"]);

const current = ref(0);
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
const fullAnswer = ref("");
const captionExpanded = ref(false);
const thumbWindowMax = ref(12);
const { speaking, paused, currentLine, stop: stopSpeech, speakLines, pause, resume } = useSpeech();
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
const caption = computed(() => fullAnswer.value || currentLine.value || lastCaption.value || "");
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
    cancelNextPagePrefetch = prefetchLinesSerial(lines);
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
  fullAnswer.value = "";
  captionExpanded.value = false;
  speakLines(lines, { preferCloud: true });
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
 * @param {{ immediate?: boolean }} [opts] immediate=自动连播，立刻口播；
 *   手动切页：停住才打 TTS；连跳时中间页不请求，避免百炼排队。
 */
function go(i, opts = {}) {
  if (i < 0 || i >= slides.value.length) return;
  askSeq += 1;
  askLoading.value = false;

  const immediate = opts.immediate === true;
  const now = typeof performance !== "undefined" ? performance.now() : Date.now();
  const rapid = !immediate && lastManualGoAt > 0 && now - lastManualGoAt < 480;
  if (!immediate) lastManualGoAt = now;

  haltSpeechPipeline();
  current.value = i;
  if (i + 8 > thumbWindowMax.value) thumbWindowMax.value = Math.min(slides.value.length, i + 8);
  lastCaption.value = "";
  fullAnswer.value = "";
  captionExpanded.value = false;
  scrollActiveThumb();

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
    say("这一段讲完了。可以点「考我一下」，或回看任一页。");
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

async function quickAsk(kind) {
  const s = slide.value;
  if (!s) return;
  fullAnswer.value = "";
  captionExpanded.value = false;
  if (kind === "simplify") {
    say(s.simple || "我们换个说法：先抓住本页标题里的关键词，再对照页脚提示。");
    return;
  }
  if (kind === "example") {
    say(s.example || "可以结合本讲学习台里的案例再看一遍。");
    return;
  }
  if (kind === "review") {
    go(0);
    return;
  }
  if (kind === "quiz") {
    say(s.prompt || `用一句话说明「${s.title}」要你记住什么？`);
  }
}

async function sendAsk() {
  const text = askInput.value.trim();
  if (!text || askLoading.value) return;
  askInput.value = "";

  const s = slide.value;
  // 仅当该页显式配置了预设口播字段时才走本地快捷答复；否则一律请求后端课程答疑，杜绝静默吞消息
  if (s) {
    if (/没听懂|通俗|简单|再讲/.test(text) && s.simple && String(s.simple).trim()) {
      fullAnswer.value = String(s.simple).trim();
      say(s.simple);
      return;
    }
    if (/例子|举例|案例/.test(text) && s.example && String(s.example).trim()) {
      fullAnswer.value = String(s.example).trim();
      say(s.example);
      return;
    }
  }

  const mySeq = ++askSeq;
  askLoading.value = true;
  fullAnswer.value = "知知正在结合本页课件生成解答…";
  try {
    const spoken = pageNarrationText(s);
    const q = [
      `【课件页】${props.deck.chapterTitle} · ${s?.meta || ""} · ${s?.title || ""}`,
      s?.intro ? `本页导语：${s.intro}` : "",
      spoken ? `本页口播：${spoken}` : "",
      `学生问题：${text}`,
    ]
      .filter(Boolean)
      .join("\n");
    const res = await api.ask(q, props.deck.methodId, {
      section: 0,
      sectionLabel: `课件讲解 · ${s?.meta || ""}`,
    });
    if (mySeq !== askSeq) return;
    const ans = res.answer || res.text || "我这边暂时没有生成出回答，请换个问法，或进入知识点学习台。";
    fullAnswer.value = ans;
    captionExpanded.value = ans.length > 72;
    say(clipForSpeak(ans, 360));
  } catch (e) {
    if (mySeq !== askSeq) return;
    const fallback =
      (s?.simple || "先看本页要点。") +
      `（在线答疑暂不可用：${e.message || "网络错误"}。）`;
    fullAnswer.value = fallback;
    say(fallback);
  } finally {
    if (mySeq === askSeq) askLoading.value = false;
  }
}

function bootDeck() {
  haltSpeechPipeline();
  autoPlay.value = false;
  current.value = 0;
  thumbWindowMax.value = 12;
  mode.value = "ppt";
  lastCaption.value = "";
  fullAnswer.value = "";
  captionExpanded.value = false;
  beginNarrationFor(0);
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
  if (v) lastCaption.value = v;
  emitSpeech();
});

watch(
  () => props.deck?.chapterId,
  () => {
    bootDeck();
  },
  { immediate: true }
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

defineExpose({
  stopAll: stopAuto,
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
        <div class="screen" :class="{ 'video-mode': mode === 'video' }">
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
            </div>
          </div>

          <div class="caption-bar" :class="{ live: !!currentLine, empty: !caption, expanded: captionExpanded }">
            <span class="caption-tag">知知</span>
            <div
              v-if="caption"
              class="caption-text"
              :class="{ expanded: captionExpanded }"
              v-html="renderRichText(caption, { math: true })"
            />
            <p v-else class="caption-text">点播放，听知知讲这一页</p>
            <button
              v-if="canExpandCaption"
              type="button"
              class="caption-toggle"
              @click="captionExpanded = !captionExpanded"
            >
              {{ captionExpanded ? "收起" : "展开" }}
            </button>
          </div>

          <div class="screen-bar">
            <div class="screen-controls">
              <button class="control" type="button" :disabled="current === 0" @click="go(current - 1)">← 上一页</button>
              <button class="control primary" type="button" @click="play">
                {{ autoPlay ? "❚❚ 暂停" : "▶ 播放" }}
              </button>
              <button
                class="control"
                type="button"
                :disabled="current >= slides.length - 1"
                @click="go(current + 1)"
              >
                下一页 →
              </button>
              <button type="button" class="chip" @click="quickAsk('simplify')">这页没听懂</button>
              <button type="button" class="chip" @click="quickAsk('example')">举个例子</button>
              <button type="button" class="chip" @click="quickAsk('quiz')">考我一下</button>
              <form class="ask-inline" @submit.prevent="sendAsk">
                <input
                  v-model="askInput"
                  :disabled="askLoading"
                  placeholder="提问本页…" aria-label="提问本页"
                  @keydown.enter="(e) => { if (e.isComposing || e.keyCode === 229) e.preventDefault(); }"
                />
                <button type="submit" :disabled="askLoading">{{ askLoading ? "…" : "问" }}</button>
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
.classroom { min-height: 0; min-width: 0; overflow-y: auto; container: room / inline-size; }
.screen {
  --focus: var(--mint);
  display: flex;
  flex-direction: column;
  gap: 10px;
  height: 100%;
  min-height: 314px;
  padding: 12px 16px;
  color: white;
}
.screen-top { font-size: .8125rem; color: var(--rail-text); justify-content: space-between; flex-wrap: wrap; gap: 4px; }
.live { color: var(--mint); }
.stage-slot { flex: 1; display: grid; grid-template-columns: minmax(0, 1fr); grid-template-rows: minmax(0, 1fr); place-items: center; min-height: 108px; }
.stage-board { position: relative; border-radius: 4px; overflow: hidden; background: #fff; }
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
.caption-bar { flex: none; min-height: 52px; padding: 6px 12px; background: var(--rail-active); border: 1px solid var(--control-line); border-radius: var(--radius); }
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
.screen-bar { flex: none; max-height: clamp(104px, 28dvh, 160px); overflow-y: auto; }
.screen-controls { display: flex; flex-wrap: wrap; align-items: center; justify-content: center; gap: 8px; padding: 4px; }
.control, .chip { color: white; background: var(--rail-active); border: 1px solid var(--rail-text); }
.control.primary { color: var(--rail); background: var(--mint); border-color: transparent; }
.control:disabled, .ask-inline button:disabled { background: var(--rail-active); color: var(--rail-text); border-color: transparent; }
.chip { background: transparent; color: var(--rail-text); border: 0; text-decoration: underline; text-underline-offset: 4px; }
.ask-inline { display: flex; gap: 6px; flex: 1 1 200px; min-width: 0; max-width: 380px; }
.ask-inline input { flex: 1; width: 100%; min-width: 0; height: var(--hit); border-radius: var(--radius); border: 1px solid var(--rail-text); font-size: 1rem; color: white; padding-inline: 10px; background: var(--rail-active); }
.ask-inline input::placeholder { color: var(--rail-text); }
.ask-inline button { min-width: 44px; color: var(--rail); background: #fff; }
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
  .thumb:hover .thumb-viewport { border-color: var(--primary); }
}
@media (max-width: 980px) {
  .ppt-body { grid-template-columns: minmax(0, 1fr) 168px; }
  .crumb, .linkish { display: none; }
}
@container room (max-width: 840px) {
  .screen { padding: 8px; gap: 6px; }
  .screen-controls { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; }
  .screen-controls button { padding: 4px 2px; }
  .ask-inline { grid-column: 1 / -1; max-width: none; }
  .caption-bar { padding: 4px 8px; gap: 6px; }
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
  .screen-controls { gap: 4px; }
}
@media (max-height: 500px) and (min-width: 641px) {
  .screen { gap: 4px; min-height: 270px; padding: 4px 8px; }
  .screen-top { font-size: .75rem; }
  .screen-bar { max-height: 58px; }
  .screen-controls { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; }
  .screen-controls .ask-inline { grid-column: 1 / -1; max-width: none; }
  .caption-text.expanded { max-height: 80px; }
}
</style>
