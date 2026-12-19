<script setup>
/**
 * 课件标注轮盘：可拖动；鼠标 / 画笔 / 荧光笔 / 文字框 / 橡皮 / 截图。
 * 默认是鼠标（不拦截点击）。笔迹叠在 1280×720 幻灯片坐标，随舞台缩放。
 */
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";

const props = defineProps({
  pageIndex: { type: Number, default: 0 },
  chapterId: { type: String, default: "" },
  userId: { type: [String, Number], default: "" },
  slideSrc: { type: String, default: "" },
  slideTitle: { type: String, default: "" },
  width: { type: Number, default: 1280 },
  height: { type: Number, default: 720 },
});

const emit = defineEmits(["snapshot"]);

const TOOLS = [
  { id: "idle", label: "鼠标", hint: "普通指针，不再标注" },
  { id: "pen", label: "画", hint: "细笔勾画" },
  { id: "mark", label: "荧光笔", hint: "半透明高亮" },
  { id: "text", label: "文字", hint: "可拖动的文字框" },
  { id: "clear", label: "橡皮", hint: "滑动擦掉笔迹；擦到文字会确认" },
  { id: "snap", label: "截图", hint: "记入我的标注" },
];

const PEN = { color: "#e11d48", width: 4, alpha: 1 };
const MARK = { color: "rgba(250, 204, 21, 0.42)", width: 22, alpha: 1 };
const HUB = 48;
const POS_KEY = "zhixu_ppt_wheel_pos_v1";
const NOTE_W = 200;
const NOTE_FONT = 18;
/** 1280 画布上的橡皮半径，舞台上大约 20px。 */
const ERASER_R = 34;

const canvasEl = ref(null);
const markRootEl = ref(null);
const chromeEl = ref(null);
const wheelOpen = ref(false);
const tool = ref("idle");
const status = ref("");
const snapping = ref(false);
const dragging = ref(false);
const pos = ref({ x: 24, y: 160 });
const slotSize = ref({ w: 0, h: 0 });
const notes = ref([]);
const editingId = ref("");
const eraseCursor = ref(null);
const eraseAsk = ref(null);
const snapToast = ref("");

/** @type {Record<number, Array<{tool:string, points:number[][]}>>} */
let pages = {};
/** @type {null | {tool:string, points:number[][]}} */
let live = null;
let statusTimer = 0;
let toastTimer = 0;
let slotRo = null;
/** @type {null | {pointerId:number, ox:number, oy:number, sx:number, sy:number, moved:boolean}} */
let drag = null;
/** @type {null | {id:string, ox:number, oy:number, pointerId:number}} */
let noteDrag = null;
/** @type {null | {pointerId:number, x:number, y:number}} */
let placeStart = null;
let skipNotesWatch = false;
let erasing = false;
let eraseDirty = false;
/** @type {number[] | null} */
let lastErase = null;
const eraseSkip = new Set();

function storageKey() {
  const uid = String(props.userId || "guest");
  const ch = String(props.chapterId || "ch");
  return `zhixu_ppt_ink_v1:${uid}:${ch}`;
}

function loadPages() {
  try {
    const raw = JSON.parse(localStorage.getItem(storageKey()) || "{}");
    pages = raw && typeof raw === "object" ? raw : {};
  } catch {
    pages = {};
  }
  pullNotes();
}

function savePages() {
  try {
    localStorage.setItem(storageKey(), JSON.stringify(pages));
  } catch {
    /* quota */
  }
}

function pageData() {
  const key = String(props.pageIndex);
  const raw = pages[key];
  if (Array.isArray(raw)) {
    pages[key] = { strokes: raw, notes: [] };
  } else if (!raw || typeof raw !== "object") {
    pages[key] = { strokes: [], notes: [] };
  } else {
    if (!Array.isArray(pages[key].strokes)) pages[key].strokes = [];
    if (!Array.isArray(pages[key].notes)) pages[key].notes = [];
  }
  return pages[key];
}

function pageStrokes() {
  return pageData().strokes;
}

function pullNotes() {
  skipNotesWatch = true;
  notes.value = pageData().notes.map((n) => ({
    id: n.id,
    x: Number(n.x) || 0,
    y: Number(n.y) || 0,
    w: Number(n.w) || NOTE_W,
    text: String(n.text || ""),
  }));
  nextTick(() => {
    skipNotesWatch = false;
  });
}

function pushNotes() {
  pageData().notes = notes.value.map((n) => ({
    id: n.id,
    x: n.x,
    y: n.y,
    w: n.w,
    text: n.text,
  }));
  savePages();
}

function styleFor(kind) {
  return kind === "mark" ? MARK : PEN;
}

function redraw() {
  const c = canvasEl.value;
  if (!c) return;
  const ctx = c.getContext("2d");
  if (!ctx) return;
  ctx.clearRect(0, 0, c.width, c.height);
  for (const s of pageStrokes()) paintStroke(ctx, s);
  if (live) paintStroke(ctx, live);
}

function paintStroke(ctx, stroke) {
  const pts = stroke?.points;
  if (!pts || pts.length < 1) return;
  const st = styleFor(stroke.tool);
  ctx.save();
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  ctx.strokeStyle = st.color;
  ctx.lineWidth = st.width;
  ctx.beginPath();
  ctx.moveTo(pts[0][0], pts[0][1]);
  for (let i = 1; i < pts.length; i += 1) ctx.lineTo(pts[i][0], pts[i][1]);
  if (pts.length === 1) {
    ctx.lineTo(pts[0][0] + 0.01, pts[0][1]);
  }
  ctx.stroke();
  ctx.restore();
}

