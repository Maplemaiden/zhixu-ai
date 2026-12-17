<script setup>
/**
 * 课程脑图：参考夏令营 MindmapCanvas（SVG + 缩放/平移/点选），
 * 改为「中心 → 讲次 → 大纲」三层径向树，间距更舒展，点击可跳转学习台。
 */
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from "vue";
import { course, lectureEntriesFromCatalog } from "../data/catalog";

const props = defineProps({
  /** topicId → 进度文案（可选） */
  progressLabel: { type: Function, default: null },
});

const emit = defineEmits(["open-topic"]);

const ZOOM_MIN = 0.12;
const ZOOM_MAX = 2.8;
const ZOOM_STEP = 0.12;
/** 初始尽量铺满视口，缩短半径后整图可放大看清字 */
const FIT_RATIO = 0.96;

const viewportRef = ref(null);
const wideMap = ref(false);
const zoom = ref(1);
const fitZoom = ref(1);
const panX = ref(0);
const panY = ref(0);
const selectedId = ref("root");
const hoveredId = ref(null);
const collapsed = ref({});

const panDrag = ref(null);

function clampZoom(z) {
  return Math.min(ZOOM_MAX, Math.max(ZOOM_MIN, Math.round(z * 100) / 100));
}

function wrapLines(text, maxChars) {
  const t = String(text || "").trim();
  if (!t) return [""];
  const max = Math.max(4, maxChars);
  const lines = [];
  let rest = t;
  while (rest.length > 0) {
    if (rest.length <= max) {
      lines.push(rest);
      break;
    }
    let cut = max;
    const window = rest.slice(0, max + 1);
    const punct = Math.max(
      window.lastIndexOf("，"),
      window.lastIndexOf("、"),
      window.lastIndexOf("·"),
      window.lastIndexOf(" "),
      window.lastIndexOf("/")
    );
    if (punct >= Math.floor(max * 0.4)) cut = punct + 1;
    lines.push(rest.slice(0, cut).trimEnd());
    rest = rest.slice(cut).trimStart();
  }
  return lines.length ? lines : [""];
}

function measure(text, level) {
  // 字号偏大：靠缩短半径让整图仍能塞进视口
  const maxChars = level === 0 ? 7 : 9;
  const fontSize = level === 0 ? 20 : level === 1 ? 16 : 14;
  const charW = level === 0 ? 20 : level === 1 ? 16.5 : 14.5;
  const lineH = level === 0 ? 26 : level === 1 ? 22 : 19;
  const padY = level === 0 ? 18 : level === 1 ? 14 : 10;
  const padX = level === 0 ? 40 : level === 1 ? 30 : 22;
  const lines = level === 1
    ? text.split(/\s*·\s*/).flatMap((part) => wrapLines(part, maxChars))
    : wrapLines(text, maxChars);
  const longest = lines.reduce((m, l) => Math.max(m, l.length), 1);
  const minW = level === 0 ? 156 : level === 1 ? 128 : 100;
  const maxW = level === 0 ? 220 : level === 1 ? 180 : 156;
  const w = Math.min(maxW, Math.max(minW, Math.ceil(longest * charW + padX)));
  const h = padY * 2 + Math.max(1, lines.length) * lineH;
  return { lines, w, h, lineH, fontSize };
}

