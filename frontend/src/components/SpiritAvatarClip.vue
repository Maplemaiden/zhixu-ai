<script setup>
/**
 * 浮层知知 · Q 版竖版短片槽位。
 * 待命用 <img> 海报，播放用 <video>，共用同一缩放层，避免海报/成片裁切跳动。
 */
import { computed, onUnmounted, ref, watch } from "vue";

const props = defineProps({
  src: { type: String, default: "" },
  poster: { type: String, default: "/avatar/zhizhi-q-g01a-poster.png" },
  playing: { type: Boolean, default: false },
  speaking: { type: Boolean, default: false },
  muted: { type: Boolean, default: false },
  variant: { type: String, default: "dock" },
});

const emit = defineEmits(["ended", "error"]);

const videoEl = ref(null);
const failed = ref(false);
const finished = ref(false);
let playToken = 0;

const hasSrc = computed(() => Boolean(props.src) && !failed.value);
/** 播放中或播完末帧：走 video；否则用海报 img，避免 video[poster] 与成片裁切不一致 */
const showLiveVideo = computed(() => hasSrc.value && (props.playing || finished.value));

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
    // 仅在尚未拉流时 load；已有 src 的新节点会自动缓冲，重复 load 易打断 play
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
    // 手动「播短片」可 force；自动播放仍要求 playing，避免停止后幽灵续播
    if (my !== playToken || (!force && !props.playing)) return;
    try {
      v.currentTime = 0;
    } catch {
      /* ignore seek before metadata */
    }
    await v.play();
  } catch {
    if (my !== playToken) return;
    /* 自动播放被拦 / 媒体失败：立刻结束短片阶段，让上层接 TTS */
    emitEnded({ blocked: true });
  }
}

function pauseClip() {
  playToken += 1;
  videoEl.value?.pause?.();
}

/** 原位暂停：停在当前帧，不切回海报；可从同一 currentTime 续播 */
function pauseInPlace() {
  const v = videoEl.value;
  if (v) {
    try {
      v.pause();
    } catch {
      /* ignore */
    }
  }
  // playing 仍可能为 true（外层 clipPaused）；用 finished 保住 live 画面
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
      // 外层真正结束短片阶段：原位停帧，不切海报
      pauseInPlace();
      finished.value = true;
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

onUnmounted(() => {
  pauseClip();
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
        live: showLiveVideo,
        done: finished,
      },
    ]"
  >
    <!-- 共用缩放层：img / video 同一套几何，播短片不再忽大忽小 -->
    <div class="spirit-clip-zoom">
      <img
        class="spirit-clip-media"
        :class="{ hidden: showLiveVideo }"
        :src="poster"
        alt=""
        draggable="false"
      />
      <video
        v-if="hasSrc"
        :key="src"
        ref="videoEl"
        class="spirit-clip-media"
        :class="{ hidden: !showLiveVideo }"
        :src="src"
        playsinline
        preload="auto"
        :muted="muted"
        @ended="freezeLastFrame"
        @error="failed = true; emit('error'); emitEnded({ blocked: true })"
      />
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
  /* 展开态由外层固定宽高，取消 aspect-ratio 避免把面板撑高 */
  aspect-ratio: auto;
}
.spirit-clip-zoom {
  position: absolute;
  inset: 0;
  /* 半身：贴顶微放大裁下沿；缩放加在容器上，海报/视频一致 */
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
.spirit-clip-media.hidden {
  opacity: 0;
  visibility: hidden;
}
</style>