function toCanvasPoint(e) {
  const c = canvasEl.value;
  if (!c) return null;
  const r = c.getBoundingClientRect();
  if (!r.width || !r.height) return null;
  const x = ((e.clientX - r.left) / r.width) * c.width;
  const y = ((e.clientY - r.top) / r.height) * c.height;
  return [x, y];
}

function distPointSeg(px, py, ax, ay, bx, by) {
  const dx = bx - ax;
  const dy = by - ay;
  const len2 = dx * dx + dy * dy;
  if (len2 < 0.0001) return Math.hypot(px - ax, py - ay);
  let t = ((px - ax) * dx + (py - ay) * dy) / len2;
  t = Math.max(0, Math.min(1, t));
  return Math.hypot(px - (ax + t * dx), py - (ay + t * dy));
}

function splitStrokeByEraser(stroke, cx, cy, r) {
  const pts = stroke.points;
  if (!pts?.length) return [];
  const r2 = r * r;
  const inside = (p) => {
    const dx = p[0] - cx;
    const dy = p[1] - cy;
    return dx * dx + dy * dy <= r2;
  };
  const segs = [];
  let cur = [];
  for (let i = 0; i < pts.length; i += 1) {
    const p = pts[i];
    const hitPt = inside(p);
    const hitSeg =
      !hitPt &&
      cur.length > 0 &&
      distPointSeg(cx, cy, cur[cur.length - 1][0], cur[cur.length - 1][1], p[0], p[1]) <= r;
    if (hitPt || hitSeg) {
      if (cur.length) segs.push(cur);
      cur = hitPt ? [] : [p];
    } else {
      cur.push(p);
    }
  }
  if (cur.length) segs.push(cur);
  const allowDot = pts.length === 1;
  const kept = segs.filter((s) => s.length > 1 || (allowDot && s.length === 1));
  if (!kept.length) return [];
  if (kept.length === 1 && kept[0].length === pts.length) return [stroke];
  return kept.map((points) => ({ tool: stroke.tool, points }));
}

function noteCanvasRect(note) {
  const root = markRootEl.value;
  const el = root?.querySelector(`[data-note-box="${note.id}"]`);
  if (root && el) {
    const rr = root.getBoundingClientRect();
    const nr = el.getBoundingClientRect();
    if (rr.width && rr.height) {
      return {
        x: ((nr.left - rr.left) / rr.width) * props.width,
        y: ((nr.top - rr.top) / rr.height) * props.height,
        w: (nr.width / rr.width) * props.width,
        h: (nr.height / rr.height) * props.height,
      };
    }
  }
  const lines = Math.max(1, String(note.text || "").split("\n").length);
  return { x: note.x, y: note.y, w: note.w || NOTE_W, h: 32 + lines * 26 };
}

function circleHitsRect(cx, cy, r, rect) {
  const nx = Math.max(rect.x, Math.min(cx, rect.x + rect.w));
  const ny = Math.max(rect.y, Math.min(cy, rect.y + rect.h));
  const dx = cx - nx;
  const dy = cy - ny;
  return dx * dx + dy * dy <= r * r;
}

function eraseInkAt(cx, cy) {
  const strokes = pageStrokes();
  const next = [];
  let changed = false;
  for (const s of strokes) {
    const hitR = ERASER_R + styleFor(s.tool).width / 2;
    const parts = splitStrokeByEraser(s, cx, cy, hitR);
    if (parts.length !== 1 || parts[0] !== s) changed = true;
    next.push(...parts);
  }
  if (!changed) return;
  pageData().strokes = next;
  eraseDirty = true;
  redraw();
}

function askEraseNote(note) {
  if (!note || eraseAsk.value || eraseSkip.has(note.id)) return;
  eraseAsk.value = {
    id: note.id,
    text: String(note.text || "").trim(),
  };
}

function eraseNotesAt(cx, cy) {
  if (eraseAsk.value) return;
  for (const n of notes.value) {
    if (eraseSkip.has(n.id)) continue;
    if (circleHitsRect(cx, cy, ERASER_R, noteCanvasRect(n))) {
      askEraseNote(n);
      return;
    }
  }
}

function eraseAt(cx, cy) {
  if (eraseAsk.value) return;
  eraseInkAt(cx, cy);
  eraseNotesAt(cx, cy);
}

function eraseAlong(from, to) {
  const dist = Math.hypot(to[0] - from[0], to[1] - from[1]);
  const step = ERASER_R * 0.55;
  const n = Math.max(1, Math.ceil(dist / step));
  for (let i = 1; i <= n; i += 1) {
    const t = i / n;
    eraseAt(from[0] + (to[0] - from[0]) * t, from[1] + (to[1] - from[1]) * t);
    if (eraseAsk.value) return;
  }
}

function flushErase() {
  if (!eraseDirty) return;
  savePages();
  eraseDirty = false;
}

function confirmEraseNote() {
  const id = eraseAsk.value?.id;
  eraseAsk.value = null;
  if (id) removeNote(id);
  flushErase();
}

function cancelEraseNote() {
  if (eraseAsk.value) eraseSkip.add(eraseAsk.value.id);
  eraseAsk.value = null;
  flushErase();
}

function endEraseStroke() {
  erasing = false;
  lastErase = null;
  flushErase();
}

function onPointerDown(e) {
  if (e.button != null && e.button !== 0) return;
  const pt = toCanvasPoint(e);
  if (!pt) return;
  if (tool.value === "clear") {
    if (eraseAsk.value) return;
    erasing = true;
    lastErase = pt;
    eraseCursor.value = { x: pt[0], y: pt[1] };
    try {
      e.currentTarget.setPointerCapture(e.pointerId);
    } catch {
      /* ignore */
    }
    e.preventDefault();
    eraseAt(pt[0], pt[1]);
    return;
  }
  if (tool.value !== "pen" && tool.value !== "mark") return;
  live = { tool: tool.value, points: [pt] };
  try {
    e.currentTarget.setPointerCapture(e.pointerId);
  } catch {
    /* ignore */
  }
  e.preventDefault();
  redraw();
}