/** 三层径向：连线更短，字更大，层次仍清楚 */
function buildGraph() {
  const lectures = lectureEntriesFromCatalog();
  const n = lectures.length || 1;
  const cx = 0;
  const cy = 0;
  // 讲次环适中；大纲再外扩，并在扇区内拉开
  const rChapter = Math.max(220, 158 + n * 12);
  const rOutline = rChapter + 148;
  // 宽画布把环展开成椭圆，只改变节点位置，不拉伸字或边框。
  const wide = wideMap.value;
  const chapterX = wide ? rChapter * 1.5 : rChapter * 1.25;
  const chapterY = wide ? rChapter * 0.72 : rChapter;
  const outlineX = wide ? rOutline * 1.65 : rOutline * 1.3;
  const outlineY = wide ? rOutline * 0.78 : rOutline * 1.05;

  const nodes = [];
  const edges = [];

  const rootM = measure(course.name || "决策理论与方法", 0);
  nodes.push({
    id: "root",
    level: 0,
    text: course.name || "决策理论与方法",
    topicId: null,
    x: cx,
    y: cy,
    ...rootM,
  });

  lectures.forEach((lec, i) => {
    const angle = -Math.PI / 2 + (2 * Math.PI * i) / n;
    const chId = `ch:${lec.topicId}`;
    const chText = String(lec.chapterTitle || lec.title || `第${i + 1}讲`);
    const m = measure(chText, 1);
    const x = cx + chapterX * Math.cos(angle);
    const y = cy + chapterY * Math.sin(angle);
    nodes.push({
      id: chId,
      level: 1,
      text: chText,
      topicId: lec.topicId,
      chapterTitle: lec.chapterTitle,
      angle,
      x,
      y,
      ...m,
    });
    edges.push({ id: `e-root-${chId}`, source: "root", target: chId });

    if (collapsed.value[chId]) return;

    const outline = Array.isArray(lec.outline) ? lec.outline : [];
    const count = outline.length;
    if (!count) return;
    // 不让相邻两讲的知识点越过各自扇区的中线。
    const spread = Math.min((2 * Math.PI) / n, 0.12 + count * 0.1);
    outline.forEach((item, j) => {
      const t = count === 1 ? 0.5 : j / (count - 1);
      const a = angle - spread / 2 + spread * t;
      const oid = `out:${lec.topicId}:${j}`;
      const label = String(item || "");
      const om = measure(label, 2);
      const ox = cx + outlineX * Math.cos(a);
      const oy = cy + outlineY * Math.sin(a);
      nodes.push({
        id: oid,
        level: 2,
        text: label,
        topicId: lec.topicId,
        outlineIndex: j,
        parentId: chId,
        x: ox,
        y: oy,
        ...om,
      });
      edges.push({ id: `e-${chId}-${oid}`, source: chId, target: oid });
    });
  });

  placeOutlines(nodes, 12);

  let minX = Infinity;
  let minY = Infinity;
  let maxX = -Infinity;
  let maxY = -Infinity;
  for (const node of nodes) {
    minX = Math.min(minX, node.x - node.w / 2);
    maxX = Math.max(maxX, node.x + node.w / 2);
    minY = Math.min(minY, node.y - node.h / 2);
    maxY = Math.max(maxY, node.y + node.h / 2);
  }
  const pad = 16;
  const width = Math.ceil(maxX - minX + pad * 2);
  const height = Math.ceil(maxY - minY + pad * 2);
  const ox = pad - minX;
  const oy = pad - minY;
  for (const node of nodes) {
    node.x += ox;
    node.y += oy;
  }

  return { nodes, edges, width, height };
}

/** 固定中心和讲次，在已放置矩形的边缘找离原位置最近的空位。 */
function placeOutlines(nodes, gap) {
  const placed = nodes.filter((node) => node.level !== 2);
  for (const node of nodes.filter((item) => item.level === 2)) {
    // 障碍区包含当前节点的半宽、半高和安全间距，边界可取。
    const obstacles = placed.map((other) => {
      const dx = (node.w + other.w) / 2 + gap;
      const dy = (node.h + other.h) / 2 + gap;
      return { left: other.x - dx, right: other.x + dx, top: other.y - dy, bottom: other.y + dy };
    });
    const blocked = (x, y) => obstacles.some((r) =>
      x > r.left && x < r.right && y > r.top && y < r.bottom
    );
    if (blocked(node.x, node.y)) {
      const xs = [node.x, ...obstacles.flatMap((r) => [r.left, r.right])];
      const ys = [node.y, ...obstacles.flatMap((r) => [r.top, r.bottom])];
      let best = Infinity;
      const origin = { x: node.x, y: node.y };
      for (const x of xs) {
        for (const y of ys) {
          const distance = (x - origin.x) ** 2 + (y - origin.y) ** 2;
          if (distance >= best || blocked(x, y)) continue;
          best = distance;
          node.x = x;
          node.y = y;
        }
      }
    }
    placed.push(node);
  }
}

