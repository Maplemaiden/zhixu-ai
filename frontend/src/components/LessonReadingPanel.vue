<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { renderLessonMarkdown } from "../utils/renderRichText";
import { applyHighlights, extractText } from "../utils/applyHighlights";

const props = defineProps({
  sections: { type: Array, default: () => [] },
  notes: { type: Array, default: () => [] },
  source: { type: String, default: "" },
  emptyHint: { type: String, default: "" },
  createNote: { type: Function, required: true },
  updateNote: { type: Function, default: null },
  deleteNote: { type: Function, default: null },
});

const emit = defineEmits(["reload"]);

const COLORS = [
  { id: "amber", label: "琥珀" },
  { id: "mint", label: "薄荷" },
  { id: "rose", label: "玫红" },
  { id: "sky", label: "天蓝" },
];
const TAGS = ["重点", "公式", "易错", "案例", "待复习"];

const rootRef = ref(null);
const toolbar = ref({
  show: false,
  x: 0,
  y: 0,
  flip: false,
  quote: "",
  sectionIndex: 0,
  editingId: "",
});
const color = ref("amber");
const tag = ref("重点");
const remark = ref("");
const saving = ref(false);
const saveError = ref("");
let touchTimer = null;

const notesBySection = computed(() => {
  const map = {};
  for (const n of props.notes || []) {
    if (n.source === "ppt") continue;
    const i = n.section_index ?? 0;
    if (!map[i]) map[i] = [];
    map[i].push(n);
  }
  return map;
});

function paint() {
  nextTick(() => {
    if (!rootRef.value) return;
    rootRef.value.querySelectorAll("[data-section-index]").forEach((el) => {
      const idx = Number(el.getAttribute("data-section-index") || 0);
      applyHighlights(el.querySelector(".lesson-md"), notesBySection.value[idx] || []);
    });
  });
}

function hideToolbar() {
  toolbar.value.show = false;
  toolbar.value.editingId = "";
  saveError.value = "";
}

function computeToolbarCoords(anchorRect) {
  const host = rootRef.value.getBoundingClientRect();
  const viewportH = window.innerHeight || document.documentElement.clientHeight;
  const TOOLBAR_W = Math.min(320, (window.innerWidth || 800) * 0.9);
  const halfW = Math.min(TOOLBAR_W / 2 + 8, Math.max(80, host.width / 2 - 8));
  const TOOLBAR_H = 216;
  const GAP = 12;
  const SAFE = 8;
  const spaceAbove = anchorRect.top - GAP;
  const spaceBelow = viewportH - anchorRect.bottom - GAP;
  const putBelow = spaceBelow >= TOOLBAR_H + SAFE || spaceAbove < TOOLBAR_H + SAFE;

  let yViewportTop = putBelow ? anchorRect.bottom + GAP : anchorRect.top - GAP - TOOLBAR_H;
  const maxTop = Math.max(SAFE, viewportH - TOOLBAR_H - SAFE);
  yViewportTop = Math.min(Math.max(yViewportTop, SAFE), maxTop);

  let x = Math.min(
    Math.max(anchorRect.left - host.left + anchorRect.width / 2, halfW),
    Math.max(halfW, host.width - halfW)
  );

  // 若右下角浮层知知与当前浮层重叠，向左避让
  const spirit = document.querySelector(".spirit-float");
  if (spirit && spirit.offsetWidth > 0) {
    const sr = spirit.getBoundingClientRect();
    const leftVp = host.left + x - TOOLBAR_W / 2;
    const rightVp = leftVp + TOOLBAR_W;
    const overlapX = rightVp > sr.left - 8 && leftVp < sr.right + 8;
    const overlapY = yViewportTop + TOOLBAR_H > sr.top - 8 && yViewportTop < sr.bottom + 8;
    if (overlapX && overlapY) {
      const shiftedCenter = sr.left - 12 - TOOLBAR_W / 2 - host.left;
      x = Math.max(halfW, Math.min(x, shiftedCenter));
    }
  }

  return {
    x,
    y: putBelow ? yViewportTop - host.top : yViewportTop + TOOLBAR_H - host.top,
    flip: putBelow,
  };
}