function onPointerMove(e) {
  const pt = toCanvasPoint(e);
  if (tool.value === "clear") {
    if (pt) eraseCursor.value = { x: pt[0], y: pt[1] };
    if (erasing && pt && !eraseAsk.value) {
      eraseAlong(lastErase || pt, pt);
      lastErase = pt;
    }
    return;
  }
  if (!live) return;
  if (!pt) return;
  const last = live.points[live.points.length - 1];
  const dx = pt[0] - last[0];
  const dy = pt[1] - last[1];
  if (dx * dx + dy * dy < 4) return;
  live.points.push(pt);
  redraw();
}

function onPointerUp() {
  if (erasing) {
    endEraseStroke();
    return;
  }
  if (!live) return;
  if (live.points.length) {
    pageStrokes().push(live);
    savePages();
  }
  live = null;
  redraw();
}

function onCanvasLeave() {
  if (!erasing) eraseCursor.value = null;
}

function say(msg) {
  status.value = msg;
  if (statusTimer) clearTimeout(statusTimer);
  statusTimer = window.setTimeout(() => {
    status.value = "";
    statusTimer = 0;
  }, 2200);
}

function showSnapToast(msg) {
  snapToast.value = msg;
  if (toastTimer) clearTimeout(toastTimer);
  toastTimer = window.setTimeout(() => {
    snapToast.value = "";
    toastTimer = 0;
  }, 2600);
}

function slotEl() {
  return document.getElementById("ppt-mark-dock");
}

function clampPos(x, y) {
  const slot = slotEl();
  const pad = 10;
  const maxX = slot ? Math.max(pad, slot.clientWidth - HUB - pad) : 240;
  const maxY = slot ? Math.max(pad, slot.clientHeight - HUB - pad) : 240;
  return {
    x: Math.max(pad, Math.min(maxX, x)),
    y: Math.max(pad, Math.min(maxY, y)),
  };
}

function defaultPos() {
  const slot = slotEl();
  if (!slot || slot.clientHeight < 80) return { x: 24, y: 180 };
  return { x: 20, y: Math.max(20, slot.clientHeight - 92) };
}

function loadPos() {
  try {
    const raw = JSON.parse(localStorage.getItem(POS_KEY) || "null");
    if (raw && Number.isFinite(raw.x) && Number.isFinite(raw.y)) {
      pos.value = clampPos(raw.x, raw.y);
      return;
    }
  } catch {
    /* ignore */
  }
  pos.value = clampPos(defaultPos().x, defaultPos().y);
}

function savePos() {
  try {
    localStorage.setItem(POS_KEY, JSON.stringify(pos.value));
  } catch {
    /* quota */
  }
}

function readSlotSize() {
  const slot = slotEl();
  slotSize.value = {
    w: slot?.clientWidth || 0,
    h: slot?.clientHeight || 0,
  };
}

const fanAngles = computed(() => {
  const w = slotSize.value.w || 800;
  const h = slotSize.value.h || 440;
  const left = pos.value.x + HUB / 2 < w / 2;
  const top = pos.value.y + HUB / 2 < h / 2;
  if (left && top) return [6, 38, 70, 102, 134, 166];
  if (left && !top) return [-90, -56, -22, 12, 46, 80];
  if (!left && top) return [174, 142, 110, 78, 46, 14];
  return [-90, -124, -158, 168, 134, 100];
});

const orbitTools = computed(() =>
  TOOLS.map((t, i) => ({ ...t, angle: fanAngles.value[i] ?? i * 90 }))
);

const statusAbove = computed(() => pos.value.y > (slotSize.value.h || 440) - 120);

function unbindDrag() {
  window.removeEventListener("pointermove", onHubMove);
  window.removeEventListener("pointerup", onHubUp);
  window.removeEventListener("pointercancel", onHubUp);
}

function onHubDown(e) {
  if (e.button != null && e.button !== 0) return;
  const slot = slotEl();
  if (!slot) return;
  const r = slot.getBoundingClientRect();
  drag = {
    pointerId: e.pointerId,
    ox: e.clientX - r.left - pos.value.x,
    oy: e.clientY - r.top - pos.value.y,
    sx: e.clientX,
    sy: e.clientY,
    moved: false,
  };
  window.addEventListener("pointermove", onHubMove);
  window.addEventListener("pointerup", onHubUp);
  window.addEventListener("pointercancel", onHubUp);
  try {
    e.currentTarget.setPointerCapture(e.pointerId);
  } catch {
    /* ignore */
  }
  e.preventDefault();
  e.stopPropagation();
}

function onHubMove(e) {
  if (!drag) return;
  if (e.pointerId != null && drag.pointerId != null && e.pointerId !== drag.pointerId) return;
  const dist = Math.hypot(e.clientX - drag.sx, e.clientY - drag.sy);
  if (!drag.moved && dist < 5) return;
  if (!drag.moved) {
    drag.moved = true;
    dragging.value = true;
    wheelOpen.value = false;
  }
  const slot = slotEl();
  if (!slot) return;
  const r = slot.getBoundingClientRect();
  pos.value = clampPos(e.clientX - r.left - drag.ox, e.clientY - r.top - drag.oy);
}

function onHubUp(e) {
  if (!drag) return;
  if (e.pointerId != null && drag.pointerId != null && e.pointerId !== drag.pointerId) return;
  const moved = drag.moved;
  drag = null;
  dragging.value = false;
  unbindDrag();
  if (moved) {
    savePos();
    return;
  }
  wheelOpen.value = !wheelOpen.value;
}

