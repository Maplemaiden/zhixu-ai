<script setup>
/**
 * 首页 Q 版知知短片（G01a/b）：播完停在最后一帧。
 */
import { computed, onMounted, onUnmounted, ref } from "vue";
import { getClip, greetingClipId } from "../data/avatarClips";

defineProps({
  variant: { type: String, default: "home" },
  showCaption: { type: Boolean, default: false },
});

const clipId = greetingClipId();
const clip = getClip(clipId);
const videoSrc = computed(() => clip?.video || `/avatar/${clipId}.webm`);
const caption = computed(() => clip?.text || "");

const videoEl = ref(null);
const needsTap = ref(false);
const finished = ref(false);
let unlockHandler = null;

function freezeLastFrame() {
  const v = videoEl.value;
  if (!v) return;
  finished.value = true;
  try {
    const t = Math.max(0, (v.duration || 0) - 0.04);
    if (Number.isFinite(t)) v.currentTime = t;
  } catch {
    /* ignore */
  }
  v.pause();
}

async function tryPlay() {
  const v = videoEl.value;
  if (!v) return;
  finished.value = false;
  needsTap.value = false;
  try {
    v.currentTime = 0;
    v.muted = false;
    await v.play();
  } catch {
    needsTap.value = true;
    unlockHandler = () => {
      document.removeEventListener("pointerdown", unlockHandler);
      unlockHandler = null;
      playFromTap();
    };
    document.addEventListener("pointerdown", unlockHandler, { once: true });
  }
}

async function playFromTap() {
  const v = videoEl.value;
  if (!v) return;
  needsTap.value = false;
  finished.value = false;
  try {
    v.currentTime = 0;
    v.muted = false;
    await v.play();
  } catch {
    needsTap.value = true;
  }
}

function stopClip() {
  if (unlockHandler) {
    document.removeEventListener("pointerdown", unlockHandler);
    unlockHandler = null;
  }
  needsTap.value = false;
  const v = videoEl.value;
  if (!v) return;
  try {
    v.pause();
  } catch {
    /* ignore */
  }
}

onMounted(() => {
  tryPlay();
});

onUnmounted(() => {
  stopClip();
});

defineExpose({ stopClip, replay: tryPlay });
</script>

<template>
  <div class="zhizhi-promo" :class="[`is-${variant}`, { done: finished, 'needs-tap': needsTap }]">
    <video
      ref="videoEl"
      class="zhizhi-video"
      :src="videoSrc"
      poster="/avatar/zhizhi-q-g01a-poster.png"
      playsinline
      preload="auto"
      @ended="freezeLastFrame"
    />
    <button
      v-if="needsTap"
      class="zhizhi-tap"
      type="button"
      aria-label="播放知知问候"
      @click.stop="playFromTap"
    >
      点我听知知打招呼
    </button>
    <p v-if="showCaption" class="zhizhi-caption">{{ caption || "知知 · 学习搭子" }}</p>
  </div>
</template>

<style scoped>
.zhizhi-promo {
  position: relative;
  display: grid;
  place-items: center;
  width: 100%;
  height: 100%;
  margin: 0;
  overflow: hidden;
  isolation: isolate;
}
.zhizhi-video {
  display: block;
  width: 100%;
  height: 100%;
  /* 半身构图：略偏上，保证脸在视窗中部偏上 */
  object-fit: cover;
  object-position: center 18%;
  background: transparent;
  filter: drop-shadow(0 10px 18px rgba(32, 36, 58, 0.12));
}
.is-home .zhizhi-video {
  /* 略上移裁顶黑边，但保留完整发顶；勿再抬到露不出头发 */
  position: absolute;
  left: 0;
  right: 0;
  top: -6%;
  width: 100%;
  height: 116%;
  object-fit: cover;
  object-position: center 12%;
  transform: none;
}
.zhizhi-caption {
  margin: 6px 0 0;
  font-size: 12px;
  font-weight: 650;
  color: #5f6781;
}
.zhizhi-tap {
  position: absolute;
  left: 50%;
  bottom: 10px;
  transform: translateX(-50%);
  z-index: 2;
  min-height: 34px;
  padding: 0 12px;
  border: 1px solid #d8d2f5;
  border-radius: 999px;
  background: #fff;
  color: #5448b8;
  font: inherit;
  font-size: 12px;
  font-weight: 680;
  cursor: pointer;
  box-shadow: 0 6px 16px rgba(32, 36, 58, 0.1);
  white-space: nowrap;
}
.zhizhi-tap:hover {
  background: #f5f3ff;
}
</style>