function onMarkClick(e) {
  const markEl = e.target?.closest?.("mark.zhixu-hl");
  if (!markEl || !rootRef.value?.contains(markEl)) return false;
  const sel = window.getSelection();
  if (sel && !sel.isCollapsed && sel.toString().trim().length >= 2) return false;
  const noteId = markEl.dataset?.noteId;
  const existing = (props.notes || []).find((n) => n.id === noteId);
  if (!existing) return false;

  const rect = markEl.getBoundingClientRect();
  const coords = computeToolbarCoords(rect);
  color.value = existing.color || "amber";
  tag.value = existing.tag || "重点";
  remark.value = existing.remark || "";
  saveError.value = "";
  toolbar.value = {
    show: true,
    ...coords,
    quote: existing.quote,
    sectionIndex: existing.section_index ?? 0,
    editingId: existing.id,
  };
  return true;
}

function onMouseUp(e) {
  if (e.target?.closest?.(".anno-toolbar")) return;
  const sel = window.getSelection();
  if (!sel || sel.isCollapsed || !sel.rangeCount) {
    if (onMarkClick(e)) return;
    if (!e.target?.closest?.(".anno-toolbar")) hideToolbar();
    return;
  }
  const range0 = sel.getRangeAt(0);
  const startNode = range0.startContainer;
  const startEl =
    startNode.nodeType === Node.TEXT_NODE ? startNode.parentElement : startNode;
  let article = startEl?.closest?.("[data-section-index]");
  if (!article) article = e.target?.closest?.("[data-section-index]");
  if (!article || !rootRef.value?.contains(article)) {
    hideToolbar();
    return;
  }

  let range = range0.cloneRange();
  if (!article.contains(range.endContainer)) {
    range.setEnd(article, article.childNodes.length);
  }
  if (!article.contains(range.startContainer)) {
    range.setStart(article, 0);
  }

  const frag = range.cloneContents();
  const holder = document.createElement("div");
  holder.appendChild(frag);
  const quote = extractText(holder);
  if (quote.length < 2) {
    hideToolbar();
    return;
  }

  const viewportH = window.innerHeight || document.documentElement.clientHeight;
  const allRects = Array.from(range.getClientRects()).filter((r) => r.width > 1 && r.height > 1);
  const visibleRects = allRects.filter((r) => r.bottom > 8 && r.top < viewportH - 8);
  const rect =
    (visibleRects.length ? visibleRects[visibleRects.length - 1] : null) ||
    (allRects.length ? allRects[allRects.length - 1] : range.getBoundingClientRect());

  const coords = computeToolbarCoords(rect);
  toolbar.value = {
    show: true,
    ...coords,
    quote,
    sectionIndex: Number(article.getAttribute("data-section-index") || 0),
    editingId: "",
  };
  remark.value = "";
  saveError.value = "";
}

function onTouchEnd(e) {
  if (touchTimer) clearTimeout(touchTimer);
  touchTimer = setTimeout(() => onMouseUp(e), 80);
}

async function saveNote() {
  if (!toolbar.value.quote || saving.value) return;
  saving.value = true;
  saveError.value = "";
  try {
    if (toolbar.value.editingId && props.updateNote) {
      await props.updateNote(toolbar.value.editingId, {
        color: color.value,
        tag: tag.value,
        remark: remark.value.trim(),
      });
    } else {
      await props.createNote({
        quote: toolbar.value.quote,
        section_index: toolbar.value.sectionIndex,
        color: color.value,
        tag: tag.value,
        remark: remark.value.trim(),
      });
    }
    hideToolbar();
    window.getSelection()?.removeAllRanges();
  } catch (err) {
    saveError.value = err?.message || "保存失败";
  } finally {
    saving.value = false;
  }
}

async function removeEditingNote() {
  if (!toolbar.value.editingId || !props.deleteNote || saving.value) return;
  saving.value = true;
  saveError.value = "";
  try {
    await props.deleteNote(toolbar.value.editingId);
    hideToolbar();
  } catch (err) {
    saveError.value = err?.message || "删除失败";
  } finally {
    saving.value = false;
  }
}

function onDocClick(e) {
  if (!toolbar.value.show) return;
  if (e.target?.closest?.(".anno-toolbar") || e.target?.closest?.("[data-section-index]")) return;
  hideToolbar();
}

function onDocKeydown(e) {
  if (e.key === "Escape" && toolbar.value.show) hideToolbar();
}

onMounted(() => {
  paint();
  document.addEventListener("pointerdown", onDocClick);
  document.addEventListener("keydown", onDocKeydown);
});
onBeforeUnmount(() => {
  if (touchTimer) clearTimeout(touchTimer);
  document.removeEventListener("pointerdown", onDocClick);
  document.removeEventListener("keydown", onDocKeydown);
});