function pick(id) {
  if (id === "snap") {
    wheelOpen.value = false;
    void doSnap();
    return;
  }
  const prev = tool.value;
  const next = id === "idle" || prev === id ? "idle" : id;
  tool.value = next;
  wheelOpen.value = false;
  eraseAsk.value = null;
  eraseCursor.value = null;
  erasing = false;
  lastErase = null;
  eraseSkip.clear();
  if (next === "idle" && prev !== "idle") say("已切回鼠标");
  if (next === "text") say("点幻灯片放下文字框");
  if (next === "clear") say("按住并滑动，擦掉笔迹");
}

function wrapNoteLines(ctx, text, maxW) {
  const lines = [];
  for (const para of String(text || "").split("\n")) {
    if (!para) {
      lines.push("");
      continue;
    }
    let line = "";
    for (const ch of para) {
      const next = line + ch;
      if (line && ctx.measureText(next).width > maxW) {
        lines.push(line);
        line = ch;
      } else {
        line = next;
      }
    }
    if (line) lines.push(line);
  }
  return lines.slice(0, 12);
}

function roundNoteRect(ctx, x, y, w, h, r) {
  const rr = Math.min(r, w / 2, h / 2);
  ctx.beginPath();
  ctx.moveTo(x + rr, y);
  ctx.arcTo(x + w, y, x + w, y + h, rr);
  ctx.arcTo(x + w, y + h, x, y + h, rr);
  ctx.arcTo(x, y + h, x, y, rr);
  ctx.arcTo(x, y, x + w, y, rr);
  ctx.closePath();
}

function paintNotesOn(ctx) {
  const font = `${NOTE_FONT}px "PingFang SC","Microsoft YaHei","Noto Sans SC",sans-serif`;
  ctx.save();
  ctx.font = font;
  ctx.textBaseline = "top";
  const padX = 10;
  const padY = 8;
  const lineH = 26;
  for (const n of notes.value) {
    const body = String(n.text || "").trim() || "文字";
    const boxW = Math.max(120, Math.min(n.w || NOTE_W, 360));
    const lines = wrapNoteLines(ctx, body, boxW - padX * 2);
    const boxH = padY * 2 + Math.max(1, lines.length) * lineH;
    roundNoteRect(ctx, n.x, n.y, boxW, boxH, 6);
    ctx.fillStyle = "rgba(255, 251, 235, 0.94)";
    ctx.fill();
    ctx.strokeStyle = "rgba(36, 84, 72, 0.28)";
    ctx.lineWidth = 1;
    ctx.stroke();
    ctx.fillStyle = "#222820";
    lines.forEach((line, i) => {
      ctx.fillText(line, n.x + padX, n.y + padY + i * lineH);
    });
  }
  ctx.restore();
}

function clampNote(x, y, w) {
  const boxW = w || NOTE_W;
  return {
    x: Math.max(8, Math.min(props.width - boxW - 8, x)),
    y: Math.max(8, Math.min(props.height - 40, y)),
  };
}

function onPlaceNoteDown(e) {
  if (tool.value !== "text") return;
  if (e.button != null && e.button !== 0) return;
  placeStart = { pointerId: e.pointerId, x: e.clientX, y: e.clientY };
  e.preventDefault();
}

function onPlaceNoteCancel() {
  placeStart = null;
}

function onPlaceNoteUp(e) {
  if (!placeStart) return;
  if (e.pointerId != null && placeStart.pointerId !== e.pointerId) return;
  const moved = Math.hypot(e.clientX - placeStart.x, e.clientY - placeStart.y) > 6;
  placeStart = null;
  if (moved || tool.value !== "text") return;
  const pt = toCanvasPoint(e);
  if (!pt) return;
  const at = clampNote(pt[0] - 8, pt[1] - 8, NOTE_W);
  const n = {
    id: `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`,
    x: at.x,
    y: at.y,
    w: NOTE_W,
    text: "",
  };
  notes.value.push(n);
  editingId.value = n.id;
  nextTick(() => {
    const el = markRootEl.value?.querySelector(`textarea[data-note="${n.id}"]`);
    el?.focus();
  });
}

function unbindNoteDrag() {
  window.removeEventListener("pointermove", onNoteHandleMove);
  window.removeEventListener("pointerup", onNoteHandleUp);
  window.removeEventListener("pointercancel", onNoteHandleUp);
}

function onNoteHandleDown(e, note) {
  if (e.button != null && e.button !== 0) return;
  const root = markRootEl.value;
  if (!root) return;
  const r = root.getBoundingClientRect();
  noteDrag = {
    id: note.id,
    pointerId: e.pointerId,
    ox: e.clientX - r.left - (note.x / props.width) * r.width,
    oy: e.clientY - r.top - (note.y / props.height) * r.height,
  };
  window.addEventListener("pointermove", onNoteHandleMove);
  window.addEventListener("pointerup", onNoteHandleUp);
  window.addEventListener("pointercancel", onNoteHandleUp);
  try {
    e.currentTarget.setPointerCapture(e.pointerId);
  } catch {
    /* ignore */
  }
  e.preventDefault();
  e.stopPropagation();
}

function onNoteHandleMove(e) {
  if (!noteDrag) return;
  if (e.pointerId != null && noteDrag.pointerId !== e.pointerId) return;
  const note = notes.value.find((n) => n.id === noteDrag.id);
  const root = markRootEl.value;
  if (!note || !root) return;
  const r = root.getBoundingClientRect();
  const x = ((e.clientX - r.left - noteDrag.ox) / r.width) * props.width;
  const y = ((e.clientY - r.top - noteDrag.oy) / r.height) * props.height;
  const at = clampNote(x, y, note.w);
  note.x = at.x;
  note.y = at.y;
}

