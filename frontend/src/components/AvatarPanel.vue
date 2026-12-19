<script setup>
import { ref } from "vue";
import { renderRichText } from "../utils/renderRichText";
import ZhizhiPromoClip from "./ZhizhiPromoClip.vue";

defineProps({
  speaking: { type: Boolean, default: false },
  paused: { type: Boolean, default: false },
  line: { type: String, default: "" },
  supported: { type: Boolean, default: true },
  sectionLabel: { type: String, default: "" },
  /** 覆盖播放器副标题；首页用「知知问候短片」 */
  engineLabel: { type: String, default: "" },
  /** 首页等场景：压扁播放区与字幕，形象区不变 */
  compact: { type: Boolean, default: false },
});

defineEmits(["play", "pause", "resume", "stop", "prev", "next"]);

const promoRef = ref(null);

defineExpose({
  replayGreeting: () => promoRef.value?.replay?.(),
  stopGreeting: () => promoRef.value?.stopClip?.(),
});
</script>

<template>
  <aside class="avatar-panel card" :class="{ compact }">
    <div class="avatar-scene" :class="{ speaking: speaking && !paused }">
      <!-- G01 问候短片：替换原 CSS 占位形象；播完停末帧 -->
      <ZhizhiPromoClip ref="promoRef" variant="home" />
    </div>

    <div class="avatar-status">
      <div>知知 · 在线</div>
      <span class="tiny">{{ sectionLabel || (speaking ? (paused ? "已暂停" : "讲解中") : "待命") }}</span>
    </div>

    <slot name="extra" />

    <!-- 首页 compact：问候走短片按钮，不展示播放条与问候字幕卡 -->
    <div v-if="!compact" class="player">
      <div class="player-buttons">
        <button class="player-btn" type="button" title="上一段" @click="$emit('prev')">‹</button>
        <button
          v-if="!speaking || paused"
          class="player-btn main"
          type="button"
          title="播放"
          @click="paused ? $emit('resume') : $emit('play')"
        >
          ▶
        </button>
        <button v-else class="player-btn main" type="button" title="暂停" @click="$emit('pause')">❚❚</button>
        <button class="player-btn" type="button" title="下一段" @click="$emit('next')">›</button>
      </div>
      <div class="player-sub">
        <span>{{ engineLabel || (supported ? "浏览器语音播报" : "仅字幕模式") }}</span>
        <button class="link" type="button" @click="$emit('stop')">停止</button>
      </div>
    </div>

    <div
      v-if="!compact"
      class="speechbubble"
      v-html="renderRichText(line || '知知', { math: true })"
    />
  </aside>
</template>

<style scoped>
.avatar-panel {
  min-width: 0;
  display: grid;
  gap: 8px;
  grid-template-columns: minmax(0, 1fr);
  overflow-wrap: anywhere;
}
.avatar-scene { min-width: 0; --portrait-h: 460px; --poster-h: 348px; }
.avatar-status, .player, .player-buttons, .player-sub { display: flex; align-items: center; gap: 6px; }
.avatar-status { order: -1; justify-content: space-between; flex-wrap: wrap; color: var(--ink); font-size: 1.125rem; line-height: 1.45; font-weight: 650; }
.tiny, .player-sub { font-size: .8125rem; color: var(--muted); font-weight: 500; }
.player { flex-wrap: wrap; gap: 4px 8px; padding-top: 4px; justify-content: center; }
.player-btn, .link { min-height: var(--hit); min-width: var(--hit); border: 0; background: var(--surface); border-radius: var(--radius); color: var(--primary); }
.player-sub { width: 100%; justify-content: space-between; flex-wrap: wrap; }
.player-buttons { min-width: 0; flex-wrap: wrap; justify-content: center; }
.player-btn { font-size: 1.375rem; line-height: 1; padding-inline: 2px; }
.player-btn.main { color: var(--primary); border: 1px solid var(--control-line); font-size: .9375rem; }
.link { background: transparent; font-size: .875rem; }
.speechbubble { min-width: 0; color: var(--text); font-size: .9375rem; line-height: 1.6; text-wrap: pretty; }
.speechbubble :deep(.md-p) { margin: 0; }
@media (hover: hover) and (pointer: fine) {
  .player-btn:hover, .link:hover { background: var(--primary-hover); color: #fff; }
}
@media (min-width: 1320px) and (min-height: 800px) and (pointer: fine) {
  @container page (min-width: 1000px) {
    .avatar-panel { justify-items: center; }
    .avatar-scene { inline-size: 100%; }
    .avatar-status { order: 0; justify-content: center; column-gap: 12px; }
    .player { inline-size: 100%; }
    .player-sub { justify-content: center; column-gap: 12px; }
    .speechbubble { inline-size: 100%; }
    .avatar-scene {
      --portrait-h: calc(460px + 4.6 * var(--home-rise));
      --poster-h: calc(348px + 3.6 * var(--home-rise));
    }
    .speechbubble {
      border-top: 1px solid var(--border);
      padding-top: calc(.45 * var(--home-rise));
      font-size: 1rem;
    }
    .speechbubble :deep(.md-p) {
      max-inline-size: 16.5em;
      margin-inline: auto;
      text-align: center;
    }
  }
}
@container page (width < 940px) {
  .avatar-scene { --portrait-h: 370px; --poster-h: 310px; }
}
@container page (width < 748px) {
  .avatar-panel {
    grid-template-columns: minmax(0, min(46%, 212px)) minmax(0, 1fr);
    grid-template-rows: repeat(3, auto);
    gap: 8px 12px;
  }
  .avatar-scene {
    grid-area: 1 / 1 / 4;
    align-self: center;
    --portrait-h: clamp(208px, 69cqi, 302px);
    --poster-h: min(48cqi, 216px);
  }
  .avatar-status, .player, .speechbubble { grid-column: 2; }
  .avatar-status { align-self: end; }
  .player { align-self: center; gap: 2px; padding: 0; }
  .player-sub { gap: 4px; }
  .player-buttons { gap: 4px; }
  .speechbubble { font-size: .875rem; }
}
@media (max-width: 720px) and (max-height: 500px), (orientation: landscape) and (max-height: 500px) and (max-width: 1000px) and (pointer: coarse) {
  .avatar-scene { --portrait-h: 208px; --poster-h: 156px; --short-clip: 178px; }
}

/* 首页宽舞台：在右列内同轴居中，控件接在画面下方。 */
@media (min-width: 1441px) and (min-height: 800px) and (pointer: fine) {
  @container page (min-width: 1360px) {
    .avatar-panel { inline-size: min(78%, 660px); margin-inline: auto; }
    .avatar-scene {
      inline-size: min(100%, 580px);
      --poster-h: clamp(372px, min(52dvh, 100dvh - 430px), 525px);
      --portrait-h: calc(var(--poster-h) + 132px);
    }
    .speechbubble { inline-size: min(100%, 440px); text-align: center; }
    .speechbubble :deep(.md-p) { max-inline-size: none; }
  }
}
</style>