const graph = computed(() => buildGraph());

const byId = computed(() => {
  const m = new Map();
  for (const n of graph.value.nodes) m.set(n.id, n);
  return m;
});

const selected = computed(() => byId.value.get(selectedId.value) || null);

const hoverNeighbors = computed(() => {
  const id = hoveredId.value || selectedId.value;
  if (!id) return new Set();
  const s = new Set();
  for (const e of graph.value.edges) {
    if (e.source === id) s.add(e.target);
    else if (e.target === id) s.add(e.source);
  }
  return s;
});

function edgeActive(e) {
  const focus = hoveredId.value || selectedId.value;
  if (!focus) return false;
  return e.source === focus || e.target === focus;
}

function pointOnRect(node, toward, inset = 0) {
  const dx = toward.x - node.x;
  const dy = toward.y - node.y;
  if (dx === 0 && dy === 0) return { x: node.x, y: node.y };
  const hw = Math.max(node.w / 2 - inset, 1);
  const hh = Math.max(node.h / 2 - inset, 1);
  const tx = Math.abs(dx) > 1e-6 ? hw / Math.abs(dx) : Number.POSITIVE_INFINITY;
  const ty = Math.abs(dy) > 1e-6 ? hh / Math.abs(dy) : Number.POSITIVE_INFINITY;
  const t = Math.min(tx, ty);
  return { x: node.x + dx * t, y: node.y + dy * t };
}

function edgePath(e) {
  const a = byId.value.get(e.source);
  const b = byId.value.get(e.target);
  if (!a || !b) return "";
  const p1 = pointOnRect(a, b, 1);
  const p2 = pointOnRect(b, a, 1);
  const mx = (p1.x + p2.x) / 2;
  const my = (p1.y + p2.y) / 2;
  // 轻微外弓，层次更清晰
  const dx = p2.x - p1.x;
  const dy = p2.y - p1.y;
  const len = Math.hypot(dx, dy) || 1;
  const bow = Math.min(18, len * 0.08);
  const cx = mx - (dy / len) * bow;
  const cy = my + (dx / len) * bow;
  return `M ${p1.x} ${p1.y} Q ${cx} ${cy} ${p2.x} ${p2.y}`;
}

function computeFitZoom() {
  const el = viewportRef.value;
  const { width, height } = graph.value;
  if (!el || width <= 0 || height <= 0) return 1;
  const availW = Math.max(1, el.clientWidth - 16);
  const availH = Math.max(180, el.clientHeight - 16);
  return clampZoom(Math.min((availW * FIT_RATIO) / width, (availH * FIT_RATIO) / height));
}

function centerContent() {
  const el = viewportRef.value;
  if (!el) return;
  const { width, height } = graph.value;
  const z = zoom.value;
  panX.value = (el.clientWidth - width * z) / 2;
  panY.value = (el.clientHeight - height * z) / 2;
}

function fitView() {
  const next = computeFitZoom();
  fitZoom.value = next;
  zoom.value = next;
  nextTick(() => centerContent());
}

function zoomBy(delta) {
  const el = viewportRef.value;
  const prev = zoom.value;
  const next = clampZoom(prev + delta);
  if (!el || next === prev) {
    zoom.value = next;
    return;
  }
  // 以视口中心为锚点缩放
  const cx = el.clientWidth / 2;
  const cy = el.clientHeight / 2;
  const wx = (cx - panX.value) / prev;
  const wy = (cy - panY.value) / prev;
  zoom.value = next;
  panX.value = cx - wx * next;
  panY.value = cy - wy * next;
}