function onNoteHandleUp() {
  noteDrag = null;
  unbindNoteDrag();
}

function removeNote(id) {
  notes.value = notes.value.filter((n) => n.id !== id);
  if (editingId.value === id) editingId.value = "";
}

function onNoteBlur(note) {
  if (editingId.value === note.id) editingId.value = "";
  if (!String(note.text || "").trim()) {
    window.setTimeout(() => {
      if (editingId.value === note.id) return;
      const liveNote = notes.value.find((n) => n.id === note.id);
      if (liveNote && !String(liveNote.text || "").trim()) removeNote(note.id);
    }, 160);
  }
}

function loadImage(src) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = () => reject(new Error("课件图加载失败"));
    img.src = src;
  });
}

async function doSnap() {
  if (snapping.value) return;
  snapping.value = true;
  try {
    const w = props.width;
    const h = props.height;
    const out = document.createElement("canvas");
    out.width = w;
    out.height = h;
    const ctx = out.getContext("2d");
    if (!ctx) throw new Error("无法截图");
    ctx.fillStyle = "#0b1724";
    ctx.fillRect(0, 0, w, h);
    if (props.slideSrc) {
      try {
        const img = await loadImage(props.slideSrc);
        ctx.drawImage(img, 0, 0, w, h);
      } catch {
        ctx.fillStyle = "#fff";
        ctx.fillRect(0, 0, w, h);
      }
    }
    if (canvasEl.value) ctx.drawImage(canvasEl.value, 0, 0);
    paintNotesOn(ctx);
    const dataUrl = out.toDataURL("image/jpeg", 0.82);
    emit("snapshot", {
      dataUrl,
      pageIndex: props.pageIndex,
      title: props.slideTitle || `第 ${props.pageIndex + 1} 页`,
    });
    say("正在记入我的标注…");
  } catch (e) {
    say(e?.message || "截图失败");
  } finally {
    snapping.value = false;
  }
}

function onSnapDone(ok, msg) {
  if (ok) {
    status.value = "";
    if (statusTimer) {
      clearTimeout(statusTimer);
      statusTimer = 0;
    }
    showSnapToast("已记入我的标注");
    return;
  }
  say(msg || "截图未保存");
}

watch(
  () => [props.chapterId, props.userId],
  () => {
    loadPages();
    redraw();
  }
);

watch(
  () => props.pageIndex,
  () => {
    live = null;
    editingId.value = "";
    eraseAsk.value = null;
    eraseCursor.value = null;
    erasing = false;
    lastErase = null;
    eraseSkip.clear();
    pullNotes();
    redraw();
  }
);

watch(
  notes,
  () => {
    if (skipNotesWatch) return;
    pushNotes();
  },
  { deep: true }
);

function onKey(e) {
  if (e.key !== "Escape") return;
  if (eraseAsk.value) {
    cancelEraseNote();
    return;
  }
  if (editingId.value) {
    editingId.value = "";
    const el = markRootEl.value?.querySelector("textarea:focus");
    el?.blur();
    return;
  }
  tool.value = "idle";
  wheelOpen.value = false;
  live = null;
  erasing = false;
  eraseCursor.value = null;
}

function bindSlot() {
  const slot = slotEl();
  slotRo?.disconnect();
  slotRo = null;
  if (!slot || typeof ResizeObserver === "undefined") return;
  slotRo = new ResizeObserver(() => {
    readSlotSize();
    pos.value = clampPos(pos.value.x, pos.value.y);
  });
  slotRo.observe(slot);
}

onMounted(() => {
  loadPages();
  redraw();
  readSlotSize();
  loadPos();
  bindSlot();
  window.addEventListener("keydown", onKey);
});

onBeforeUnmount(() => {
  if (statusTimer) clearTimeout(statusTimer);
  if (toastTimer) clearTimeout(toastTimer);
  window.removeEventListener("keydown", onKey);
  unbindDrag();
  unbindNoteDrag();
  slotRo?.disconnect();
  eraseAsk.value = null;
});

defineExpose({ onSnapDone, redraw });
</script>

