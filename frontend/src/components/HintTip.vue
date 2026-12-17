<script setup>
defineProps({
  text: { type: String, default: "" },
});
</script>

<template>
  <span v-if="text" class="hint-tip" tabindex="0" :aria-label="text">
    <span class="hint-tip-mark" aria-hidden="true">?</span>
    <span class="hint-tip-pop" role="tooltip">{{ text }}</span>
  </span>
</template>

<style scoped>
.hint-tip {
  font-family: var(--sans);
  display: inline-grid;
  width: var(--tool);
  height: var(--tool);
  flex: none;
  align-items: center;
  justify-items: center;
  vertical-align: middle;
  border-radius: var(--radius);
  cursor: help;
}
.hint-tip-mark {
  width: 22px;
  height: 22px;
  border-radius: 50%;
  border: 1px solid var(--control-line);
  color: var(--muted);
  font-size: .875rem;
  font-weight: 650;
  line-height: 20px;
  text-align: center;
  background: var(--surface);
}
/* 标题为定位边界；即使图标在行尾，也不会把提示挤到页面外面。 */
.hint-tip-pop {
  display: none;
  position: absolute;
  inset: 100% auto auto 0;
  z-index: 8;
  width: min(100%, 320px);
  max-height: 40dvh;
  overflow-y: auto;
  padding: 12px 16px;
  border-radius: var(--radius);
  background: var(--rail);
  color: #fff;
  font-size: .875rem;
  font-weight: 500;
  line-height: 1.65;
  letter-spacing: normal;
  white-space: pre-line;
  overflow-wrap: anywhere;
  box-shadow: var(--shadow-float);
}
.hint-tip:focus-within .hint-tip-pop { display: block; }
.hint-tip:focus-within .hint-tip-mark { color: white; background: var(--primary); border-color: var(--primary); }
@media (hover: hover) and (pointer: fine) {
  .hint-tip:hover .hint-tip-mark { color: white; background: var(--primary); border-color: var(--primary); }
  .hint-tip:hover .hint-tip-pop { display: block; }
}
</style>