function onWheel(e) {
  e.preventDefault();
  zoomBy(e.deltaY > 0 ? -ZOOM_STEP : ZOOM_STEP);
}

function onPanDown(e) {
  if (e.button != null && e.button !== 0) return;
  // 点在节点上不拖动画布
  if (e.target?.closest?.(".mm-node")) return;
  panDrag.value = {
    sx: e.clientX,
    sy: e.clientY,
    ox: panX.value,
    oy: panY.value,
    moved: false,
  };
  e.currentTarget?.setPointerCapture?.(e.pointerId);
}

function onPanMove(e) {
  const d = panDrag.value;
  if (!d) return;
  const dx = e.clientX - d.sx;
  const dy = e.clientY - d.sy;
  if (Math.abs(dx) > 3 || Math.abs(dy) > 3) d.moved = true;
  panX.value = d.ox + dx;
  panY.value = d.oy + dy;
}

function onPanUp() {
  panDrag.value = null;
}

function selectNode(node) {
  selectedId.value = node.id;
}

function toggleCollapse(node) {
  if (node.level !== 1) return;
  collapsed.value = {
    ...collapsed.value,
    [node.id]: !collapsed.value[node.id],
  };
}

function jumpTo(node) {
  if (!node?.topicId) return;
  emit("open-topic", node.topicId);
}

function onNodeClick(node, e) {
  e.stopPropagation();
  selectNode(node);
  if (node.level === 1 && e.detail === 2) {
    jumpTo(node);
  }
}

function onNodeDblClick(node, e) {
  e.stopPropagation();
  if (node.topicId) jumpTo(node);
}

const progressText = computed(() => {
  const n = selected.value;
  if (!n?.topicId || typeof props.progressLabel !== "function") return "";
  return props.progressLabel(n.topicId) || "";
});

function scheduleFit(times = 2) {
  let left = times;
  const run = () => {
    fitView();
    left -= 1;
    if (left > 0) requestAnimationFrame(run);
  };
  nextTick(() => requestAnimationFrame(run));
}

let ro = null;
onMounted(() => {
  // 等卡片布局出高度后再适配，避免初始偏上/偏小
  const updateShape = () => {
    const el = viewportRef.value;
    if (el) wideMap.value = el.clientWidth > el.clientHeight * 1.45;
  };
  updateShape();
  scheduleFit(3);
  if (typeof ResizeObserver !== "undefined" && viewportRef.value) {
    ro = new ResizeObserver(() => {
      updateShape();
      const next = computeFitZoom();
      const atFit = Math.abs(zoom.value - fitZoom.value) < 0.08;
      fitZoom.value = next;
      if (atFit) {
        zoom.value = next;
        centerContent();
      }
    });
    ro.observe(viewportRef.value);
  }
});
onUnmounted(() => {
  ro?.disconnect();
});

watch(
  () => graph.value.width + "x" + graph.value.height,
  () => scheduleFit(2)
);
</script>