<template>
  <div ref="markRootEl" class="mark-root" @click.stop>
    <canvas
      ref="canvasEl"
      class="ink-canvas"
      :class="{ live: tool === 'pen' || tool === 'mark' || tool === 'clear', erase: tool === 'clear' }"
      :width="width"
      :height="height"
      :style="{ width: `${width}px`, height: `${height}px` }"
      @pointerdown="onPointerDown"
      @pointermove="onPointerMove"
      @pointerup="onPointerUp"
      @pointercancel="onPointerUp"
      @pointerleave="onCanvasLeave"
    />
    <div
      v-if="tool === 'clear' && eraseCursor"
      class="erase-cursor"
      :style="{
        left: `${(eraseCursor.x / width) * 100}%`,
        top: `${(eraseCursor.y / height) * 100}%`,
        width: `${((ERASER_R * 2) / width) * 100}%`,
      }"
    />
    <div
      v-show="tool === 'text'"
      class="text-hit"
      @pointerdown="onPlaceNoteDown"
      @pointerup="onPlaceNoteUp"
      @pointercancel="onPlaceNoteCancel"
    />
    <div
      v-for="n in notes"
      :key="n.id"
      class="text-box"
      :class="{ editing: editingId === n.id, 'no-hit': tool === 'clear' }"
      :data-note-box="n.id"
      :style="{
        left: `${(n.x / width) * 100}%`,
        top: `${(n.y / height) * 100}%`,
        width: `${(n.w / width) * 100}%`,
      }"
    >
      <button
        class="text-handle"
        type="button"
        aria-label="拖动文字框"
        @pointerdown="onNoteHandleDown($event, n)"
      >
        <span class="text-grip" aria-hidden="true" />
      </button>
      <button
        class="text-del"
        type="button"
        title="删除"
        aria-label="删除文字框"
        @click.stop="removeNote(n.id)"
      >
        ×
      </button>
      <textarea
        :data-note="n.id"
        v-model="n.text"
        rows="2"
        maxlength="240"
        placeholder="输入标注…"
        @focus="editingId = n.id"
        @blur="onNoteBlur(n)"
        @pointerdown.stop
      />
    </div>
    <div v-if="snapToast" class="snap-toast" role="status">{{ snapToast }}</div>
  </div>
  <Teleport defer to="#ppt-mark-dock">
    <div
      ref="chromeEl"
      class="mark-chrome"
      :class="['is-' + tool, { open: wheelOpen, armed: tool !== 'idle', dragging, 'status-up': statusAbove }]"
      :style="{ left: `${pos.x}px`, top: `${pos.y}px` }"
    >
      <div class="mark-ring" aria-hidden="true" />
      <div class="mark-orbit" role="menu" aria-label="课件标注工具">
        <button
          v-for="(t, i) in orbitTools"
          :key="t.id"
          type="button"
          class="mark-item"
          :class="[t.id, { active: tool === t.id }]"
          :style="{ '--a': t.angle + 'deg', '--d': `${40 + i * 28}ms` }"
          :title="t.hint"
          role="menuitem"
          tabindex="-1"
          @click.stop="pick(t.id)"
        >
          <span class="mark-ico" aria-hidden="true">
            <svg v-if="t.id === 'idle'" viewBox="0 0 24 24">
              <path d="M6.2 4.4 17.8 15.2l-5.1.3 3.4 6.5-2.5 1.3-3.4-6.5-3.8 3.6Z" />
            </svg>
            <svg v-else-if="t.id === 'pen'" viewBox="0 0 24 24">
              <path d="M4.2 19.8h3.6L19.5 8.1 15.9 4.5 4.2 16.2Z" />
              <path d="m15.2 5.2 3.6 3.6" />
              <path d="M4.2 19.8 8 16.2" />
            </svg>
            <svg v-else-if="t.id === 'mark'" viewBox="0 0 24 24">
              <path d="M7 16.5 5 21h5l1.2-2.6" />
              <path d="M8.2 14.2 15 4.8c.7-1 2.2-1.1 3.1-.2l1.1 1.1c.9.9.8 2.4-.2 3.1l-9.4 6.8Z" />
              <path d="M6.6 17.6h5.2" />
            </svg>
            <svg v-else-if="t.id === 'text'" viewBox="0 0 24 24">
              <path d="M6 5.8h12" />
              <path d="M12 5.8v12.4" />
              <path d="M8.2 18.2h7.6" />
            </svg>
            <svg v-else-if="t.id === 'clear'" viewBox="0 0 24 24">
              <path d="M5.1 14.4 13 6.5a2 2 0 0 1 2.8 0l1.7 1.7a2 2 0 0 1 0 2.8L9.6 19.1a2 2 0 0 1-2.8 0L5.1 17.4a2 2 0 0 1 0-2.8Z" />
              <path d="M12.2 7.3 16.7 11.8" />
              <path d="M3.8 20.4h9.2" />
            </svg>
            <svg v-else viewBox="0 0 24 24">
              <path d="M4.8 8.2h3.1l1.2-2.1h5.8l1.2 2.1h3.1A1.7 1.7 0 0 1 20.9 10v8.2a1.7 1.7 0 0 1-1.7 1.7H5.5A1.7 1.7 0 0 1 3.8 18.2V10a1.7 1.7 0 0 1 1-1.8Z" />
              <circle cx="12" cy="13.6" r="3.1" />
            </svg>
          </span>
          <span class="mark-lab">{{ t.label }}</span>
        </button>
      </div>
      <button
        class="mark-hub"
        type="button"
        :title="wheelOpen || dragging ? '拖动到顺手的位置' : '打开标注 · 可拖动'"
        :aria-expanded="wheelOpen"
        @pointerdown="onHubDown"
      >
        <span class="mark-ico" aria-hidden="true">
          <svg v-if="tool === 'mark'" viewBox="0 0 24 24">
            <path d="M7 16.5 5 21h5l1.2-2.6" />
            <path d="M8.2 14.2 15 4.8c.7-1 2.2-1.1 3.1-.2l1.1 1.1c.9.9.8 2.4-.2 3.1l-9.4 6.8Z" />
          </svg>
          <svg v-else-if="tool === 'text'" viewBox="0 0 24 24">
            <path d="M6 5.8h12" />
            <path d="M12 5.8v12.4" />
            <path d="M8.2 18.2h7.6" />
          </svg>
          <svg v-else-if="tool === 'clear'" viewBox="0 0 24 24">
            <path d="M5.1 14.4 13 6.5a2 2 0 0 1 2.8 0l1.7 1.7a2 2 0 0 1 0 2.8L9.6 19.1a2 2 0 0 1-2.8 0L5.1 17.4a2 2 0 0 1 0-2.8Z" />
            <path d="M12.2 7.3 16.7 11.8" />
            <path d="M3.8 20.4h9.2" />
          </svg>
          <svg v-else-if="tool === 'pen'" viewBox="0 0 24 24">
            <path d="M4.2 19.8h3.6L19.5 8.1 15.9 4.5 4.2 16.2Z" />
            <path d="m15.2 5.2 3.6 3.6" />
          </svg>
          <svg v-else viewBox="0 0 24 24">
            <path d="M6.2 4.4 17.8 15.2l-5.1.3 3.4 6.5-2.5 1.3-3.4-6.5-3.8 3.6Z" />
          </svg>
        </span>
      </button>
      <p v-if="status" class="mark-status" role="status">{{ status }}</p>
    </div>
  </Teleport>
  <Teleport to="body">
    <div v-if="eraseAsk" class="erase-ask" role="dialog" aria-modal="true" aria-labelledby="erase-ask-title">
      <div class="erase-ask-card">
        <p id="erase-ask-title" class="erase-ask-title">擦掉这条文字标注？</p>
        <p class="erase-ask-preview">{{ eraseAsk.text || "（空标注）" }}</p>
        <div class="erase-ask-actions">
          <button type="button" class="erase-ask-keep" @click="cancelEraseNote">保留</button>
          <button type="button" class="erase-ask-drop" @click="confirmEraseNote">擦掉</button>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.mark-root { position: absolute; inset: 0; pointer-events: none; z-index: 2; }
