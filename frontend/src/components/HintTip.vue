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
  position: relative;
  display: inline-flex;
  align-items: center;
  margin-left: 4px;
  vertical-align: middle;
  cursor: help;
}
.hint-tip-mark {
  width: 15px;
  height: 15px;
  border-radius: 50%;
  border: 1px solid #c9cde0;
  color: #7a8299;
  font-size: 11px;
  font-weight: 700;
  line-height: 13px;
  text-align: center;
  background: #fff;
}
.hint-tip:hover .hint-tip-mark,
.hint-tip:focus-within .hint-tip-mark {
  border-color: #8b7de8;
  color: #4f42c2;
}
.hint-tip-pop {
  display: none;
  position: absolute;
  left: 0;
  top: calc(100% + 8px);
  z-index: 80;
  width: max-content;
  max-width: 260px;
  padding: 8px 10px;
  border-radius: 10px;
  background: #2b3148;
  color: #fff;
  font-size: 12px;
  font-weight: 500;
  line-height: 1.55;
  white-space: pre-line;
  box-shadow: 0 8px 24px rgba(30, 34, 60, 0.18);
}
.hint-tip:hover .hint-tip-pop,
.hint-tip:focus-within .hint-tip-pop {
  display: block;
}
</style>