<template>
  <div class="course-mm">
    <div class="course-mm-toolbar">
      <div class="course-mm-legend" aria-hidden="true">
        <span class="lg root">课程</span>
        <span class="lg ch">讲次</span>
        <span class="lg out">知识点</span>
      </div>
      <div class="course-mm-tools">
        <button class="mm-tool" type="button" title="缩小" @click="zoomBy(-ZOOM_STEP)">−</button>
        <button class="mm-tool mm-pct" type="button" title="适应画布" @click="fitView">
          {{ Math.round(zoom * 100) }}%
        </button>
        <button class="mm-tool" type="button" title="放大" @click="zoomBy(ZOOM_STEP)">+</button>
        <button class="mm-tool" type="button" title="重置视图" @click="fitView">复位</button>
      </div>
    </div>

    <div
      ref="viewportRef"
      class="course-mm-viewport"
      @wheel.prevent="onWheel"
      @pointerdown="onPanDown"
      @pointermove="onPanMove"
      @pointerup="onPanUp"
      @pointercancel="onPanUp"
    >
      <svg
        class="course-mm-svg"
        :width="graph.width"
        :height="graph.height"
        :style="{
          transform: `translate(${panX}px, ${panY}px) scale(${zoom})`,
          transformOrigin: '0 0',
        }"
      >
        <g class="mm-edges">
          <path
            v-for="e in graph.edges"
            :key="e.id"
            :d="edgePath(e)"
            class="mm-edge"
            :class="{
              active: edgeActive(e),
              dim: (hoveredId || selectedId) && !edgeActive(e),
              'lv-root': e.source === 'root',
            }"
            fill="none"
          />
        </g>

        <g
          v-for="n in graph.nodes"
          :key="n.id"
          class="mm-node"
          :class="[
            `lv-${n.level}`,
            {
              selected: selectedId === n.id,
              hovered: hoveredId === n.id,
              neighbor: hoverNeighbors.has(n.id),
              jumpable: !!n.topicId,
            },
          ]"
          :transform="`translate(${n.x}, ${n.y})`"
          @pointerenter="hoveredId = n.id"
          @pointerleave="hoveredId = null"
          @click="onNodeClick(n, $event)"
          @dblclick="onNodeDblClick(n, $event)"
        >
          <rect
            :x="-n.w / 2"
            :y="-n.h / 2"
            :width="n.w"
            :height="n.h"
            rx="4"
            ry="4"
          />
          <text
            v-for="(line, li) in n.lines"
            :key="li"
            text-anchor="middle"
            :y="(li - (n.lines.length - 1) / 2) * n.lineH"
            dominant-baseline="middle"
            :font-size="n.fontSize"
          >
            {{ line }}
          </text>
          <title>
            {{ n.level === 0 ? n.text : n.level === 1 ? `${n.chapterTitle || n.text}（双击进入）` : `${n.text} · 双击进入本讲` }}
          </title>
        </g>
      </svg>
    </div>

    <div class="course-mm-footer">
      <div class="course-mm-sel" v-if="selected">
        <div class="sel-main">
          <b>{{ selected.chapterTitle || selected.text }}</b>
          <span class="tiny" v-if="selected.level === 0">中心节点 · 拖动画布浏览 · 滚轮缩放</span>
          <span class="tiny" v-else-if="selected.level === 1">
            讲次节点 · {{ progressText || "点击右侧进入学习台" }}
          </span>
          <span class="tiny" v-else>知识点 · 属于本讲大纲，可跳转学习台</span>
        </div>
        <div class="sel-actions">
          <button
            v-if="selected.level === 1"
            class="mm-action"
            type="button"
            @click="toggleCollapse(selected)"
          >
            {{ collapsed[selected.id] ? "展开大纲" : "收起大纲" }}
          </button>
          <button
            v-if="selected.topicId"
            class="mm-action mm-action-primary"
            type="button"
            @click="jumpTo(selected)"
          >
            进入学习台
          </button>
        </div>
      </div>
      <p v-else class="tiny mm-hint">点击节点查看；双击讲次/知识点跳转学习台</p>
    </div>
  </div>
</template>