watch(() => [props.sections, props.notes], paint, { deep: true });
</script>

<template>
  <div ref="rootRef" class="reading-panel" @mouseup="onMouseUp" @touchend="onTouchEnd">
    <div class="anno-hint">
      在讲解正文中划选文字，可添加高亮与标签；点击已有高亮可修改或删除。
      <button v-if="!sections.length" class="linkish" type="button" @click="$emit('reload')">重新加载讲义</button>
    </div>

    <div v-if="!sections.length" class="empty">
      {{ emptyHint || "讲义正文未加载到。" }}
    </div>

    <article
      v-for="(sec, i) in sections"
      :key="'read-' + i"
      class="lesson-article"
      :data-section-index="i"
    >
      <h4>{{ sec.title }}</h4>
      <div class="lesson-md" v-html="renderLessonMarkdown(sec.text)" />
    </article>

    <div
      v-if="toolbar.show"
      class="anno-toolbar"
      :class="{ flip: toolbar.flip }"
      :style="{ left: toolbar.x + 'px', top: toolbar.y + 'px' }"
      @mousedown.stop
    >
      <div class="quote">「{{ toolbar.quote.slice(0, 48) }}{{ toolbar.quote.length > 48 ? "…" : "" }}」</div>
      <div class="row">
        <button
          v-for="c in COLORS"
          :key="c.id"
          type="button"
          class="swatch"
          :class="[c.id, { active: color === c.id }]"
          :title="c.label"
          :aria-label="c.label"
          :aria-pressed="color === c.id"
          @click="color = c.id"
        />
      </div>
      <div class="row tags">
        <button
          v-for="t in TAGS"
          :key="t"
          type="button"
          class="tag"
          :class="{ active: tag === t }"
          @click="tag = t"
        >
          {{ t }}
        </button>
      </div>
      <input v-model="remark" class="remark" aria-label="可选备注" maxlength="120" placeholder="可选备注" />
      <div class="actions">
        <button
          v-if="toolbar.editingId && deleteNote"
          type="button"
          class="danger"
          :disabled="saving"
          @click="removeEditingNote"
        >
          删除
        </button>
        <button type="button" class="ghost" @click="hideToolbar">取消</button>
        <button type="button" class="primary" :disabled="saving" @click="saveNote">
          {{ saving ? "保存中…" : toolbar.editingId ? "更新标注" : "保存标注" }}
        </button>
      </div>
      <p v-if="saveError" class="err">{{ saveError }}</p>
    </div>
  </div>
</template>

<style scoped>
.reading-panel { position: relative; min-width: 0; }
.anno-hint, .empty { color: var(--muted); line-height: 1.65; font-size: .875rem; }
.empty { padding: 16px; background: var(--bg); border-radius: var(--radius); }
.linkish { min-height: var(--tool); border: 0; background: transparent; color: var(--primary); font-weight: 600; }
.lesson-article { margin-block: 24px; }
.lesson-article + .lesson-article { border-top: 1px solid var(--border); padding-top: 20px; }
.lesson-article h4 { margin: 0 0 12px; font-size: 1.125rem; line-height: 1.6; }
.lesson-md { font-size: 1.0625rem; line-height: 1.8; color: var(--text); overflow-wrap: anywhere; }
.lesson-md :deep(.md-h) { margin: 20px 0 8px; color: var(--ink); font-size: 1.0625rem; font-weight: 650; }
.lesson-md :deep(.md-p), .lesson-md :deep(.md-ul), .lesson-md :deep(.md-ol) { max-inline-size: 42em; margin: 0 0 12px; }
.lesson-md :deep(.md-ul), .lesson-md :deep(.md-ol) { padding-left: 1.5em; }
.lesson-md :deep(.md-p:has(.katex-display)) { max-inline-size: none; }
.lesson-md :deep(.katex-display) { padding: 8px 2px; margin: 8px 0; }
.lesson-md :deep(.katex) { overflow-wrap: normal; }

