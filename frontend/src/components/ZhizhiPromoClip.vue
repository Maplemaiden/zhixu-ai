<script setup>
/**
 * 首页 Q 版知知短片（G01a/b）：
 * 首屏直接停在成片第 1 帧（不用另做海报，避免漂白/跳构图），点播从该帧起播。
 */
import { computed, nextTick, onMounted, onUnmounted, ref } from "vue";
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
const frameReady = ref(false);
let unlockHandler = null;

function clearUnlock() {
  if (!unlockHandler) return;
  document.removeEventListener("pointerdown", unlockHandler);
  unlockHandler = null;
}

/** 停在成片开头，当作静态首屏 */
async function holdFirstFrame() {
  const v = videoEl.value;
  if (!v) return;
  try {
    v.pause();
    if (v.readyState >= 1) {
      v.currentTime = 0.04;
    }
  } catch {
    /* ignore */
  }
  frameReady.value = true;
}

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
  clearUnlock();
  try {
    if (v.readyState < 2) {
      await new Promise((resolve) => {
        const done = () => {
          v.removeEventListener("loadeddata", done);
          resolve();
        };
        v.addEventListener("loadeddata", done, { once: true });
      });
    }
    v.currentTime = 0.04;
    v.muted = false;
    await v.play();
  } catch {
    needsTap.value = true;
    await holdFirstFrame();
    unlockHandler = () => {
      clearUnlock();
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
  clearUnlock();
  try {
    v.currentTime = 0.04;
    v.muted = false;
    await v.play();
  } catch {
    needsTap.value = true;
    await holdFirstFrame();
  }
}

function stopClip() {
  clearUnlock();
  needsTap.value = false;
  const v = videoEl.value;
  if (!v) return;
  try {
    v.pause();
  } catch {
    /* ignore */
  }
}

onMounted(async () => {
  await nextTick();
  const v = videoEl.value;
  if (!v) return;

  const boot = async () => {
    await holdFirstFrame();
    await tryPlay();
  };

  if (v.readyState >= 2) {
    await boot();
    return;
  }
  v.addEventListener(
    "loadeddata",
    () => {
      void boot();
    },
    { once: true }
  );
});

onUnmounted(() => {
  stopClip();
});

defineExpose({ stopClip, replay: tryPlay });
</script>

<template>
  <div
    class="zhizhi-promo"
    :class="[`is-${variant}`, { done: finished, 'needs-tap': needsTap, ready: frameReady }]"
  >
    <div class="zhizhi-frame">
      <!-- 不用 poster：首屏就是成片第 1 帧，点播无跳变 -->
      <video
        ref="videoEl"
        class="zhizhi-video"
        :src="videoSrc"
        playsinline
        preload="auto"
        @ended="freezeLastFrame"
      />
    </div>
    <button
      v-if="variant === 'home'"
      class="zhizhi-tap"
      type="button"
      aria-label="播放知知问候"
      @click.stop="playFromTap"
    >
      {{ needsTap ? "点我听知知打招呼" : "再听知知打招呼" }}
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
  object-position: center 12%;
  background: transparent;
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
.zhizhi-promo.is-home {
  /* 框比 2:3 略高一点够露鞋；真正裁白边/水印靠下面视频放大，不能靠拉高画框 */
  --frame-height: var(--short-clip, var(--portrait-h));
  --frame-w: min(100%, calc(var(--frame-height) * 2 / 3));
  height: auto;
  min-height: calc(var(--frame-w) * 3.48 / 2);
  grid-template-columns: minmax(0, 1fr);
  align-content: start;
  justify-items: center;
  row-gap: 10px;
}
.is-home .zhizhi-frame {
  width: var(--frame-w);
  aspect-ratio: 2 / 3.48;
  overflow: hidden;
  background: #ebe6f8;
}
/* 再放底：鞋尽量露全；上下仍靠放大裁白边，底边留一点余量挡水印 */
.is-home .zhizhi-video {
  left: 0;
  right: 0;
  top: -8%;
  width: 100%;
  height: 120%;
  object-fit: cover;
  object-position: center 30%;
  transform: none;
}
.is-home .zhizhi-tap {
  position: static;
  transform: none;
  white-space: normal;
  overflow-wrap: anywhere;
  width: var(--frame-w);
  margin-top: 2px;
}
@media (hover: hover) and (pointer: fine) {
  .zhizhi-tap:hover { background: var(--primary-soft); }
}
</style>