.ink-canvas {
  position: absolute;
  inset: 0;
  width: 100% !important;
  height: 100% !important;
  pointer-events: none;
  touch-action: none;
}
.ink-canvas.live { pointer-events: auto; cursor: crosshair; }
.ink-canvas.erase { cursor: none; }
.text-hit {
  position: absolute;
  inset: 0;
  z-index: 3;
  pointer-events: auto;
  cursor: text;
}
.text-box {
  position: absolute;
  z-index: 4;
  min-width: 108px;
  pointer-events: auto;
  background: rgb(255 251 235 / .94);
  border: 1px solid rgb(36 84 72 / .28);
  border-radius: 4px;
  box-shadow: 0 6px 16px #0000001f;
  color: #222820;
}
.text-box.editing { border-color: #245448; box-shadow: 0 0 0 2px rgb(36 84 72 / .18); }
.text-box.no-hit { pointer-events: none; }
.text-handle {
  display: grid;
  place-items: center;
  width: 100%;
  height: 18px !important;
  margin: 0;
  padding: 0 !important;
  min-height: 0 !important;
  border: 0;
  border-radius: 3px 3px 0 0 !important;
  background: rgb(36 84 72 / .14) !important;
  color: transparent;
  cursor: grab;
  touch-action: none;
}
.text-grip {
  width: 22px;
  height: 3px;
  border-radius: 99px;
  background: rgb(36 84 72 / .38);
  box-shadow: 0 -4px 0 rgb(36 84 72 / .22), 0 4px 0 rgb(36 84 72 / .22);
}
.text-box.editing .text-handle { cursor: grabbing; }
.text-del {
  position: absolute;
  top: 2px;
  right: 3px;
  width: 18px;
  height: 18px !important;
  margin: 0;
  padding: 0 !important;
  min-height: 0 !important;
  border: 0;
  border-radius: 50% !important;
  background: transparent !important;
  color: #5c6b60 !important;
  font-size: 13px !important;
  font-weight: 600;
  line-height: 1;
  opacity: 0;
}
.text-box:hover .text-del,
.text-box.editing .text-del { opacity: 1; }
.text-box textarea {
  display: block;
  width: 100%;
  min-height: 36px;
  max-height: 88px;
  margin: 0;
  padding: 4px 8px 6px;
  border: 0;
  resize: none;
  background: transparent;
  color: #222820;
  font-family: var(--sans);
  font-size: 13px;
  font-weight: 500;
  line-height: 1.45;
  letter-spacing: 0.01em;
  outline: none;
}

.mark-chrome {
  --hub: 48px;
  --reach: 94px;
  position: absolute;
  width: var(--hub);
  height: var(--hub);
  pointer-events: none;
  z-index: 5;
  filter: drop-shadow(0 10px 22px #00000055);
}
.mark-chrome.dragging { cursor: grabbing; }

.mark-ring {
  position: absolute;
  inset: -70px;
  border-radius: 50%;
  border: 1px solid rgb(237 246 238 / .14);
  background: radial-gradient(circle, rgb(237 246 238 / .07) 0%, transparent 68%);
  opacity: 0;
  transform: scale(.72);
  transition: opacity .22s ease, transform .28s cubic-bezier(.2, .85, .25, 1);
  pointer-events: none;
}
.mark-chrome.open .mark-ring {
  opacity: 1;
  transform: scale(1);
}

.mark-orbit { position: absolute; inset: 0; pointer-events: none; }
.mark-hub,
.mark-item {
  pointer-events: auto;
  display: grid;
  place-items: center;
  margin: 0;
  padding: 0;
  min-height: 0;
  min-width: 0;
  line-height: 1;
  font: inherit;
  color: #edf6ee;
  background: rgb(26 34 28 / .88);
  border: 1px solid rgb(237 246 238 / .22);
  backdrop-filter: blur(10px);
  -webkit-backdrop-filter: blur(10px);
  box-shadow: none;
  user-select: none;
  touch-action: none;
}
.mark-hub {
  position: absolute;
  inset: 0;
  width: var(--hub);
  height: var(--hub);
  border-radius: 50%;
  cursor: grab;
  color: #edf6ee;
  z-index: 2;
  transition: transform .18s ease, background .18s ease, border-color .18s ease;
}
.mark-hub::before {
  content: "";
  position: absolute;
  inset: -10px;
}
.mark-chrome.dragging .mark-hub { cursor: grabbing; transform: scale(1.06); }
.mark-chrome.armed .mark-hub {
  background: #245448;
  border-color: rgb(237 246 238 / .42);
}
.mark-chrome.armed.is-pen .mark-hub { box-shadow: 0 0 0 2px rgb(225 29 72 / .4) inset; }
.mark-chrome.armed.is-mark .mark-hub { box-shadow: 0 0 0 2px rgb(234 179 8 / .5) inset; }
.mark-chrome.armed.is-text .mark-hub { box-shadow: 0 0 0 2px rgb(237 246 238 / .55) inset; }
.mark-chrome.armed.is-clear .mark-hub { box-shadow: 0 0 0 2px rgb(240 185 168 / .7) inset; }

.mark-item {
  position: absolute;
  left: 50%;
  top: 50%;
  width: 44px;
  height: 44px;
  border-radius: 50%;
  cursor: pointer;
  opacity: 0;
  transform: translate(-50%, -50%) scale(.42);
  pointer-events: none;
  transition:
    transform .3s cubic-bezier(.2, .85, .25, 1) var(--d, 0ms),
    opacity .2s ease var(--d, 0ms),
    background .15s ease,
    color .15s ease,
    border-color .15s ease;
}
.mark-chrome.open .mark-item {
  opacity: 1;
  pointer-events: auto;
  transform: translate(-50%, -50%) rotate(var(--a)) translate(var(--reach)) rotate(calc(-1 * var(--a)));
}
.mark-item.idle { color: #edf6ee; }
.mark-item.text { color: #e8f0e4; }
.mark-item.clear { color: #f0b9a8; }
.mark-item.snap { color: #d7e7d9; }
.mark-item.active {
  background: #edf6ee;
  color: #1c453a;
  border-color: transparent;
}

.mark-ico {
  display: grid;
  place-items: center;
  width: 20px;
  height: 20px;
}
.mark-ico svg {
  width: 20px;
  height: 20px;
  fill: none;
  stroke: currentColor;
  stroke-width: 1.7;
  stroke-linecap: round;
  stroke-linejoin: round;
}
.mark-hub .mark-ico,
.mark-hub .mark-ico svg { width: 22px; height: 22px; }

.mark-lab {
  position: absolute;
  left: 50%;
  top: calc(100% + 6px);
  transform: translateX(-50%);
  padding: 2px 7px;
  border-radius: 999px;
  background: rgb(18 24 20 / .86);
  color: #edf6ee;
  font-size: 10px;
  font-weight: 650;
  letter-spacing: .04em;
  white-space: nowrap;
  pointer-events: none;
  opacity: 0;
  z-index: 3;
  transition: opacity .15s ease;
}
.mark-item.active .mark-lab { background: rgb(36 84 72 / .94); }
.mark-item:hover .mark-lab,
.mark-item:focus-visible .mark-lab { opacity: 1; }

.mark-status {
  position: absolute;
  left: 50%;
  top: calc(100% + 10px);
  transform: translateX(-50%);
  margin: 0;
  padding: 5px 10px;
  border-radius: 999px;
  background: rgb(18 24 20 / .88);
  border: 1px solid rgb(237 246 238 / .16);
  color: #edf6ee;
  font-size: .75rem;
  font-weight: 600;
  letter-spacing: .02em;
  white-space: nowrap;
  pointer-events: none;
}
.mark-chrome.status-up .mark-status {
  top: auto;
  bottom: calc(100% + 10px);
}

.snap-toast {
  position: absolute;
  left: 50%;
  top: 16%;
  z-index: 12;
  transform: translateX(-50%);
  margin: 0;
  padding: 10px 18px;
  border-radius: 999px;
  background: rgb(18 24 20 / .9);
  border: 1px solid rgb(237 246 238 / .22);
  color: #edf6ee;
  font-size: 0.9375rem;
  font-weight: 650;
  letter-spacing: 0.02em;
  white-space: nowrap;
  pointer-events: none;
  box-shadow: 0 10px 28px #00000044;
  animation: snap-toast-in 0.28s ease;
}
@keyframes snap-toast-in {
  from {
    opacity: 0;
    transform: translateX(-50%) translateY(-8px);
  }
  to {
    opacity: 1;
    transform: translateX(-50%) translateY(0);
  }
}

.erase-cursor {
  position: absolute;
  z-index: 6;
  aspect-ratio: 1;
  border-radius: 50%;
  border: 1.5px solid rgb(36 84 72 / .5);
  background: rgb(240 185 168 / .28);
  box-shadow: 0 0 0 1px rgb(255 255 255 / .55) inset;
  transform: translate(-50%, -50%);
  pointer-events: none;
}

.erase-ask {
  position: fixed;
  inset: 0;
  z-index: 80;
  display: grid;
  place-items: center;
  background: rgb(18 24 20 / .42);
}
.erase-ask-card {
  width: min(320px, calc(100vw - 32px));
  padding: 18px 18px 14px;
  border-radius: 12px;
  background: #fffef8;
  border: 1px solid rgb(36 84 72 / .2);
  box-shadow: 0 18px 40px #00000038;
  color: #222820;
}
.erase-ask-title {
  margin: 0 0 8px;
  font-size: .95rem;
  font-weight: 700;
}
.erase-ask-preview {
  margin: 0 0 14px;
  max-height: 4.2em;
  overflow: hidden;
  padding: 8px 10px;
  border-radius: 8px;
  background: rgb(36 84 72 / .06);
  color: #3a4540;
  font-size: .8125rem;
  line-height: 1.45;
  white-space: pre-wrap;
  word-break: break-word;
}
.erase-ask-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}
.erase-ask-keep,
.erase-ask-drop {
  min-height: 36px;
  padding: 0 14px;
  border-radius: 8px;
  font: 650 .8125rem var(--sans);
  cursor: pointer;
}
.erase-ask-keep {
  border: 1px solid rgb(36 84 72 / .22);
  background: #fff;
  color: #245448;
}
.erase-ask-drop {
  border: 1px solid transparent;
  background: #245448;
  color: #edf6ee;
}

@media (hover: hover) and (pointer: fine) {
  .mark-hub:hover { background: #2e3a32; }
  .mark-item:hover,
  .mark-item.active:hover {
    background: #edf6ee;
    color: #1c453a;
    border-color: transparent;
  }
  .mark-item:hover .mark-lab { opacity: 1; }
}
</style>