/* 不在阅读区建立新的定位上下文或裁掉选区。坐标与脚本预留的 320 × 216 对齐。 */
.anno-toolbar {
  --focus: var(--mint);
  position: absolute;
  z-index: 210;
  transform: translate(-50%, -100%);
  width: min(320px, 90vw);
  max-height: min(216px, 80dvh);
  overflow-y: auto;
  overscroll-behavior: contain;
  user-select: none;
  border-radius: var(--radius);
  padding: 10px 12px;
  box-shadow: var(--shadow-float);
  background: var(--rail);
  color: #fff;
}
.anno-toolbar.flip { transform: translate(-50%, 0); }
.quote { color: var(--rail-text); font-size: .8125rem; line-height: 1.5; white-space: nowrap; text-overflow: ellipsis; overflow: hidden; margin-bottom: 4px; }
.row, .actions { display: flex; gap: 6px; align-items: center; flex-wrap: wrap; }
.row { margin-bottom: 6px; }
.anno-toolbar button { min-height: var(--tool); border: 0; background: transparent; color: inherit; padding: 4px 10px; font-size: .875rem; border-radius: var(--radius); }
.swatch { display: grid; place-items: center; width: 34px; padding: 0; }
.swatch::before { content: ""; display: block; background: var(--swatch); width: 20px; height: 20px; border-radius: 50%; }
.swatch.amber { --swatch: #f6d56a; }
.swatch.mint { --swatch: #7ddec0; }
.swatch.rose { --swatch: #f3a6b5; }
.swatch.sky { --swatch: #8ec5f5; }
.swatch.active::before { outline: 2px solid #fff; outline-offset: 2px; }
.anno-toolbar .tag { padding: 4px 7px; border: 1px solid var(--rail-text); color: var(--rail-text); }
.anno-toolbar .tag.active, .anno-toolbar .primary { background: var(--mint); color: var(--rail); border-color: transparent; font-weight: 650; }
.remark { display: block; width: 100%; border: 1px solid var(--rail-text); border-radius: var(--radius); background: var(--surface); color: var(--ink); height: 36px; padding: 4px 8px; margin-bottom: 8px; user-select: text; font-size: 1rem; }
.actions { justify-content: flex-end; }
.anno-toolbar .danger { margin-right: auto; color: var(--bad); background: var(--bad-bg); }
.anno-toolbar button:disabled { color: var(--muted); background: var(--disabled); }
.err { margin: 8px 0 0; color: #ffb4b4; font-size: .875rem; }
@media (hover: hover) and (pointer: fine) {
  .anno-toolbar button:enabled:hover:not(:focus-visible) { outline: 1px solid var(--rail-text); outline-offset: -2px; }
  .linkish:hover { text-decoration: underline; }
}
@media (max-width: 720px), (hover: none) {
  .lesson-md { font-size: 1rem; }
  .anno-toolbar, .anno-toolbar.flip {
    position: fixed;
    left: 12px !important;
    right: 12px;
    top: auto !important;
    bottom: max(12px, env(safe-area-inset-bottom));
    width: auto;
    transform: none;
    max-height: 62dvh;
    padding: 12px;
  }
  .quote { white-space: normal; overflow-wrap: anywhere; }
  .anno-toolbar button, .remark { min-height: 44px; }
  .swatch { width: 44px; }
  .anno-toolbar .tag { padding-inline: 6px; }
}
</style>

<style>
.zhixu-hl {
  cursor: pointer;
  border-radius: 0;
  padding: 0;
  -webkit-box-decoration-break: clone;
  box-decoration-break: clone;
}
.zhixu-hl .katex {
  background: inherit;
}
.zhixu-hl.hl-flash {
  outline: 3px solid var(--focus);
  outline-offset: 2px;
  transition: outline-color 0.4s ease;
}
.zhixu-hl.hl-part-only {
  border-radius: 3px;
  padding: 0 2px;
}
.zhixu-hl.hl-part-first {
  border-radius: 3px 0 0 3px;
  padding-left: 2px;
}
.zhixu-hl.hl-part-last {
  border-radius: 0 3px 3px 0;
  padding-right: 2px;
}
.zhixu-hl.hl-amber {
  background: rgba(246, 213, 106, 0.55);
}
.zhixu-hl.hl-mint {
  background: rgba(125, 222, 192, 0.45);
}
.zhixu-hl.hl-rose {
  background: rgba(243, 166, 181, 0.5);
}
.zhixu-hl.hl-sky {
  background: rgba(142, 197, 245, 0.5);
}
.zhixu-hl[data-tag]::after {
  content: attr(data-tag);
  display: inline-block;
  margin-left: 4px;
  padding: 0 5px;
  border-radius: var(--radius);
  background: var(--rail);
  color: #fff;
  font-size: 12px;
  line-height: 1.5;
  vertical-align: middle;
}
</style>
