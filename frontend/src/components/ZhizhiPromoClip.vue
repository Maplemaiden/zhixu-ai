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
    <div class="zhizhi-frame">
      <video
        ref="videoEl"
        class="zhizhi-video"
        :src="videoSrc"
        poster="/avatar/idle/gen-open.webp"
        playsinline
        preload="auto"
        @ended="freezeLastFrame"
      />
    </div>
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
.zhizhi-promo { position: relative; display: grid; place-items: center; width: 100%; height: 100%; }
.zhizhi-frame { position: relative; overflow: hidden; border-radius: 12px; }
.zhizhi-video {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  object-fit: cover;
  object-position: center;
  /* 消除圆整到设备像素后可能露出的透明细线。 */
  transform: scale(1.006);
}
.zhizhi-caption { margin: 8px 0 0; font-size: .875rem; color: var(--muted); }
.zhizhi-tap {
  position: absolute;
  left: 50%;
  bottom: 0;
  transform: translateX(-50%);
  min-height: 44px;
  padding-inline: 6px;
  border: 1px solid var(--control-line);
  border-radius: var(--radius);
  background: var(--surface);
  color: var(--primary);
  font-size: .875rem;
  font-weight: 650;
  max-width: 100%;
  white-space: nowrap;
}
/* G01 有效画面为 1080 × 1620，2:3 居中取景正好避开上下各 72px 的透明带。 */
.zhizhi-promo.is-home {
  --frame-height: var(--short-clip, var(--portrait-h));
  height: auto;
  min-height: var(--portrait-h);
  grid-template-columns: minmax(0, 1fr);
  align-content: center;
  row-gap: 8px;
}
.is-home .zhizhi-frame {
  width: min(100%, calc(var(--frame-height) * 2 / 3));
  aspect-ratio: 2 / 3;
}
.is-home.needs-tap .zhizhi-frame {
  width: min(100%, calc(var(--poster-h) * 9 / 16));
  aspect-ratio: 9 / 16;
}
.is-home .zhizhi-tap { position: static; transform: none; white-space: normal; overflow-wrap: anywhere; }
@media (hover: hover) and (pointer: fine) {
  .zhizhi-tap:hover { background: var(--primary-soft); }
}
</style>
