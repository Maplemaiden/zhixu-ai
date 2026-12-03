<script setup>
/**
 * 浮层知知 · Q 版竖版短片槽位。
 * - 短片播放 / 原位暂停：video
 * - 讲话但没有短片（TTS）：读书静帧挡嘴
 * - 不说话：闭嘴待命 + 眨眼
 */
import { computed, onMounted, onUnmounted, ref, watch } from "vue";

const IDLE_OPEN = "/avatar/idle/gen-open.webp";
const IDLE_MID = "/avatar/idle/gen-mid.webp";
const IDLE_SHUT = "/avatar/idle/gen-shut.webp";
const IDLE_FPS = 24;
const IDLE_HOLD = 58;

const props = defineProps({
  src: { type: String, default: "" },
  poster: { type: String, default: "/avatar/idle/gen-reading.webp" },
  playing: { type: Boolean, default: false },
  speaking: { type: Boolean, default: false },
  muted: { type: Boolean, default: false },
  variant: { type: String, default: "dock" },
});

const emit = defineEmits(["ended", "error"]);

const videoEl = ref(null);
const canvasEl = ref(null);
const failed = ref(false);
const finished = ref(false);
const idleReady = ref(false);
let playToken = 0;

const hasSrc = computed(() => Boolean(props.src) && !failed.value);
/** 正在播短片（含原位暂停）才走 video */
const showLiveVideo = computed(() => hasSrc.value && props.playing);
/** 讲话但不是短片：读书图 */
const showReading = computed(() => !showLiveVideo.value && props.speaking);
/** 不说话：眨眼待命 */
const showIdleBlink = computed(() => !showLiveVideo.value && !props.speaking);

const wantLayer = computed(() => {
  if (showLiveVideo.value) return "video";
  if (showReading.value) return "reading";
  return "idle";
});
/** 实际画在窗里的层：遮挡滑完才换，避免说话脸直接跳成捧书 */
const viewLayer = ref("idle");
const wipe = ref("");
const shownVideo = computed(() => viewLayer.value === "video");
const shownReading = computed(() => viewLayer.value === "reading");
const shownIdle = computed(() => viewLayer.value === "idle");

const WIPE_IN_MS = 360;
const WIPE_OUT_MS = 320;
let wipeTimer = 0;
let wipeToken = 0;

function clearWipeTimer() {
  if (wipeTimer) {
    window.clearTimeout(wipeTimer);
    wipeTimer = 0;
  }
}

function prefersReducedMotion() {
  return Boolean(window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches);
}

function finishWipe(my) {
  if (my !== wipeToken) return;
  wipe.value = "reset";
  requestAnimationFrame(() => {
    if (my !== wipeToken) return;
    wipe.value = "";
    if (viewLayer.value !== wantLayer.value) startWipe();
  });
}

function onWipeCovered(my) {
  if (my !== wipeToken) return;
  viewLayer.value = wantLayer.value;
  wipe.value = "out";
  clearWipeTimer();
  wipeTimer = window.setTimeout(() => finishWipe(my), WIPE_OUT_MS + 40);
}

function startWipe() {
  if (viewLayer.value === wantLayer.value) return;
  if (prefersReducedMotion()) {
    viewLayer.value = wantLayer.value;
    wipe.value = "";
    return;
  }
  wipeToken += 1;
  const my = wipeToken;
  clearWipeTimer();
  wipe.value = "reset";
  requestAnimationFrame(() => {
    requestAnimationFrame(() => {
      if (my !== wipeToken) return;
      wipe.value = "in";
      wipeTimer = window.setTimeout(() => onWipeCovered(my), WIPE_IN_MS + 40);
    });
  });
}

watch(
  wantLayer,
  (next, prev) => {
    if (prev === undefined) {
      viewLayer.value = next;
      return;
    }
    if (next === viewLayer.value) return;
    if (wipe.value) return;
    startWipe();
  },
  { immediate: true }
);

function emitEnded(extra = {}) {
  emit("ended", extra);
}

function freezeLastFrame() {
  const v = videoEl.value;
  if (!v) {
    emitEnded({ blocked: false });
    return;
  }
  finished.value = true;
  try {
    const t = Math.max(0, (v.duration || 0) - 0.05);
    if (Number.isFinite(t)) v.currentTime = t;
  } catch {
    /* seek race */
  }
  v.pause();
  emitEnded({ blocked: false });
}

function waitLoadedData(v, my) {
  if (v.readyState >= 2) return Promise.resolve();
  return new Promise((resolve, reject) => {
    const onReady = () => {
      cleanup();
      resolve();
    };
    const onErr = () => {
      cleanup();
      reject(new Error("media-error"));
    };
    const cleanup = () => {
      v.removeEventListener("loadeddata", onReady);
      v.removeEventListener("error", onErr);
    };
    v.addEventListener("loadeddata", onReady, { once: true });
    v.addEventListener("error", onErr, { once: true });
    if (v.networkState === HTMLMediaElement.NETWORK_EMPTY) v.load();
    window.setTimeout(() => {
      if (my !== playToken) {
        cleanup();
        reject(new Error("stale"));
        return;
      }
      if (v.readyState >= 2) {
        cleanup();
        resolve();
      }
    }, 2500);
  });
}