<style scoped>
.course-mm { display: flex; flex-direction: column; min-width: 0; gap: 12px; }
.course-mm-toolbar, .course-mm-sel, .course-mm-tools, .course-mm-legend, .sel-actions {
  min-width: 0;
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}
.course-mm-toolbar, .course-mm-sel { justify-content: space-between; }
.lg { font-size: .875rem; font-weight: 500; color: var(--text); padding-block: 4px; }
.lg + .lg { margin-left: 10px; }
.lg.root { color: var(--ink); font-weight: 700; }
.lg.ch { color: var(--primary); font-weight: 650; }
.mm-tool, .mm-action {
  min-height: var(--tool);
  min-width: var(--tool);
  padding: 4px 10px;
  border-radius: var(--radius);
  border: 1px solid var(--control-line);
  background: var(--surface);
  color: var(--text);
  font-weight: 600;
  font-size: .875rem;
}
.mm-tool:first-child, .mm-tool:nth-child(3) { font-size: 1.125rem; }
.mm-pct { min-width: 64px; }
.mm-action { min-height: var(--hit); }
.mm-action-primary { color: white; background: var(--primary); border-color: transparent; }
/* 平移和缩放只属于画布；保留 JS 计算的 SVG 本征宽高与原点。 */
.course-mm-viewport {
  position: relative;
  min-width: 0;
  height: clamp(400px, 58dvh, 640px);
  overflow: hidden;
  border-radius: var(--radius);
  border: 1px solid var(--border);
  background: var(--surface);
  cursor: grab;
  touch-action: none;
}
.course-mm-viewport:active { cursor: grabbing; }
.course-mm-svg { display: block; overflow: visible; }
.mm-edge { stroke: var(--control-line); stroke-width: 1.8; transition: opacity .14s, stroke .14s; }
.mm-edge.lv-root { stroke: var(--muted); stroke-width: 2.25; }
.mm-edge.active { stroke: var(--primary); stroke-width: 3; }
.mm-edge.dim { stroke-width: 1.4; }
.mm-node { cursor: pointer; }
.mm-node rect { stroke-width: 1.5; transition: stroke .14s, fill .14s; }
.mm-node text { font-family: inherit; font-weight: 650; pointer-events: none; user-select: none; }
.mm-node.lv-0 rect { fill: var(--rail); stroke: var(--rail); }
.mm-node.lv-0 text { fill: white; }
.mm-node.lv-1 rect { fill: var(--primary-soft); stroke: var(--control-line); }
.mm-node.lv-1 text { fill: var(--primary-down); }
.mm-node.lv-2 rect { fill: var(--surface); stroke: var(--control-line); }
.mm-node.lv-2 text { fill: var(--ink); font-weight: 500; }
.mm-node.neighbor rect { stroke: var(--primary); }
.mm-node.selected rect { stroke: var(--primary-hover); stroke-width: 4; stroke-dasharray: 8 3; }
.course-mm-sel { padding-block: 12px; border-bottom: 1px solid var(--border); }
.sel-main { min-width: 0; display: grid; gap: 4px; }
.sel-main b { color: var(--ink); line-height: 1.5; }
.tiny { font-size: .875rem; color: var(--muted); line-height: 1.55; margin: 0; }
@media (hover: hover) and (pointer: fine) {
  button:hover { border-color: var(--primary); color: var(--primary); background: var(--primary-soft); }
  .mm-action-primary:hover { color: #fff; background: var(--primary-hover); }
  .mm-node.hovered rect { stroke: var(--primary); stroke-width: 3; }
}
@media (max-width: 720px), (orientation: landscape) and (max-height: 500px) and (max-width: 1000px) and (pointer: coarse) {
  .course-mm-viewport { height: clamp(230px, 52dvh, 480px); }
}
@media (forced-colors: active) {
  .mm-node:is(.lv-0, .lv-1, .lv-2) rect { fill: Canvas; stroke: CanvasText; }
  .mm-edge { stroke: CanvasText; }
  .mm-node:is(.lv-0, .lv-1, .lv-2) text { fill: CanvasText; }
  .mm-node.selected rect, .mm-edge.active { stroke: Highlight !important; }
}

@media (min-width: 1441px) and (min-height: 850px) and (pointer: fine) {
  @container review (min-width: 1360px) {
    .course-mm { gap: 10px; }
    .course-mm-viewport { height: clamp(605px, 65dvh, 690px); }
  }
}
</style>