async function playClip(opts = {}) {
  const force = opts?.force === true;
  const my = ++playToken;
  const v = videoEl.value;
  if (!v || !props.src) {
    emitEnded({ blocked: true });
    return;
  }
  failed.value = false;
  finished.value = false;
  try {
    v.muted = props.muted;
    await waitLoadedData(v, my);
    if (my !== playToken || (!force && !props.playing)) return;
    try {
      v.currentTime = 0;
    } catch {
      /* ignore seek before metadata */
    }
    await v.play();
  } catch {
    if (my !== playToken) return;
    emitEnded({ blocked: true });
  }
}

function pauseClip() {
  playToken += 1;
  videoEl.value?.pause?.();
}

/** 原位暂停：停在当前帧；playing 仍为 true，继续显示 video */
function pauseInPlace() {
  const v = videoEl.value;
  if (v) {
    try {
      v.pause();
    } catch {
      /* ignore */
    }
  }
  finished.value = true;
}

/** 从暂停帧继续播，不归零 */
async function resumeInPlace() {
  const v = videoEl.value;
  if (!v || !props.src) return;
  finished.value = false;
  failed.value = false;
  try {
    v.muted = props.muted;
    await v.play();
  } catch {
    emitEnded({ blocked: true });
  }
}

function getRemainingMs() {
  const v = videoEl.value;
  if (!v) return 0;
  const d = v.duration;
  const t = v.currentTime;
  if (!Number.isFinite(d) || !Number.isFinite(t) || d <= 0) return 0;
  return Math.max(0, (d - t) * 1000);
}

watch(
  () => [props.playing, props.src],
  ([play, src]) => {
    if (play && src) playClip();
    else if (!play) {
      pauseInPlace();
    }
  },
  { flush: "post", immediate: true }
);

watch(
  () => props.muted,
  (m) => {
    if (videoEl.value) videoEl.value.muted = m;
  }
);

function loadImg(src) {
  return new Promise((resolve, reject) => {
    const im = new Image();
    im.onload = () => resolve(im);
    im.onerror = () => reject(new Error(src));
    im.src = src;
  });
}

function drawCover(ctx, img) {
  const cw = ctx.canvas.width;
  const ch = ctx.canvas.height;
  if (!cw || !ch || !img) return;
  const ir = img.width / img.height;
  let dw;
  let dh;
  let dx;
  let dy;
  if (ir > cw / ch) {
    dh = ch;
    dw = ch * ir;
    dx = (cw - dw) / 2;
    dy = 0;
  } else {
    dw = cw;
    dh = cw / ir;
    dx = 0;
    dy = 0;
  }
  ctx.drawImage(img, dx, dy, dw, dh);
}

const idleImages = { open: null, mid: null, shut: null };
let idleScript = [];
let idleStep = 0;
let idleRaf = 0;
let idleLastT = 0;
let idleAcc = 0;
let idleRunning = false;
let idleResize = null;

function paintIdle() {
  const c = canvasEl.value;
  const img = idleScript[idleStep];
  if (!c || !img) return;
  drawCover(c.getContext("2d"), img);
}

function sizeIdleCanvas() {
  const c = canvasEl.value;
  if (!c) return;
  const dpr = Math.min(2, window.devicePixelRatio || 1);
  const w = Math.max(1, Math.round((c.clientWidth || 1) * dpr));
  const h = Math.max(1, Math.round((c.clientHeight || 1) * dpr));
  if (c.width !== w || c.height !== h) {
    c.width = w;
    c.height = h;
  }
  paintIdle();
}

function tickIdle(t) {
  idleRaf = requestAnimationFrame(tickIdle);
  if (!idleRunning || !idleScript.length) return;
  if (!idleLastT) idleLastT = t;
  idleAcc += t - idleLastT;
  idleLastT = t;
  const frameMs = 1000 / IDLE_FPS;
  while (idleAcc >= frameMs) {
    idleAcc -= frameMs;
    idleStep = (idleStep + 1) % idleScript.length;
    paintIdle();
  }
}

function startIdle() {
  if (!idleReady.value) return;
  idleStep = 0;
  idleLastT = 0;
  idleAcc = 0;
  sizeIdleCanvas();
  paintIdle();
  if (idleRunning) return;
  idleRunning = true;
  if (!idleRaf) idleRaf = requestAnimationFrame(tickIdle);
}

function stopIdle() {
  idleRunning = false;
  idleLastT = 0;
  idleAcc = 0;
  if (idleRaf) {
    cancelAnimationFrame(idleRaf);
    idleRaf = 0;
  }
}

watch(
  () => viewLayer.value === "idle" || wantLayer.value === "idle",
  (need) => {
    if (need) startIdle();
    else stopIdle();
  }
);

onMounted(async () => {
  try {
    const [open, mid, shut] = await Promise.all([
      loadImg(IDLE_OPEN),
      loadImg(IDLE_MID),
      loadImg(IDLE_SHUT),
    ]);
    idleImages.open = open;
    idleImages.mid = mid;
    idleImages.shut = shut;
    idleScript = [];
    for (let i = 0; i < IDLE_HOLD; i += 1) idleScript.push(open);
    idleScript.push(mid, shut, shut, mid);
    idleReady.value = true;
    sizeIdleCanvas();
    if (showIdleBlink.value) startIdle();
    idleResize = new ResizeObserver(sizeIdleCanvas);
    if (canvasEl.value) idleResize.observe(canvasEl.value);
  } catch {
    idleReady.value = false;
  }
});

onUnmounted(() => {
  wipeToken += 1;
  clearWipeTimer();
  pauseClip();
  stopIdle();
  idleResize?.disconnect();
});

defineExpose({
  playClip: () => playClip({ force: true }),
  pauseClip,
  pauseInPlace,
  resumeInPlace,
  getRemainingMs,
  freezeLastFrame,
});
</script>

<template>
  <div
    class="spirit-clip"
    :class="[
      `is-${variant}`,
      {
        playing: playing && hasSrc,
        speaking: speaking && !playing,
        live: shownVideo,
        reading: shownReading,
        idle: shownIdle,
        wiping: Boolean(wipe),
        done: finished,
      },
    ]"
  >
    <div class="spirit-clip-zoom">
      <img
        class="spirit-clip-media idle-rest"
        :class="{ hidden: !shownIdle }"
        :src="IDLE_OPEN"
        alt=""
        draggable="false"
      />
      <canvas
        ref="canvasEl"
        class="spirit-clip-media idle-canvas"
        :class="{ hidden: !shownIdle || !idleReady }"
      />
      <img
        class="spirit-clip-media reading-still"
        :class="{ hidden: !shownReading }"
        :src="poster"
        alt=""
        draggable="false"
      />
      <video
        v-if="hasSrc"
        :key="src"
        ref="videoEl"
        class="spirit-clip-media"
        :class="{ hidden: !shownVideo }"
        :src="src"
        playsinline
        preload="auto"
        :muted="muted"
        @ended="freezeLastFrame"
        @error="failed = true; emit('error'); emitEnded({ blocked: true })"
      />
    </div>
    <div class="spirit-wipe" :class="wipe ? `is-${wipe}` : ''" aria-hidden="true">
      <div class="spirit-wipe-sheet" />
    </div>
  </div>
</template>

<style scoped>
.spirit-clip {
  position: relative;
  width: 100%;
  height: 100%;
  aspect-ratio: 9 / 16;
  border-radius: inherit;
  overflow: hidden;
  background: linear-gradient(180deg, #e8d7f4 0%, #d9c4ec 100%);
}
.is-panel.spirit-clip {
  aspect-ratio: auto;
}
.spirit-clip-zoom {
  position: absolute;
  inset: 0;
  transform: scale(1.22);
  transform-origin: center top;
}
.is-dock .spirit-clip-zoom {
  transform: scale(1.2);
}
.spirit-clip-media {
  position: absolute;
  inset: 0;
  display: block;
  width: 100%;
  height: 100%;
  object-fit: cover;
  object-position: center top;
  pointer-events: none;
  user-select: none;
  background: transparent;
}
.idle-canvas {
  z-index: 1;
}
.reading-still {
  z-index: 2;
}
.spirit-clip-media.hidden {
  opacity: 0;
  visibility: hidden;
}
.spirit-wipe {
  position: absolute;
  inset: 0;
  z-index: 6;
  overflow: hidden;
  pointer-events: none;
  border-radius: inherit;
}
.spirit-wipe-sheet {
  position: absolute;
  inset: -2px;
  transform: translateX(104%);
  background:
    linear-gradient(165deg, #f6eefc 0%, #e7d6f5 46%, #d5c0ea 100%);
  box-shadow: -14px 0 28px rgba(72, 48, 120, 0.2);
  transition: transform 0.36s cubic-bezier(0.4, 0.05, 0.2, 1);
}
.spirit-wipe-sheet::before {
  content: "";
  position: absolute;
  left: 0;
  top: 0;
  bottom: 0;
  width: 14px;
  background: linear-gradient(90deg, rgba(255, 255, 255, 0.72), transparent);
}
.spirit-wipe-sheet::after {
  content: "";
  position: absolute;
  left: 0;
  top: 10%;
  bottom: 10%;
  width: 2px;
  border-radius: 2px;
  background: rgba(155, 122, 216, 0.42);
}
.spirit-wipe.is-in .spirit-wipe-sheet {
  transform: translateX(0);
}
.spirit-wipe.is-out .spirit-wipe-sheet {
  transform: translateX(-104%);
  transition-duration: 0.32s;
}
.spirit-wipe.is-reset .spirit-wipe-sheet {
  transition: none;
  transform: translateX(104%);
}
@media (prefers-reduced-motion: reduce) {
  .spirit-wipe-sheet {
    transition: none;
  }
}
</style>
