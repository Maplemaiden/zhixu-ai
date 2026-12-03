<script setup>
import { computed, nextTick, ref, watch } from "vue";
import { api } from "../api";
import { renderRichText } from "../utils/renderRichText";
import { clipForSpeak } from "../utils/speakPlain";
import HintTip from "./HintTip.vue";

const props = defineProps({
  caseItem: { type: Object, default: null },
  cases: { type: Array, default: () => [] },
  caseIndex: { type: Number, default: 0 },
  casesCount: { type: Number, default: 0 },
  methodId: { type: String, default: "expected_value" },
  backendOk: { type: Boolean, default: true },
  partName: { type: String, default: "" },
  /** case = 只对照说明；lab = 只调参验算 */
  mode: { type: String, default: "" },
  canGoLab: { type: Boolean, default: false },
});

const emit = defineEmits(["change-case", "select-case", "speak", "go-lab"]);

const CRITERIA = [
  { id: "optimistic", label: "乐观准则" },
  { id: "pessimistic", label: "悲观准则" },
  { id: "hurwicz", label: "折中准则" },
  { id: "regret", label: "后悔值准则" },
  { id: "laplace", label: "等概率准则" },
];

const MADM_METHODS = [
  { id: "topsis", label: "TOPSIS" },
  { id: "weighted_sum", label: "加权和" },
  { id: "weighted_product", label: "加权积" },
];
const FORMULA_KINDS = new Set(["utility", "ahp", "markov", "dea_ratio", "goal_dev"]);
const UTILITY_METHODS = [
  { id: "distance", label: "距离规则" },
  { id: "substitution", label: "代换规则" },
  { id: "additive", label: "加法规则" },
  { id: "multiply", label: "乘法规则" },
];

const TYPE_LABEL = { benefit: "效益", cost: "成本", interval: "区间" };

const draft = ref(null);
const baselineResult = ref(null);
const currentResult = ref(null);
const caseBrief = ref(null);
const loading = ref(false);
const explainLoading = ref(false);
const error = ref("");
const weightNotice = ref("");
const explainText = ref("");
const explainSources = ref([]);
const resultsEl = ref(null);
const playPhase = ref("open");
const guessPick = ref("");
const flipWon = ref(false);
const storyScreen = ref(1);
const storyQIndex = ref(0);
const storyAnswers = ref({});
const storyReached = ref(1);
const storyFeedback = ref("");
const storyGuessForResult = ref("");
const storyBusy = ref(false);
const storyStepsEl = ref(null);
const STORY_STEPS = [
  { id: 1, label: "看清再拍板" },
  { id: 2, label: "程序讲解" },
];
let computeSeq = 0;
let explainSeq = 0;
let computeInFlight = false;
let flipTimer = 0;

const isCaseMode = computed(() => props.mode === "case" || (!props.mode && !!props.caseItem && !props.caseItem.computeKind));
const isWalkthrough = computed(() => isCaseMode.value);
const isUncertainty = computed(() => !isCaseMode.value && props.caseItem?.computeKind === "uncertainty");
const isExpected = computed(() => !isCaseMode.value && props.caseItem?.computeKind === "expected_value");
const isMadm = computed(() => !isCaseMode.value && props.caseItem?.computeKind === "madm");
const isFormula = computed(() => !isCaseMode.value && FORMULA_KINDS.has(props.caseItem?.computeKind));
const isUtility = computed(() => isFormula.value && props.caseItem?.computeKind === "utility");
const isAhp = computed(() => isFormula.value && props.caseItem?.computeKind === "ahp");
const isMarkov = computed(() => isFormula.value && props.caseItem?.computeKind === "markov");
const isDea = computed(() => isFormula.value && props.caseItem?.computeKind === "dea_ratio");
const isGp = computed(() => isFormula.value && props.caseItem?.computeKind === "goal_dev");
const hasLab = computed(() => !!props.caseItem);
const totalCases = computed(() => props.cases?.length || props.casesCount || 0);
const currentCasePos = computed(() => (totalCases.value ? (props.caseIndex % totalCases.value) + 1 : 0));
const heading = computed(() => {
  if (props.partName) return props.partName;
  return isCaseMode.value ? "案例" : "决策现场";
});
const play = computed(() => (!isCaseMode.value && props.caseItem?.play) || null);
const isPlayLab = computed(() => !!play.value?.guessFirst || !!play.value?.story);
const isStoryLab = computed(() => !!play.value?.story);
const payoffsLocked = computed(() => !!play.value?.lockPayoffs);
const flipSpec = computed(() => play.value?.flip || null);
const inGuess = computed(() => isPlayLab.value && !isStoryLab.value && playPhase.value === "guess");
const inFlip = computed(() => isPlayLab.value && playPhase.value === "flip");
const storyScene = computed(() => play.value?.scene || null);
const storyQuestions = computed(() => play.value?.questions || []);
const storyExplain = computed(() => play.value?.explain || null);
const currentStoryQ = computed(() => storyQuestions.value[storyQIndex.value] || null);
const storyQCount = computed(() => storyQuestions.value.length);
const storyShowParams = computed(() => !!play.value?.showParams);
const showLabEditor = computed(() => {
  if (isCaseMode.value || !draft.value) return false;
  if (!isStoryLab.value) return true;
  return storyScreen.value === 2 && storyShowParams.value;
});
const storyChoices = computed(() => {
  const listed = play.value?.choices;
  if (Array.isArray(listed) && listed.length) return listed;
  const d = draft.value || {};
  return d.alternatives || d.dmu || d.labels || d.goals || [];
});
const storyTableKind = computed(() => {
  if (play.value?.table) return play.value.table;
  if (isMadm.value) return "madm";
  if (isDea.value) return "dea";
  if (isAhp.value) return "ahp";
  if (isMarkov.value) return "markov";
  if (isUtility.value) return "utility";
  if (isGp.value) return "goal";
  return "payoff";
});
const storyTableCaption = computed(() => play.value?.scene?.tableCaption || "情景数据");
function quietTip(s) {
  const t = String(s || "").trim();
  if (!t) return "";
  const guide =
    /凭直觉|下一屏|这一屏先不|已记录你的选择|还可以改参数|数字以计算结果为准|先猜|先看清这件事|先看清眼前/;
  const parts = t
    .split(/(?<=[。；;])/)
    .map((p) => p.replace(/^[，,]\s*/, "").trim())
    .filter(Boolean)
    .filter((p) => !guide.test(p));
  let out = parts.join("").replace(/[，,；;：:]\s*$/g, "").trim();
  if (out && !/[。！？.]$/.test(out)) out += "。";
  return out;
}
const titleTip = computed(() => quietTip(props.caseItem?.intro));
const questionTip = computed(() => quietTip(currentStoryQ.value?.hint));
const meaningsTip = computed(() =>
  (storyScene.value?.meanings || [])
    .map((item) => `${item.label}：${item.text}`)
    .join("\n")
);
const storyGuessNote = computed(
  () => play.value?.guessNote || play.value?.scene?.guessNote || "已记录你的选择。下一屏把计算结果给你看。"
);
const storyMetricLabel = computed(() => {
  if (play.value?.metricLabel) return play.value.metricLabel;
  if (isExpected.value) return "按期望值";
  if (isUncertainty.value) return "按这条准则";
  return "按计算结果";
});
const storyUnitSuffix = computed(() => {
  const u = play.value?.unit;
  if (u == null || u === "") return "";
  return u;
});
const storyScoreTitle = computed(() => play.value?.explain?.scoreTitle || "计算结果");
const storyTargetName = computed(() => {
  if (play.value?.answer) return play.value.answer;
  const res = baselineResult.value;
  if (!res || isAllEqualResult(res)) return "";
  return res.best || "";
});
const storyCurrentAnswer = computed(() => {
  const q = currentStoryQ.value;
  return q ? storyAnswers.value[q.id] || "" : "";
});
const storyHighlight = computed(() => currentStoryQ.value?.highlight);
const storyEvSource = computed(() => (inFlip.value ? currentResult.value : baselineResult.value));
const storyEvLines = computed(() => {
  const d = draft.value;
  const src = storyEvSource.value;
  const exp = src?.expectations;
  if (!d?.alternatives || !exp) return [];
  return d.alternatives.map((name, i) => {
    const parts = (d.states || []).map((_, j) => `${payoffTerm(d.payoffs?.[i]?.[j])}×${d.probs?.[j]}`);
    return {
      name,
      formula: parts.join(" + "),
      value: exp[name],
      best: !isAllEqualResult(src) && name === src?.best,
    };
  });
});
const storyScoreLines = computed(() => {
  if (isExpected.value && storyEvLines.value.length) return storyEvLines.value;
  const src = storyEvSource.value;
  const map = src?.scores || src?.expectations;
  if (!map || typeof map !== "object") return [];
  const names = storyChoices.value.length ? storyChoices.value : Object.keys(map);
  const target = play.value?.answer || src?.best;
  return names
    .filter((name) => map[name] != null)
    .map((name) => ({
      name,
      formula: "",
      value: map[name],
      best: !isAllEqualResult(src) && name === target,
    }));
});
const guessHit = computed(() => {
  if (!guessPick.value || !baselineResult.value) return false;
  if (play.value?.answer) return guessPick.value === play.value.answer;
  return !isAllEqualResult(baselineResult.value) && baselineResult.value.best === guessPick.value;
});
const flipHit = computed(() => {
  const target = flipSpec.value?.toBest;
  if (!target || !currentResult.value) return false;
  return !isAllEqualResult(currentResult.value) && currentResult.value.best === target;
});
const flipTied = computed(() => inFlip.value && isAllEqualResult(currentResult.value));
const flipWonHint = computed(() => {
  if (flipSpec.value?.wonHint) return flipSpec.value.wonHint;
  const to = flipSpec.value?.toBest;
  return to ? `翻到了「${to}」。还可以继续拖。` : "翻到了。还可以继续拖。";
});
const flipTiedHint = computed(() => flipSpec.value?.tiedHint || "打平了。再往目标方向调一点。");
const flipMissHint = computed(() => flipSpec.value?.missHint || "还没翻。继续拖，观察最优何时跳。");
function flipOvershootText(best) {
  const raw = flipSpec.value?.overshootHint;
  if (raw) return String(raw).replace("{best}", best);
  const to = flipSpec.value?.toBest || "目标方案";
  return `过了，现在是「${best}」。往回拖一点，会先经过${to}。`;
}

function signedNum(v) {
  const n = Number(v);
  if (!Number.isFinite(n)) return String(v ?? "");
  if (n > 0) return `+${n}`;
  return String(n).replace("-", "−");
}

function payoffTerm(v) {
  const n = Number(v);
  if (!Number.isFinite(n)) return String(v ?? "");
  if (n < 0) return `(${String(n).replace("-", "−")})`;
  return String(n);
}

function storyColHot(j) {
  const h = storyHighlight.value;
  if (h === "all" || h == null) return h === "all";
  return Number(h) === j;
}

function storyColDim(j) {
  const h = storyHighlight.value;
  if (h === "all" || h == null) return false;
  return Number(h) !== j;
}

function payloadAsPanel(c) {
  if (c?.panel) return c.panel;
  const p = c?.payload;
  if (!p) return "";
  const lines = ["### 情景数据", ""];
  if (p.alternatives && p.states && p.payoffs) {
    const head = ["方案", ...p.states];
    if (p.probs?.length) lines.push(`状态概率：${p.states.map((s, i) => `${s} ${p.probs[i]}`).join("，")}`, "");
    lines.push(`| ${head.join(" | ")} |`, `| ${head.map(() => "---").join(" | ")} |`);
    p.alternatives.forEach((name, i) => {
      const row = [name, ...(p.payoffs[i] || []).map((v) => String(v))];
      lines.push(`| ${row.join(" | ")} |`);
    });
    if (p.criterion) lines.push("", `准则：${p.criterion}`);
    return lines.join("\n");
  }
  if (p.alternatives && p.attributes && p.matrix) {
    const head = ["方案", ...p.attributes];
    lines.push(`| ${head.join(" | ")} |`, `| ${head.map(() => "---").join(" | ")} |`);
    p.alternatives.forEach((name, i) => {
      const row = [name, ...(p.matrix[i] || []).map((v) => String(v))];
      lines.push(`| ${row.join(" | ")} |`);
    });
    if (p.weights?.length) {
      lines.push("", `默认权重：${p.attributes.map((a, i) => `${a} ${p.weights[i]}`).join("，")}`);
    }
    if (p.method) lines.push(`默认方法：${p.method}`);
    return lines.join("\n");
  }
  return "";
}
const probRangeOk = computed(() => {
  if (!draft.value?.probs?.length) return false;
  return draft.value.probs.every((p) => {
    const n = Number(p);
    return p !== "" && p != null && Number.isFinite(n) && n >= 0 && n <= 1;
  });
});
const probSum = computed(() => {
  if (!draft.value?.probs) return 0;
  return draft.value.probs.reduce((s, p) => {
    const n = Number(p);
    return s + (Number.isFinite(n) ? n : 0);
  }, 0);
});
const probOk = computed(() => probRangeOk.value && Math.abs(probSum.value - 1) <= 1e-6);
const weightRangeOk = computed(() => {
  if (!draft.value?.weights?.length) return false;
  return draft.value.weights.every((w) => {
    const n = Number(w);
    return w !== "" && w != null && Number.isFinite(n) && n >= 0 && n <= 1;
  });
});
const weightSum = computed(() => {
  if (!draft.value?.weights) return 0;
  return draft.value.weights.reduce((s, w) => {
    const n = Number(w);
    return s + (Number.isFinite(n) ? n : 0);
  }, 0);
});
const weightAllZero = computed(() => weightRangeOk.value && weightSum.value <= 1e-12);
const weightOk = computed(() => weightRangeOk.value && !weightAllZero.value && Math.abs(weightSum.value - 1) <= 1e-6);
const matrixOk = computed(() => {
  if (isMadm.value) {
    const rows = draft.value?.matrix;
    if (!Array.isArray(rows) || !rows.length) return false;
    return rows.every(
      (row) =>
        Array.isArray(row) &&
        row.length > 0 &&
        row.every((v) => v !== "" && v != null && Number.isFinite(Number(v)))
    );
  }
  if (isExpected.value || isUncertainty.value) {
    const rows = draft.value?.payoffs;
    if (!Array.isArray(rows) || !rows.length) return false;
    return rows.every(
      (row) =>
        Array.isArray(row) &&
        row.length > 0 &&
        row.every((v) => v !== "" && v != null && Number.isFinite(Number(v)))
    );
  }
  if (isAhp.value) {
    const rows = draft.value?.matrix;
    return (
      Array.isArray(rows) &&
      rows.length > 0 &&
      rows.every((row) => Array.isArray(row) && row.every((v) => Number.isFinite(Number(v)) && Number(v) > 0))
    );
  }
  if (isMarkov.value) {
    const rows = draft.value?.transition;
    const start = draft.value?.start;
    const rowsOk =
      Array.isArray(rows) &&
      rows.every((row) => Array.isArray(row) && row.every((v) => Number.isFinite(Number(v)) && Number(v) >= 0));
    const startOk = Array.isArray(start) && start.every((v) => Number.isFinite(Number(v)) && Number(v) >= 0);
    return rowsOk && startOk;
  }
  if (isDea.value) {
    const x = draft.value?.inputs;
    const y = draft.value?.outputs;
    return (
      Array.isArray(x) &&
      Array.isArray(y) &&
      x.length === y.length &&
      x.every((v) => Number.isFinite(Number(v)) && Number(v) > 0) &&
      y.every((v) => Number.isFinite(Number(v)) && Number(v) >= 0)
    );
  }
  if (isGp.value) {
    const lists = [draft.value?.achieved, draft.value?.targets, draft.value?.w_minus, draft.value?.w_plus];
    return lists.every((arr) => Array.isArray(arr) && arr.every((v) => v !== "" && Number.isFinite(Number(v))));
  }
  if (isUtility.value) {
    const u = draft.value?.u;
    return Array.isArray(u) && u.every((v) => Number.isFinite(Number(v)) && Number(v) >= 0 && Number(v) <= 1);
  }
  return true;
});
const alphaOk = computed(() => {
  if (!isUncertainty.value || draft.value?.criterion !== "hurwicz") return true;
  const a = draft.value?.alpha;
  if (a === "" || a == null) return false;
  const n = Number(a);
  return Number.isFinite(n) && n >= 0 && n <= 1;
});
const canCompute = computed(() => {
  if (loading.value) return false;
  if (!matrixOk.value) return false;
  if (isExpected.value && !probOk.value) return false;
  if (isMadm.value && !weightOk.value) return false;
  if (!alphaOk.value) return false;
  return true;
});
function isAllEqualResult(res) {
  if (!res) return false;
  if (res.all_equal === true) return true;
  const map = res.scores || res.expectations;
  if (!map || typeof map !== "object") return false;
  const vals = Object.values(map).map(Number).filter(Number.isFinite);
  if (vals.length <= 1) return false;
  return Math.max(...vals) - Math.min(...vals) <= 1e-12;
}
const baselineAllEqual = computed(() => isAllEqualResult(baselineResult.value));
const currentAllEqual = computed(() => isAllEqualResult(currentResult.value));
const changedBest = computed(() => {
  if (!baselineResult.value || !currentResult.value) return false;
  if (baselineAllEqual.value || currentAllEqual.value) return false;
  return baselineResult.value.best !== currentResult.value.best;
});
const changedRanking = computed(() => {
  if (!baselineResult.value?.ranking || !currentResult.value?.ranking) return false;
  if (baselineAllEqual.value || currentAllEqual.value) return false;
  return baselineResult.value.ranking.join(">") !== currentResult.value.ranking.join(">");
});

function clonePayload(p) {
  return JSON.parse(JSON.stringify(p || {}));
}

function fillCaseBrief(c = props.caseItem) {
  if (!c) {
    caseBrief.value = null;
    return;
  }
  caseBrief.value = {
    title: c.title,
    panel: payloadAsPanel(c),
    takeaway: c.takeaway || "",
  };
}

function resetDraftFromCase() {
  computeSeq += 1;
  explainSeq += 1;
  computeInFlight = false;
  loading.value = false;
  explainLoading.value = false;
  const c = props.caseItem;
  baselineResult.value = null;
  currentResult.value = null;
  caseBrief.value = null;
  explainText.value = "";
  explainSources.value = [];
  error.value = "";
  weightNotice.value = "";
  guessPick.value = "";
  flipWon.value = false;
  storyScreen.value = 1;
  storyQIndex.value = 0;
  storyAnswers.value = {};
  storyReached.value = 1;
  storyFeedback.value = "";
  storyGuessForResult.value = "";
  storyBusy.value = false;
  playPhase.value = c?.play?.guessFirst || c?.play?.story ? "guess" : "open";
  if (flipTimer) {
    clearTimeout(flipTimer);
    flipTimer = 0;
  }
  if (!c) {
    draft.value = null;
    return;
  }
  const walkthrough = props.mode === "case" || (!props.mode && !c.computeKind);
  if (walkthrough) {
    fillCaseBrief(c);
    draft.value = null;
    return;
  }
  if (c.computeKind && c.payload) {
    const nextDraft = clonePayload(c.payload);
    if (c.computeKind === "uncertainty" && nextDraft.alpha == null) {
      nextDraft.alpha = 0.6;
    }
    draft.value = nextDraft;
  } else {
    draft.value = null;
  }
}

function scrollResultsIntoView() {
  nextTick(() => {
    const el = resultsEl.value;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    const outOfView = rect.top < 16 || rect.top > window.innerHeight - 140;
    if (outOfView) {
      el.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }
  });
}

async function runCompute(asBaseline = false, { scrollToResult = false, silent = false } = {}) {
  const c = props.caseItem;
  if (!c?.computeKind || !draft.value) return;
  if (!asBaseline && !silent && (computeInFlight || loading.value)) return;
  const mySeq = ++computeSeq;
  computeInFlight = true;
  if (!silent) loading.value = true;
  error.value = "";
  try {
    const payload = clonePayload(draft.value);
    if (Array.isArray(payload.matrix)) {
      payload.matrix = payload.matrix.map((row) => row.map((v) => Number(v)));
    }
    if (Array.isArray(payload.payoffs)) {
      payload.payoffs = payload.payoffs.map((row) => row.map((v) => Number(v)));
    }
    if (Array.isArray(payload.weights)) {
      payload.weights = payload.weights.map((v) => Number(v));
    }
    if (Array.isArray(payload.probs)) {
      payload.probs = payload.probs.map((v) => Number(v));
    }
    if (FORMULA_KINDS.has(c.computeKind)) {
      if (Array.isArray(payload.transition)) {
        payload.transition = payload.transition.map((row) => row.map((v) => Number(v)));
      }
      if (Array.isArray(payload.u)) payload.u = payload.u.map((v) => Number(v));
      if (Array.isArray(payload.start)) payload.start = payload.start.map((v) => Number(v));
      if (Array.isArray(payload.inputs)) payload.inputs = payload.inputs.map((v) => Number(v));
      if (Array.isArray(payload.outputs)) payload.outputs = payload.outputs.map((v) => Number(v));
      if (Array.isArray(payload.achieved)) payload.achieved = payload.achieved.map((v) => Number(v));
      if (Array.isArray(payload.targets)) payload.targets = payload.targets.map((v) => Number(v));
      if (Array.isArray(payload.w_minus)) payload.w_minus = payload.w_minus.map((v) => Number(v));
      if (Array.isArray(payload.w_plus)) payload.w_plus = payload.w_plus.map((v) => Number(v));
      if (payload.steps != null) payload.steps = Number(payload.steps);
      if (payload.gamma != null) payload.gamma = Number(payload.gamma);
    }
    const res =
      c.computeKind === "uncertainty"
        ? await api.computeUncertainty(payload)
        : c.computeKind === "madm"
          ? await api.computeMadm(payload)
          : FORMULA_KINDS.has(c.computeKind)
            ? await api.computeFormula({ ...payload, kind: c.computeKind })
            : await api.computeEV(payload);
    if (mySeq !== computeSeq) return;
    const prevBest = baselineResult.value?.best;
    if (asBaseline || !baselineResult.value) {
      baselineResult.value = res;
      currentResult.value = res;
    } else {
      currentResult.value = res;
    }
    if (scrollToResult) scrollResultsIntoView();
    const resAllEqual = isAllEqualResult(res);
    const bestChanged = !asBaseline && !resAllEqual && prevBest && prevBest !== res.best;
    if (!silent) {
      emit("speak", [
        ...(res.speak_lines || []),
        asBaseline
          ? isMadm.value
            ? "这是当前权重与方法下的基准结果。你可以改权重或换方法，看排序会不会变。"
            : "这是当前参数下的基准结果。你可以改概率或收益，再点计算看最优方案会不会变。"
          : resAllEqual
            ? "当前各方案得分完全相同，无差异，无法排定唯一最优方案。"
            : bestChanged
              ? `调整后最优方案变为「${res.best}」。`
              : `调整后最优方案仍是「${res.best}」。`,
      ]);
    }
    if (inFlip.value && flipHit.value && !flipWon.value) {
      flipWon.value = true;
      emit("speak", [
        `翻了。最优从「${flipSpec.value.fromBest}」变成「${res.best}」。`,
        "这就是灵敏度：概率再低一点，原来的最优就站不住。",
      ]);
    }
  } catch (e) {
    if (mySeq !== computeSeq) return;
    error.value = e.message || String(e);
  } finally {
    if (mySeq === computeSeq) {
      computeInFlight = false;
      loading.value = false;
    }
  }
}

async function onCompute(opts = { scrollToResult: true }) {
  if (!canCompute.value || computeInFlight || loading.value) return;
  if (!baselineResult.value) await runCompute(true, opts);
  else await runCompute(false, opts);
}

function resetToOriginal() {
  const c = props.caseItem;
  const keepStoryExplain = isStoryLab.value && storyScreen.value === 2;
  const keepPhase = (isPlayLab.value && playPhase.value !== "guess") || keepStoryExplain;
  const keptGuess = guessPick.value;
  const keptPhase = playPhase.value;
  const keptStory = {
    screen: storyScreen.value,
    q: storyQIndex.value,
    answers: { ...storyAnswers.value },
    reached: storyReached.value,
    feedback: storyFeedback.value,
  };
  resetDraftFromCase();
  if (keepPhase) {
    guessPick.value = keptGuess;
    playPhase.value = keptPhase === "flip" ? "flip" : "revealed";
    flipWon.value = false;
  }
  if (keepStoryExplain) {
    storyScreen.value = keptStory.screen;
    storyQIndex.value = keptStory.q;
    storyAnswers.value = keptStory.answers;
    storyReached.value = keptStory.reached;
    storyFeedback.value = keptStory.feedback;
    storyGuessForResult.value = keptGuess;
  }
  if (isCaseMode.value || !c?.computeKind) return;
  if ((c.play?.guessFirst || c.play?.story) && playPhase.value === "guess") return;
  runCompute(keepPhase ? false : true, { silent: keepPhase });
}

function restoreStoryPayload() {
  const c = props.caseItem;
  if (!c?.payload) return;
  draft.value = clonePayload(c.payload);
  baselineResult.value = null;
  currentResult.value = null;
  flipWon.value = false;
  playPhase.value = "guess";
}

function scrollStoryIntoView() {
  nextTick(() => {
    storyStepsEl.value?.scrollIntoView({ behavior: "smooth", block: "start" });
  });
}

function leaveStoryExplain() {
  if (props.caseItem?.payload) {
    draft.value = clonePayload(props.caseItem.payload);
  }
  flipWon.value = false;
  currentResult.value = baselineResult.value;
  playPhase.value = "guess";
}

function goStoryScreen(n) {
  if (n < 1 || n > 2) return;
  if (n > storyReached.value) return;
  if (n === 2) {
    enterStoryExplain();
    return;
  }
  if (storyScreen.value === 2) leaveStoryExplain();
  storyScreen.value = 1;
  playPhase.value = "guess";
  scrollStoryIntoView();
  const q = currentStoryQ.value;
  emit("speak", [
    ...(storyScene.value?.speak || []),
    q?.speak || q?.prompt || "",
  ].filter(Boolean));
}

function pickStoryChoice(name) {
  const q = currentStoryQ.value;
  if (!q || storyScreen.value !== 1) return;
  storyAnswers.value = { ...storyAnswers.value, [q.id]: name };
  if (q.isGuess) {
    if (name !== storyGuessForResult.value) restoreStoryPayload();
    guessPick.value = name;
    storyFeedback.value = storyGuessNote.value;
    emit("speak", {
      clips: ["G05"],
      lines: [`你选了${name}。`, storyGuessNote.value].filter(Boolean),
    });
    return;
  }
  const hit = q.answer === name;
  storyFeedback.value = hit ? q.explainHit || "" : q.explainMiss || "";
  emit("speak", {
    clips: ["G05", hit ? "G06" : "G07"],
    lines: [storyFeedback.value].filter(Boolean),
  });
}

function prevStoryQ() {
  if (storyQIndex.value <= 0) {
    goStoryScreen(1);
    return;
  }
  storyQIndex.value -= 1;
  scrollStoryIntoView();
  const q = currentStoryQ.value;
  const prev = q ? storyAnswers.value[q.id] : "";
  if (q && !q.isGuess && prev) {
    storyFeedback.value = prev === q.answer ? q.explainHit || "" : q.explainMiss || "";
  } else if (q?.isGuess && prev) {
    storyFeedback.value = storyGuessNote.value;
  } else {
    storyFeedback.value = "";
  }
  emit("speak", [q?.speak || q?.prompt || ""].filter(Boolean));
}

function nextStoryQ() {
  const q = currentStoryQ.value;
  if (!q || !storyCurrentAnswer.value) return;
  if (storyQIndex.value < storyQuestions.value.length - 1) {
    storyQIndex.value += 1;
    scrollStoryIntoView();
    const nq = currentStoryQ.value;
    const existing = nq ? storyAnswers.value[nq.id] : "";
    if (nq && existing) {
      storyFeedback.value = nq.isGuess
        ? storyGuessNote.value
        : existing === nq.answer
          ? nq.explainHit || ""
          : nq.explainMiss || "";
    } else {
      storyFeedback.value = "";
    }
    emit("speak", [nq?.speak || nq?.prompt || ""].filter(Boolean));
    return;
  }
  enterStoryExplain();
}

async function enterStoryExplain() {
  if (storyBusy.value) return;
  if (!guessPick.value) {
    const gq = storyQuestions.value.find((q) => q.isGuess);
    if (gq && storyAnswers.value[gq.id]) guessPick.value = storyAnswers.value[gq.id];
  }
  if (!guessPick.value) return;
  storyScreen.value = 2;
  storyReached.value = 2;
  scrollStoryIntoView();
  const needCompute = !baselineResult.value || storyGuessForResult.value !== guessPick.value;
  if (needCompute) {
    storyBusy.value = true;
    try {
      if (props.caseItem?.payload) draft.value = clonePayload(props.caseItem.payload);
      await runCompute(true, { scrollToResult: false, silent: true });
      storyGuessForResult.value = guessPick.value;
    } finally {
      storyBusy.value = false;
    }
  }
  playPhase.value = "revealed";
  const res = baselineResult.value;
  const hit = !isAllEqualResult(res) && res?.best === guessPick.value;
  const exp = storyExplain.value;
  emit("speak", {
    clips: [hit ? "G06" : "G07"],
    lines: [hit ? exp?.speakHit : exp?.speakMiss, exp?.lead].filter(Boolean),
  });
}

function restartStory() {
  resetDraftFromCase();
  scrollStoryIntoView();
  emit("speak", storyScene.value?.speak || ["回到第一屏，重新看情景。"]);
}

async function pickGuess(name) {
  if (!inGuess.value || loading.value || !canCompute.value) return;
  guessPick.value = name;
  await runCompute(true, { scrollToResult: true, silent: true });
  playPhase.value = "revealed";
  const res = baselineResult.value;
  const best = res?.best || "";
  const tied = isAllEqualResult(res);
  const hit = !tied && best === name;
  const feedbackClip = tied ? "G09" : hit ? "G06" : "G07";
  emit("speak", {
    clips: ["G05", feedbackClip],
    lines: [
      tied
        ? `你选了${name}。各方案得分一样，分不出唯一最优。`
        : hit
          ? `你选对了。按计算结果也是${best}。`
          : `你选了${name}。按计算结果是${best}。`,
      flipSpec.value
        ? `接下来只拖「${draft.value?.states?.[flipSpec.value.stateIndex] || "销路好"}」的概率，看最优会不会翻成${flipSpec.value.toBest}。`
        : "",
    ].filter(Boolean),
  });
}

function startFlip() {
  if (!flipSpec.value || playPhase.value === "guess") return;
  playPhase.value = "flip";
  flipWon.value = false;
  emit("speak", [flipSpec.value.hint]);
}

function setFlipProb(raw) {
  if (!inFlip.value || !draft.value?.probs?.length) return;
  const idx = Number(flipSpec.value?.stateIndex) || 0;
  const n = Math.max(0, Math.min(1, Number(raw)));
  if (!Number.isFinite(n)) return;
  const p = Number(n.toFixed(2));
  const next = draft.value.probs.map(() => 0);
  next[idx] = p;
  if (next.length === 2) {
    next[1 - idx] = Number((1 - p).toFixed(2));
    const drift = Number((1 - next[0] - next[1]).toFixed(2));
    next[1 - idx] = Number((next[1 - idx] + drift).toFixed(2));
  }
  draft.value.probs = next;
  if (flipTimer) clearTimeout(flipTimer);
  flipTimer = setTimeout(() => {
    onCompute({ scrollToResult: false, silent: true });
  }, 80);
}

function normalizeUnitVector(arr) {
  const n = arr.length;
  if (!n) return [];
  const clean = arr.map((v) => {
    const num = Number(v);
    return Number.isFinite(num) && num > 0 ? num : 0;
  });
  const sum = clean.reduce((s, v) => s + v, 0);
  const raw = sum > 0 ? clean.map((v) => v / sum) : clean.map(() => 1 / n);
  const rounded = raw.map((v) => Number(v.toFixed(4)));
  const drift = Number((1 - rounded.reduce((s, v) => s + v, 0)).toFixed(4));
  let fixIdx = rounded.length - 1;
  for (let i = rounded.length - 1; i >= 0; i--) {
    if (rounded[i] + drift >= 0) {
      fixIdx = i;
      break;
    }
  }
  rounded[fixIdx] = Number((rounded[fixIdx] + drift).toFixed(4));
  return rounded;
}

function normalizeProbs() {
  if (!draft.value?.probs?.length) return;
  draft.value.probs = normalizeUnitVector(draft.value.probs);
}

function normalizeWeights() {
  if (!draft.value?.weights?.length) return;
  const wasAllZero = weightAllZero.value;
  draft.value.weights = normalizeUnitVector(draft.value.weights);
  weightNotice.value = wasAllZero ? "权重不能全为 0，已自动平均分配。" : "";
}

function setWeightFromSlider(j, raw) {
  if (!draft.value?.weights) return;
  weightNotice.value = "";
  const rawNum = Math.max(0, Math.min(1, Number(raw)));
  if (!Number.isFinite(rawNum)) return;
  // 滑条拖动按 0.01 吸附，其余权重按比例联动到 4 位小数；滑条 step=0.0001 与数值框严格一致
  const n = Number((Math.round(rawNum * 100) / 100).toFixed(4));
  const prev = draft.value.weights.map((w) => {
    const num = Number(w);
    return Number.isFinite(num) && num > 0 ? num : 0;
  });
  const k = prev.length;
  if (k === 1) {
    draft.value.weights = [1];
    return;
  }
  const leftover = 1 - n;
  const restIdx = prev.map((_, i) => i).filter((i) => i !== j);
  const restSum = restIdx.reduce((s, i) => s + prev[i], 0);
  const next = prev.slice();
  next[j] = n;
  if (restSum <= 1e-12) {
    const share = leftover / restIdx.length;
    restIdx.forEach((i) => {
      next[i] = share;
    });
  } else {
    restIdx.forEach((i) => {
      next[i] = (prev[i] / restSum) * leftover;
    });
  }
  const rounded = next.map((w) => Number(w.toFixed(4)));
  const drift = Number((1 - rounded.reduce((s, w) => s + w, 0)).toFixed(4));
  let fixAt = restIdx[restIdx.length - 1];
  for (let idx = restIdx.length - 1; idx >= 0; idx--) {
    const candidate = restIdx[idx];
    const nextVal = rounded[candidate] + drift;
    if (nextVal >= 0 && nextVal <= 1) {
      fixAt = candidate;
      break;
    }
  }
  rounded[fixAt] = Number(Math.max(0, Math.min(1, rounded[fixAt] + drift)).toFixed(4));
  draft.value.weights = rounded;
}

function setWeightNumber(j, raw) {
  if (!draft.value?.weights) return;
  weightNotice.value = "";
  const trimmed = String(raw ?? "").trim();
  if (trimmed === "") {
    draft.value.weights[j] = "";
    return;
  }
  const n = Number(trimmed);
  if (!Number.isFinite(n)) {
    draft.value.weights[j] = "";
    return;
  }
  draft.value.weights[j] = n;
}

function onMadmParamChange() {
  if (!isMadm.value || !canCompute.value || computeInFlight || loading.value) return;
  onCompute({ scrollToResult: false });
}

function isCellInvalid(v) {
  return v === "" || v == null || !Number.isFinite(Number(v));
}

function setMatrixCell(i, j, raw) {
  if (!draft.value?.matrix?.[i]) return;
  const trimmed = String(raw ?? "").trim();
  if (trimmed === "") {
    draft.value.matrix[i][j] = "";
    return;
  }
  const n = Number(trimmed);
  draft.value.matrix[i][j] = Number.isFinite(n) ? n : "";
}

function setPayoff(i, j, raw) {
  if (!draft.value?.payoffs?.[i]) return;
  const trimmed = String(raw ?? "").trim();
  if (trimmed === "") {
    draft.value.payoffs[i][j] = "";
    return;
  }
  const n = Number(trimmed);
  draft.value.payoffs[i][j] = Number.isFinite(n) ? n : "";
}

function setProb(j, raw) {
  if (!draft.value?.probs) return;
  const trimmed = String(raw ?? "").trim();
  if (trimmed === "") {
    draft.value.probs[j] = "";
    return;
  }
  const n = Number(trimmed);
  draft.value.probs[j] = Number.isFinite(n) ? n : "";
}

function parseNum(raw) {
  const trimmed = String(raw ?? "").trim();
  if (trimmed === "") return "";
  const n = Number(trimmed);
  return Number.isFinite(n) ? n : "";
}

function setListItem(key, i, raw) {
  if (!draft.value?.[key]) return;
  draft.value[key][i] = parseNum(raw);
}

function setAhpCell(i, j, raw) {
  if (!draft.value?.matrix?.[i]) return;
  const n = parseNum(raw);
  draft.value.matrix[i][j] = n;
  if (i !== j && n !== "" && Number(n) > 0 && draft.value.matrix[j]) {
    draft.value.matrix[j][i] = Math.round((1 / Number(n)) * 10000) / 10000;
  }
}

function setTransition(i, j, raw) {
  if (!draft.value?.transition?.[i]) return;
  draft.value.transition[i][j] = parseNum(raw);
}

function onCriterionChange() {
  if (draft.value?.criterion === "hurwicz" && (draft.value.alpha === "" || draft.value.alpha == null)) {
    draft.value.alpha = 0.6;
  }
}


function resultSummary(res, label) {
  if (!res) return `${label}：暂无`;
  const lines = [
    isAllEqualResult(res)
      ? `${label}：各方案无差异（取值均为 ${res.best_value}）`
      : `${label}：最优方案「${res.best}」，取值 ${res.best_value}`,
  ];
  if (res.expectations) {
    lines.push(
      "各方案期望：" +
        Object.entries(res.expectations)
          .map(([k, v]) => `${k}=${v}`)
          .join("，")
    );
  }
  if (res.scores) {
    lines.push(
      "各方案得分：" +
        Object.entries(res.scores)
          .map(([k, v]) => `${k}=${v}`)
          .join("，")
    );
  }
  if (res.criterion_name) lines.push(`准则：${res.criterion_name}`);
  if (res.method_name) lines.push(`方法：${res.method_name}`);
  if (res.ranking?.length) {
    lines.push("排序：" + res.ranking.join(isAllEqualResult(res) ? " = " : " ≻ "));
  }
  return lines.join("。");
}

async function explainChange() {
  if (!currentResult.value || explainLoading.value) return;
  const mySeq = ++explainSeq;
  explainLoading.value = true;
  explainText.value = "";
  explainSources.value = [];
  error.value = "";
  try {
    const before = resultSummary(baselineResult.value, "调整前");
    const after = resultSummary(currentResult.value, "调整后");
    const q = [
      "请根据程序验算结果，解释调整前后最优方案为什么变化（或不变化）。",
      "数字必须以下方程序结果为准，禁止重新口算或改写数值。",
      before,
      after,
      props.caseItem?.title ? `案例：${props.caseItem.title}` : "",
    ]
      .filter(Boolean)
      .join("\n");
    const res = await api.ask(q, props.methodId, {
      section: 1,
      sectionLabel: heading.value,
    });
    if (mySeq !== explainSeq) return;
    explainText.value = res.answer || "暂时没有生成解释。";
    explainSources.value = res.sources || [];
    emit("speak", [clipForSpeak(explainText.value, 360)]);
  } catch (e) {
    if (mySeq !== explainSeq) return;
    error.value = e.message || String(e);
  } finally {
    if (mySeq === explainSeq) explainLoading.value = false;
  }
}

watch(
  () => props.caseItem?.id,
  () => {
    resetDraftFromCase();
    if (
      !isCaseMode.value &&
      props.caseItem?.computeKind &&
      !props.caseItem?.play?.guessFirst &&
      !props.caseItem?.play?.story
    ) {
      runCompute(true);
    }
  },
  { immediate: true }
);
</script>

<template>
  <div class="case-lab">
    <h2>{{ heading }}</h2>

    <div v-if="!hasLab" class="lab-empty">
      <p>本讲暂无案例。</p>
    </div>

    <template v-else>
      <div class="lab-case-head">
        <div>
          <div class="case-title-row">
            <span v-if="totalCases > 1" class="case-pos-tag">{{ currentCasePos }} / {{ totalCases }}</span>
            <div class="case-title">
              {{ caseItem.title }}
              <HintTip :text="titleTip" />
            </div>
          </div>
        </div>
        <button
          v-if="totalCases > 1"
          class="btn btn-small btn-soft"
          type="button"
          @click="emit('change-case')"
        >
          换个情境
        </button>
      </div>

      <div v-if="cases.length > 1" class="case-switcher" role="tablist" aria-label="本讲情境切换">
        <button
          v-for="(c, idx) in cases"
          :key="c.id"
          type="button"
          role="tab"
          class="case-pill"
          :class="{ active: idx === caseIndex % cases.length, walkthrough: isCaseMode || !c.computeKind }"
          :aria-selected="idx === caseIndex % cases.length"
          @click="emit('select-case', idx)"
        >
          <span v-if="!mode" class="case-pill-tag">{{ c.computeKind ? "实验" : "对照" }}</span>
          <span class="case-pill-name">{{ c.title.replace(/^[^·]+·\s*/, "") }}</span>
        </button>
      </div>

      <!-- walkthrough：进页即展开 -->
      <template v-if="isWalkthrough">
        <div v-if="caseBrief" class="concept-box" style="margin-top: 4px">
          <p v-if="caseBrief.takeaway">要点：<b>{{ caseBrief.takeaway }}</b></p>
          <div class="panel-md" v-html="renderRichText(caseBrief.panel, { math: true })" />
        </div>
        <div v-if="canGoLab" class="lab-actions">
          <button class="linkish" type="button" @click="emit('go-lab', caseItem?.id)">
            去决策现场 →
          </button>
        </div>
      </template>

      <!-- 两屏：情景拍板 → 程序讲解 -->
      <template v-else-if="isStoryLab && draft">
        <nav ref="storyStepsEl" class="story-steps" aria-label="实验进度">
          <button
            v-for="step in STORY_STEPS"
            :key="step.id"
            type="button"
            class="story-step"
            :class="{
              current: storyScreen === step.id,
              done: storyReached > step.id,
              locked: step.id > storyReached,
            }"
            :disabled="step.id > storyReached"
            :aria-current="storyScreen === step.id ? 'step' : undefined"
            @click="goStoryScreen(step.id)"
          >
            <span class="story-step-num">{{ step.id }}</span>
            <span>{{ step.label }}</span>
          </button>
        </nav>

        <section v-if="storyScreen === 1" class="story-screen" aria-label="看清再拍板">
          <p class="story-setting">{{ storyScene?.setting }}</p>
          <div class="lab-sub">
            {{ storyTableCaption }}
            <HintTip :text="meaningsTip" />
          </div>
          <table v-if="storyTableKind === 'payoff'" class="lab-table story-table">
            <thead>
              <tr>
                <th>方案</th>
                <th
                  v-for="(s, j) in draft.states"
                  :key="'sh-' + j"
                  :class="{ hot: storyColHot(j), dim: storyColDim(j) }"
                >
                  {{ s }}
                  <span v-if="draft.probs?.[j] != null" class="tiny">{{ draft.probs[j] }}</span>
                </th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="(alt, i) in draft.alternatives"
                :key="'sa-' + i"
                :class="{ picked: storyCurrentAnswer === alt }"
              >
                <th>{{ alt }}</th>
                <td
                  v-for="(cell, j) in draft.payoffs[i]"
                  :key="'sc-' + i + '-' + j"
                  :class="{
                    hot: storyColHot(j),
                    dim: storyColDim(j),
                    neg: Number(cell) < 0,
                    pos: Number(cell) > 0,
                  }"
                >
                  {{ signedNum(cell) }}
                </td>
              </tr>
            </tbody>
          </table>
          <table v-else-if="storyTableKind === 'madm'" class="lab-table story-table">
            <thead>
              <tr>
                <th>方案</th>
                <th v-for="(attr, j) in draft.attributes" :key="'mh-' + j">
                  {{ attr }}
                  <span class="tiny">{{ TYPE_LABEL[draft.types[j]] || draft.types[j] }} · {{ draft.weights[j] }}</span>
                </th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="(alt, i) in draft.alternatives"
                :key="'ma-' + i"
                :class="{ picked: storyCurrentAnswer === alt }"
              >
                <th>{{ alt }}</th>
                <td v-for="(cell, j) in draft.matrix[i]" :key="'mc-' + i + '-' + j">{{ cell }}</td>
              </tr>
            </tbody>
          </table>
          <table v-else-if="storyTableKind === 'dea'" class="lab-table story-table">
            <thead>
              <tr>
                <th>单元</th>
                <th>投入</th>
                <th>产出</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="(name, i) in draft.dmu"
                :key="'d-' + i"
                :class="{ picked: storyCurrentAnswer === name }"
              >
                <th>{{ name }}</th>
                <td>{{ draft.inputs[i] }}</td>
                <td>{{ draft.outputs[i] }}</td>
              </tr>
            </tbody>
          </table>
          <table v-else-if="storyTableKind === 'ahp'" class="lab-table story-table">
            <thead>
              <tr>
                <th></th>
                <th v-for="name in draft.labels" :key="'ah-' + name">{{ name }}</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="(name, i) in draft.labels"
                :key="'ar-' + i"
                :class="{ picked: storyCurrentAnswer === name }"
              >
                <th>{{ name }}</th>
                <td v-for="(cell, j) in draft.matrix[i]" :key="'ac-' + i + '-' + j">{{ cell }}</td>
              </tr>
            </tbody>
          </table>
          <template v-else-if="storyTableKind === 'markov'">
            <table class="lab-table story-table">
              <thead>
                <tr>
                  <th>从 \\ 到</th>
                  <th v-for="name in draft.labels" :key="'mh2-' + name">{{ name }}</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(name, i) in draft.labels" :key="'mr-' + i">
                  <th>{{ name }}</th>
                  <td v-for="(cell, j) in draft.transition[i]" :key="'mc2-' + i + '-' + j">{{ cell }}</td>
                </tr>
              </tbody>
            </table>
            <p class="tiny" style="margin: 8px 0 0">
              起点：{{ (draft.labels || []).map((name, i) => `${name} ${draft.start[i]}`).join("，") }}；步数 {{ draft.steps }}
            </p>
          </template>
          <table v-else-if="storyTableKind === 'utility'" class="lab-table story-table">
            <thead>
              <tr>
                <th>准则</th>
                <th>效用</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="(name, i) in draft.labels"
                :key="'u-' + i"
                :class="{ picked: storyCurrentAnswer === name }"
              >
                <th>{{ name }}</th>
                <td>{{ draft.u[i] }}</td>
              </tr>
            </tbody>
          </table>
          <table v-else-if="storyTableKind === 'goal'" class="lab-table story-table">
            <thead>
              <tr>
                <th>目标</th>
                <th>完成</th>
                <th>期望</th>
                <th>未达权重</th>
                <th>超出权重</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="(name, i) in draft.goals"
                :key="'g-' + i"
                :class="{ picked: storyCurrentAnswer === name }"
              >
                <th>{{ name }}</th>
                <td>{{ draft.achieved[i] }}</td>
                <td>{{ draft.targets[i] }}</td>
                <td>{{ draft.w_minus[i] }}</td>
                <td>{{ draft.w_plus[i] }}</td>
              </tr>
            </tbody>
          </table>
          <p v-if="storyQCount > 1" class="tiny story-q-pos">第 {{ storyQIndex + 1 }} / {{ storyQCount }} 问</p>
          <div class="story-q">
            <h3>
              {{ currentStoryQ?.prompt }}
              <HintTip :text="questionTip" />
            </h3>
            <div class="guess-row" role="group" :aria-label="currentStoryQ?.prompt || '选择方案'">
              <button
                v-for="name in storyChoices"
                :key="'sq-' + name"
                class="guess-btn"
                :class="{ selected: storyCurrentAnswer === name }"
                type="button"
                @click="pickStoryChoice(name)"
              >
                <span class="guess-radio" aria-hidden="true" />
                <span class="guess-label">{{ name }}</span>
              </button>
            </div>
            <p
              v-if="storyFeedback && !currentStoryQ?.isGuess"
              class="story-feedback"
              :class="{
                hit: currentStoryQ?.answer && storyCurrentAnswer === currentStoryQ.answer,
                miss: currentStoryQ?.answer && storyCurrentAnswer && storyCurrentAnswer !== currentStoryQ.answer,
              }"
            >
              {{ storyFeedback }}
            </p>
          </div>
          <div class="lab-actions">
            <button
              v-if="storyQCount > 1 && storyQIndex > 0"
              class="btn"
              type="button"
              @click="prevStoryQ"
            >
              上一问
            </button>
            <button
              class="btn btn-primary"
              type="button"
              :disabled="!storyCurrentAnswer || loading || storyBusy"
              @click="nextStoryQ"
            >
              {{
                loading || storyBusy
                  ? "计算中…"
                  : storyQIndex < storyQCount - 1
                    ? "下一问"
                    : "去看程序怎么算"
              }}
            </button>
          </div>
        </section>

        <section v-else class="story-screen" aria-label="程序讲解">
          <div
            class="guess-verdict"
            :class="!baselineResult ? '' : guessHit ? 'hit' : 'miss'"
          >
            你选了「{{ guessPick || "—" }}」。
            <template v-if="baselineResult">
              {{ storyMetricLabel }}是「{{ play.answer ? storyTargetName : baselineAllEqual ? "无差异" : baselineResult.best }}」
              <template v-if="!play.answer && baselineResult.best_value != null">
                （{{ baselineResult.best_value }}{{ storyUnitSuffix ? " " + storyUnitSuffix : "" }}）
              </template>
              。{{ guessHit ? "选对了。" : "不一样。" }}
            </template>
            <template v-else>{{ storyBusy ? "正在算。" : "还没算出结果。" }}</template>
          </div>
          <div v-if="!baselineResult && !storyBusy" class="lab-actions">
            <button class="btn btn-primary" type="button" @click="enterStoryExplain">再算一次</button>
          </div>
          <p v-if="storyExplain?.lead" class="story-lead">{{ storyExplain.lead }}</p>
          <ul v-if="storyExplain?.points?.length" class="story-points">
            <li v-for="(pt, i) in storyExplain.points" :key="'sp-' + i">{{ pt }}</li>
          </ul>
          <div v-if="storyShowParams" class="lab-actions" style="margin: 0 0 12px">
            <button class="btn" type="button" @click="restartStory">重来一遍</button>
          </div>
          <template v-if="!storyShowParams">
          <div v-if="storyScoreLines.length" class="story-ev">
            <div class="lab-sub">{{ storyScoreTitle }}</div>
            <div v-for="line in storyScoreLines" :key="'evl-' + line.name" class="story-ev-line" :class="{ best: line.best }">
              <span class="story-ev-name">{{ line.name }}</span>
              <span v-if="line.formula" class="story-ev-formula">{{ line.formula }}</span>
              <span class="story-ev-val">= {{ line.value }}</span>
            </div>
          </div>

          <div v-if="flipSpec" class="story-flip">
            <div class="lab-sub">如果 0.7 没那么准</div>
            <template v-if="!inFlip">
              <p class="tiny">损益表锁死。只改「销路好」的概率，看最优会不会从{{ flipSpec.fromBest }}翻成{{ flipSpec.toBest }}。</p>
              <button class="btn btn-soft" type="button" @click="startFlip">拖概率，看方案翻转</button>
            </template>
            <template v-else>
              <div class="flip-prob">
                <div class="weight-head">
                  <span>{{ draft.states[flipSpec.stateIndex] }}</span>
                  <span class="tiny">{{ Number(draft.probs[flipSpec.stateIndex]).toFixed(2) }}</span>
                </div>
                <input
                  class="weight-range"
                  type="range"
                  min="0"
                  max="1"
                  step="0.01"
                  :value="Number(draft.probs[flipSpec.stateIndex]) || 0"
                  @input="setFlipProb($event.target.value)"
                />
                <p class="tiny lab-note" style="margin: 6px 0 0">
                  {{ draft.states[1 - flipSpec.stateIndex] }} 自动为
                  {{ Number(draft.probs[1 - flipSpec.stateIndex]).toFixed(2) }}（两者之和为 1）
                </p>
              </div>
              <div class="compare-row" style="margin-top: 10px">
                <div class="compare-card">
                  <span class="compare-label">教材概率</span>
                  <strong>{{ baselineAllEqual ? "无差异" : baselineResult?.best || "—" }}</strong>
                  <span class="tiny">{{ baselineResult?.best_value }}</span>
                </div>
                <div class="compare-card" :class="{ changed: flipHit }">
                  <span class="compare-label">当前概率</span>
                  <strong>{{ currentAllEqual ? "无差异" : currentResult?.best || "—" }}</strong>
                  <span class="tiny">{{ currentResult?.best_value }}</span>
                </div>
              </div>
              <p v-if="flipWon" class="change-tip">{{ flipWonHint }}</p>
              <p v-else-if="flipTied" class="change-tip">{{ flipTiedHint }}</p>
              <p
                v-else-if="currentResult?.best && currentResult.best !== flipSpec.fromBest && currentResult.best !== flipSpec.toBest"
                class="change-tip"
              >
                {{ flipOvershootText(currentResult.best) }}
              </p>
              <p v-else class="change-tip muted">{{ flipMissHint }}</p>
            </template>
          </div>

          <div v-if="currentResult" class="concept-box" style="margin-top: 14px">
            <h4>验算明细</h4>
            <div class="panel-md" v-html="renderRichText(currentResult.panel_markdown, { math: true })" />
          </div>
          <div class="lab-actions" style="margin-top: 12px">
            <button
              class="btn btn-soft"
              type="button"
              :disabled="!currentResult || explainLoading || !backendOk"
              @click="explainChange"
            >
              {{ explainLoading ? "解释生成中…" : "知知解释这次变化" }}
            </button>
            <button class="btn" type="button" :disabled="loading" @click="resetToOriginal">恢复教材概率</button>
            <button class="btn" type="button" @click="restartStory">重来一遍</button>
          </div>
          <div v-if="explainText" class="concept-box explain-box">
            <h4>知知解释</h4>
            <div class="panel-md" v-html="renderRichText(explainText, { math: true })" />
            <div v-if="explainSources.length" class="tiny" style="margin-top: 8px">
              来源：
              <span v-for="(s, i) in explainSources" :key="i">
                {{ s.source }}{{ s.title ? " · " + s.title : "" }}{{ i < explainSources.length - 1 ? "；" : "" }}
              </span>
            </div>
          </div>
          </template>
        </section>
      </template>

      <!-- editable solver lab：普通实验，或两屏讲解后的调参 -->
      <template v-if="showLabEditor">
        <div class="lab-grid">
          <div class="lab-params">
            <div class="lab-block">
              <div class="lab-block-title">参数</div>

              <template v-if="isMadm">
                <div class="field-row">
                  <label>排序方法</label>
                  <select v-model="draft.method" @change="onMadmParamChange">
                    <option v-for="m in MADM_METHODS" :key="m.id" :value="m.id">{{ m.label }}</option>
                  </select>
                </div>
                <p class="tiny lab-note">
                  加权和可完全补偿；加权积不可代偿；TOPSIS 同时看离正、负理想解的距离。
                </p>

                <div class="lab-sub">属性权重</div>
                <div
                  v-for="(attr, j) in draft.attributes"
                  :key="'w-' + j"
                  class="weight-row"
                >
                  <div class="weight-head">
                    <span>{{ attr }}</span>
                    <span class="tiny">{{ TYPE_LABEL[draft.types[j]] || draft.types[j] }}</span>
                  </div>
                  <input
                    class="weight-range"
                    type="range"
                    min="0"
                    max="1"
                    step="0.0001"
                    :value="Number.isFinite(Number(draft.weights[j])) && draft.weights[j] !== '' ? Number(draft.weights[j]) : 0"
                    @input="setWeightFromSlider(j, $event.target.value)"
                    @change="onMadmParamChange"
                  />
                  <input
                    class="weight-num"
                    :class="{ 'cell-invalid': isCellInvalid(draft.weights[j]) || Number(draft.weights[j]) < 0 || Number(draft.weights[j]) > 1 }"
                    :value="draft.weights[j]"
                    type="number"
                    min="0"
                    max="1"
                    step="0.01"
                    @input="setWeightNumber(j, $event.target.value)"
                    @change="setWeightNumber(j, $event.target.value); onMadmParamChange()"
                  />
                </div>
                <div class="prob-meta" :class="{ bad: !weightOk }">
                  <span v-if="weightAllZero">权重不能全为 0（当前和 = 0.0000），请调整或点归一化平均分配</span>
                  <span v-else-if="!weightRangeOk">各属性权重须在 0～1 之间且不能留空</span>
                  <span v-else>权重和 = {{ weightSum.toFixed(4) }}</span>
                  <button v-if="!weightOk" class="linkish" type="button" @click="normalizeWeights">归一化</button>
                </div>
                <p v-if="weightNotice" class="change-tip" style="margin: 4px 0 8px">{{ weightNotice }}</p>
                <p
                  v-if="draft.types.includes('interval') && draft.interval"
                  class="tiny lab-note"
                >
                  区间型按教案最优区间变换：
                  <span v-for="(b, name) in draft.interval" :key="name">
                    {{ name }} 最优 [{{ b.best_low }}, {{ b.best_high }}]，容忍 [{{ b.tol_low }}, {{ b.tol_high }}]
                  </span>
                </p>

                <div class="lab-sub">决策矩阵</div>
                <div class="decision-matrix-scroll" role="region" aria-label="决策矩阵" tabindex="0">
                <table class="lab-table">
                  <thead>
                    <tr>
                      <th>方案</th>
                      <th v-for="(attr, j) in draft.attributes" :key="'mh-' + j">{{ attr }}</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr v-for="(alt, i) in draft.alternatives" :key="'ma-' + i">
                      <th>{{ alt }}</th>
                      <td v-for="(cell, j) in draft.matrix[i]" :key="'mc-' + i + '-' + j">
                        <input
                          :class="{ 'cell-invalid': isCellInvalid(cell) }"
                          :value="cell"
                          type="number"
                          step="any"
                          @input="setMatrixCell(i, j, $event.target.value)"
                          @change="setMatrixCell(i, j, $event.target.value)"
                        />
                      </td>
                    </tr>
                  </tbody>
                </table>
                </div>
                <div v-if="!matrixOk" class="prob-meta bad">请填完整决策矩阵，不能留空。</div>
              </template>

              <template v-else-if="isFormula">
                <template v-if="isUtility">
                  <div class="field-row">
                    <label>并合规则</label>
                    <select v-model="draft.method">
                      <option v-for="m in UTILITY_METHODS" :key="m.id" :value="m.id">{{ m.label }}</option>
                    </select>
                  </div>
                  <p class="tiny lab-note">
                    距离 $1-\sqrt{\frac1n\sum(1-u_i)^2}$；代换 $1-\prod(1-u_i)$；加法 $\sum\rho_i u_i$；乘法 $\prod u_i^{\rho_i}$。
                  </p>
                  <div v-for="(name, i) in draft.labels" :key="'u-' + i" class="weight-row">
                    <div class="weight-head"><span>{{ name }}</span><span class="tiny">$u$</span></div>
                    <input class="weight-range" type="range" min="0" max="1" step="0.01" :value="Number(draft.u[i]) || 0" @input="setListItem('u', i, $event.target.value)" />
                    <input class="weight-num" type="number" min="0" max="1" step="0.05" :value="draft.u[i]" @input="setListItem('u', i, $event.target.value)" />
                  </div>
                  <template v-if="draft.method === 'additive' || draft.method === 'multiply'">
                    <div class="lab-sub">权重 $\rho$（和为 1）</div>
                    <div v-for="(name, i) in draft.labels" :key="'uw-' + i" class="weight-row">
                      <div class="weight-head"><span>{{ name }}</span></div>
                      <input class="weight-range" type="range" min="0" max="1" step="0.01" :value="Number(draft.weights[i]) || 0" @input="setListItem('weights', i, $event.target.value)" />
                      <input class="weight-num" type="number" min="0" max="1" step="0.05" :value="draft.weights[i]" @input="setListItem('weights', i, $event.target.value)" />
                    </div>
                  </template>
                </template>

                <template v-else-if="isAhp">
                  <p class="tiny lab-note">改上三角标度，下三角自动取倒数。对角线为 1。$w_i$ 用方根法，$CR=CI/RI$。</p>
                  <table class="lab-table">
                    <thead>
                      <tr>
                        <th></th>
                        <th v-for="name in draft.labels" :key="'ah-' + name">{{ name }}</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr v-for="(name, i) in draft.labels" :key="'ar-' + i">
                        <th>{{ name }}</th>
                        <td v-for="(_, j) in draft.labels" :key="'ac-' + i + '-' + j">
                          <input
                            :disabled="i === j"
                            :value="draft.matrix[i][j]"
                            type="number"
                            min="0.01"
                            step="any"
                            @input="setAhpCell(i, j, $event.target.value)"
                          />
                        </td>
                      </tr>
                    </tbody>
                  </table>
                </template>

                <template v-else-if="isMarkov">
                  <div class="field-row">
                    <label>步数 $k$</label>
                    <input v-model.number="draft.steps" type="number" min="1" max="20" step="1" />
                  </div>
                  <p class="tiny lab-note">$S^{(k)}=S^{(0)}P^{k}$。转移矩阵每一行的和须为 1。</p>
                  <div class="lab-sub">初始分布 $S^{(0)}$</div>
                  <table class="lab-table">
                    <thead>
                      <tr>
                        <th v-for="name in draft.labels" :key="'ms-' + name">{{ name }}</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr>
                        <td v-for="(_, j) in draft.start" :key="'st-' + j">
                          <input :value="draft.start[j]" type="number" min="0" max="1" step="0.05" @input="setListItem('start', j, $event.target.value)" />
                        </td>
                      </tr>
                    </tbody>
                  </table>
                  <div class="lab-sub">转移矩阵 $P$</div>
                  <table class="lab-table">
                    <thead>
                      <tr>
                        <th>从 \\ 到</th>
                        <th v-for="name in draft.labels" :key="'mh2-' + name">{{ name }}</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr v-for="(name, i) in draft.labels" :key="'mr-' + i">
                        <th>{{ name }}</th>
                        <td v-for="(_, j) in draft.labels" :key="'mc2-' + i + '-' + j">
                          <input :value="draft.transition[i][j]" type="number" min="0" max="1" step="0.05" @input="setTransition(i, j, $event.target.value)" />
                        </td>
                      </tr>
                    </tbody>
                  </table>
                </template>

                <template v-else-if="isDea">
                  <p class="tiny lab-note">$e_i=(y_i/x_i)/\max_j(y_j/x_j)$。只适用于单投入单产出。</p>
                  <table class="lab-table">
                    <thead>
                      <tr>
                        <th>单元</th>
                        <th>投入 $x$</th>
                        <th>产出 $y$</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr v-for="(name, i) in draft.dmu" :key="'d-' + i">
                        <th>{{ name }}</th>
                        <td><input :value="draft.inputs[i]" type="number" min="0.01" step="any" @input="setListItem('inputs', i, $event.target.value)" /></td>
                        <td><input :value="draft.outputs[i]" type="number" min="0" step="any" @input="setListItem('outputs', i, $event.target.value)" /></td>
                      </tr>
                    </tbody>
                  </table>
                </template>

                <template v-else-if="isGp">
                  <p class="tiny lab-note">$f_k+d_k^--d_k^+=e_k$，$Z=\sum(w_k^-d_k^-+w_k^+d_k^+)$，Z 越小越好。</p>
                  <table class="lab-table">
                    <thead>
                      <tr>
                        <th>目标</th>
                        <th>完成 $f$</th>
                        <th>期望 $e$</th>
                        <th>$w^-$</th>
                        <th>$w^+$</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr v-for="(name, i) in draft.goals" :key="'g-' + i">
                        <th>{{ name }}</th>
                        <td><input :value="draft.achieved[i]" type="number" step="any" @input="setListItem('achieved', i, $event.target.value)" /></td>
                        <td><input :value="draft.targets[i]" type="number" step="any" @input="setListItem('targets', i, $event.target.value)" /></td>
                        <td><input :value="draft.w_minus[i]" type="number" min="0" step="any" @input="setListItem('w_minus', i, $event.target.value)" /></td>
                        <td><input :value="draft.w_plus[i]" type="number" min="0" step="any" @input="setListItem('w_plus', i, $event.target.value)" /></td>
                      </tr>
                    </tbody>
                  </table>
                </template>
              </template>

              <template v-else>
                <div v-if="isUncertainty" class="field-row">
                  <label>决策准则</label>
                  <select v-model="draft.criterion" @change="onCriterionChange">
                    <option v-for="c in CRITERIA" :key="c.id" :value="c.id">{{ c.label }}</option>
                  </select>
                </div>
                <div v-if="isUncertainty && draft.criterion === 'hurwicz'" class="field-row">
                  <label>折中系数 α</label>
                  <input v-model.number="draft.alpha" type="number" min="0" max="1" step="0.05" placeholder="0～1，如 0.6" />
                </div>
                <div v-if="isUncertainty && draft.criterion === 'hurwicz' && !alphaOk" class="prob-meta bad" style="margin: -4px 0 8px">
                  请输入 0～1 之间的折中系数 α
                  <button class="linkish" type="button" @click="draft.alpha = 0.6">设为默认 0.6</button>
                </div>

                <div v-if="isExpected" class="prob-table-wrap">
                  <div class="lab-sub">自然状态概率</div>
                  <div v-if="inFlip && flipSpec" class="flip-prob">
                    <div class="weight-head">
                      <span>{{ draft.states[flipSpec.stateIndex] }}</span>
                      <span class="tiny">{{ Number(draft.probs[flipSpec.stateIndex]).toFixed(2) }}</span>
                    </div>
                    <input
                      class="weight-range"
                      type="range"
                      min="0"
                      max="1"
                      step="0.01"
                      :value="Number(draft.probs[flipSpec.stateIndex]) || 0"
                      @input="setFlipProb($event.target.value)"
                    />
                    <p class="tiny lab-note" style="margin: 6px 0 0">
                      {{ draft.states[1 - flipSpec.stateIndex] }} 自动为
                      {{ Number(draft.probs[1 - flipSpec.stateIndex]).toFixed(2) }}（两者之和为 1）
                    </p>
                  </div>
                  <table v-else class="lab-table">
                    <thead>
                      <tr>
                        <th v-for="(s, j) in draft.states" :key="'s-' + j">{{ s }}</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr>
                        <td v-for="(p, j) in draft.probs" :key="'p-' + j">
                          <input
                            :disabled="inGuess || inFlip"
                            :class="{ 'cell-invalid': isCellInvalid(p) || Number(p) < 0 || Number(p) > 1 }"
                            :value="p"
                            type="number"
                            min="0"
                            max="1"
                            step="0.05"
                            @input="setProb(j, $event.target.value)"
                            @change="setProb(j, $event.target.value)"
                          />
                        </td>
                      </tr>
                    </tbody>
                  </table>
                  <div v-if="!inFlip" class="prob-meta" :class="{ bad: !probOk }">
                    <span v-if="!probRangeOk">各状态概率须在 0～1 之间（当前和 = {{ probSum.toFixed(4) }}）</span>
                    <span v-else>概率和 = {{ probSum.toFixed(4) }}</span>
                    <button v-if="!probOk && !inGuess" class="linkish" type="button" @click="normalizeProbs">归一化</button>
                  </div>
                </div>

                <div class="lab-sub">收益表</div>
                <table class="lab-table">
                  <thead>
                    <tr>
                      <th>方案</th>
                      <th v-for="(s, j) in draft.states" :key="'h-' + j">{{ s }}</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr v-for="(alt, i) in draft.alternatives" :key="'a-' + i">
                      <th>{{ alt }}</th>
                      <td v-for="(cell, j) in draft.payoffs[i]" :key="'c-' + i + '-' + j">
                        <input
                          :disabled="inGuess || inFlip"
                          :class="{ 'cell-invalid': isCellInvalid(cell) }"
                          :value="cell"
                          type="number"
                          step="1"
                          @input="setPayoff(i, j, $event.target.value)"
                          @change="setPayoff(i, j, $event.target.value)"
                        />
                      </td>
                    </tr>
                  </tbody>
                </table>
                <div v-if="!matrixOk" class="prob-meta bad">请填完整收益表，不能留空。</div>
              </template>

              <div v-if="inGuess" class="guess-block">
                <div class="lab-sub">你认为最优方案是？</div>
                <div class="guess-row" role="group" aria-label="你认为最优方案是？">
                  <button
                    v-for="name in draft.alternatives"
                    :key="'g-' + name"
                    class="guess-btn"
                    :class="{ selected: guessPick === name }"
                    type="button"
                    :disabled="loading || !canCompute"
                    @click="pickGuess(name)"
                  >
                    <span class="guess-radio" aria-hidden="true" />
                    <span class="guess-label">{{ name }}</span>
                  </button>
                </div>
              </div>
              <div v-else-if="isPlayLab && flipSpec && playPhase === 'revealed'" class="lab-actions">
                <button class="btn btn-primary" type="button" @click="startFlip">
                  下一步：拖概率，翻成{{ flipSpec.toBest }}
                </button>
              </div>
              <div v-else class="lab-actions">
                <button
                  v-if="!inFlip"
                  class="btn btn-primary"
                  type="button"
                  :disabled="!canCompute"
                  @click="onCompute()"
                >
                  {{ loading ? "计算中…" : "计算" }}
                </button>
                <button class="btn" type="button" :disabled="loading" @click="resetToOriginal">
                  恢复原参数
                </button>
              </div>
            </div>
          </div>

          <div ref="resultsEl" class="lab-results">
            <div class="lab-block">
              <div class="lab-block-title">结果对照</div>
              <div v-if="inGuess" class="play-wait">
                <p>结果还没算出来。</p>
                <p class="tiny">先在左侧点一个方案，再看和计算结果是否一致。</p>
              </div>
              <template v-else>
              <div v-if="guessPick && !isStoryLab" class="guess-verdict" :class="guessHit ? 'hit' : 'miss'">
                你选了「{{ guessPick }}」。
                <template v-if="baselineResult">
                  计算结果是「{{ baselineAllEqual ? "无差异" : baselineResult.best }}」。
                  {{ guessHit ? "选对了。" : "不一样。" }}
                </template>
              </div>
              <div v-if="!isPlayLab && !baselineResult && !currentResult" class="tiny">点「计算」查看程序结果。</div>
              <div v-else-if="!isPlayLab || inFlip" class="compare-row">
                <div class="compare-card">
                  <span class="compare-label">{{ inFlip ? "教材概率" : "调整前" }}</span>
                  <strong>{{ baselineAllEqual ? "无差异" : baselineResult?.best || "—" }}</strong>
                  <span class="tiny">
                    {{
                      baselineResult
                        ? baselineAllEqual
                          ? `各方案均为 ${baselineResult.best_value}`
                          : baselineResult.best_value
                        : ""
                    }}
                  </span>
                </div>
                <div class="compare-card" :class="{ changed: changedBest || flipHit }">
                  <span class="compare-label">{{ inFlip ? "当前概率" : "调整后" }}</span>
                  <strong>{{ currentAllEqual ? "无差异" : currentResult?.best || "—" }}</strong>
                  <span class="tiny">
                    {{
                      currentResult
                        ? currentAllEqual
                          ? `各方案均为 ${currentResult.best_value}`
                          : currentResult.best_value
                        : ""
                    }}
                  </span>
                </div>
              </div>
              <p v-if="inFlip && flipWon" class="change-tip">{{ flipWonHint }}</p>
              <p v-else-if="inFlip && flipTied" class="change-tip">{{ flipTiedHint }}</p>
              <p
                v-else-if="inFlip && currentResult?.best && currentResult.best !== flipSpec.fromBest && currentResult.best !== flipSpec.toBest"
                class="change-tip"
              >
                {{ flipOvershootText(currentResult.best) }}
              </p>
              <p v-else-if="inFlip" class="change-tip muted">{{ flipMissHint }}</p>
              <p v-else-if="currentAllEqual" class="change-tip bad-tip">各方案无差异，无法排序或确定唯一最优。</p>
              <p v-else-if="changedBest" class="change-tip">最优方案已变化，可让知知解释原因。</p>
              <p v-else-if="changedRanking" class="change-tip">排序已变化（最优方案保持不变）。</p>
              <p v-else-if="currentResult && baselineResult && !isPlayLab" class="change-tip muted">最优方案未变，可继续改参数试试。</p>
              <div v-if="currentResult?.expectations" class="ev-strip">
                <span
                  v-for="(val, name) in currentResult.expectations"
                  :key="'ev-' + name"
                  class="ev-chip"
                  :class="{ best: !currentAllEqual && name === currentResult.best }"
                >
                  {{ name }} {{ val }}
                </span>
              </div>
              </template>
              <ul v-if="!inGuess && currentAllEqual && currentResult?.ranking?.length" class="rank-list rank-tied">
                <li v-for="name in currentResult.ranking" :key="'rt-' + name">
                  {{ name }}
                  <span v-if="currentResult.scores?.[name] != null" class="tiny">
                    {{ currentResult.scores[name] }}（并列）
                  </span>
                </li>
              </ul>
              <ol v-else-if="!inGuess && currentResult?.ranking?.length" class="rank-list">
                <li v-for="name in currentResult.ranking" :key="'r-' + name">
                  {{ name }}
                  <span v-if="currentResult.scores?.[name] != null" class="tiny">
                    {{ currentResult.scores[name] }}
                  </span>
                </li>
              </ol>

              <div v-if="!inGuess && currentResult" class="concept-box" style="margin-top: 12px">
                <h4>验算明细</h4>
                <div
                  class="panel-md"
                  v-html="renderRichText(currentResult.panel_markdown, { math: true })"
                />
              </div>

              <div v-if="!inGuess" class="lab-actions" style="margin-top: 12px">
                <button
                  class="btn btn-soft"
                  type="button"
                  :disabled="!currentResult || explainLoading || !backendOk"
                  @click="explainChange"
                >
                  {{ explainLoading ? "解释生成中…" : "知知解释这次变化" }}
                </button>
              </div>
              <div v-if="explainText" class="concept-box explain-box">
                <h4>知知解释</h4>
                <div class="panel-md" v-html="renderRichText(explainText, { math: true })" />
                <div v-if="explainSources.length" class="tiny" style="margin-top: 8px">
                  来源：
                  <span v-for="(s, i) in explainSources" :key="i">
                    {{ s.source }}{{ s.title ? " · " + s.title : "" }}{{ i < explainSources.length - 1 ? "；" : "" }}
                  </span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </template>
    </template>

    <p class="err" v-if="error">{{ error }}</p>
  </div>
</template>

<style scoped>
.case-lab h2 {
  margin: 0 0 8px;
  font-size: 22px;
}
.lab-empty {
  padding: 18px;
  border: 1px dashed #e4e6f0;
  border-radius: 14px;
  background: #fafbff;
  color: var(--text);
}
.lab-case-head {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  align-items: flex-start;
  margin-bottom: 14px;
}
.case-title-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}
.case-pos-tag {
  font-size: 11px;
  font-weight: 700;
  color: var(--muted);
}
.case-title {
  display: inline-flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 2px;
  font-weight: 800;
  font-size: 15px;
  color: var(--ink);
}
.case-switcher {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 14px;
}
.case-pill {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 5px 10px;
  border: 1px solid #e4e6f2;
  border-radius: 999px;
  background: #fff;
  color: #4f5670;
  font-size: 12px;
  cursor: pointer;
}
.case-pill:hover {
  border-color: #cfc8f5;
  background: #f8f7ff;
}
.case-pill.active {
  border-color: var(--primary);
  background: #f0edff;
  color: #3f35a6;
  font-weight: 700;
}
.case-pill-tag {
  font-size: 10px;
  font-weight: 750;
  padding: 1px 5px;
  border-radius: 6px;
  background: #eef0f8;
  color: #555e7a;
}
.case-pill.active .case-pill-tag {
  background: #dfd9ff;
  color: #4236b3;
}
.lab-note {
  margin: 0 0 12px;
}
.weight-row {
  display: grid;
  grid-template-columns: minmax(72px, 0.9fr) minmax(88px, 1.4fr) 72px;
  gap: 8px;
  align-items: center;
  margin-bottom: 8px;
}
.weight-head {
  display: flex;
  flex-direction: column;
  gap: 1px;
  font-size: 12px;
  font-weight: 750;
  color: #4f5670;
}
.weight-range {
  width: 100%;
  min-width: 80px;
  accent-color: var(--primary);
}
.weight-num {
  width: 100%;
  border: 1px solid #e2e4ef;
  border-radius: 8px;
  padding: 6px 8px;
  font: inherit;
  font-size: 12px;
  text-align: center;
}
.cell-invalid {
  outline: 1.5px solid #c95b45;
  background: #fff5f3 !important;
  border-radius: 6px;
}
.change-tip.bad-tip {
  color: var(--bad);
}
.rank-list.rank-tied {
  list-style: disc;
}
.rank-list {
  margin: 10px 0 0;
  padding-left: 18px;
  font-size: 13px;
  color: #3f4660;
  line-height: 1.7;
}
.lab-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.05fr) minmax(0, 0.95fr);
  gap: 14px;
}
.lab-block {
  border: 1px solid #e6e8f1;
  border-radius: 16px;
  background: #fbfcff;
  padding: 14px;
}
.lab-block-title {
  font-size: 13px;
  font-weight: 800;
  color: #3f4660;
  margin-bottom: 12px;
}
.lab-sub {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 2px;
  font-size: 12px;
  font-weight: 750;
  color: #686f84;
  margin: 10px 0 8px;
}
.field-row {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 10px;
}
.field-row label {
  font-size: 12px;
  font-weight: 700;
  color: #5b6280;
  min-width: 72px;
}
.field-row select,
.field-row input {
  flex: 1;
  border: 1px solid #e2e4ef;
  border-radius: 10px;
  padding: 8px 10px;
  background: #fff;
  font: inherit;
  font-size: 13px;
}
.lab-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
  background: #fff;
  border-radius: 12px;
  overflow: hidden;
}
.lab-table th,
.lab-table td {
  border: 1px solid #e8eaf3;
  padding: 6px;
  text-align: center;
}
.lab-table th {
  background: #f4f5fa;
  font-weight: 750;
  color: #4f5670;
}
.lab-table input {
  width: 100%;
  min-width: 56px;
  border: 0;
  background: transparent;
  text-align: center;
  font: inherit;
  font-size: 13px;
  padding: 4px;
}
.lab-table input:disabled {
  color: #3f4660;
  opacity: 1;
  cursor: default;
}
.prob-meta {
  margin-top: 8px;
  font-size: 12px;
  color: #158a65;
  display: flex;
  align-items: center;
  gap: 10px;
}
.prob-meta.bad {
  color: var(--bad);
}
.linkish {
  border: 0;
  background: transparent;
  color: var(--primary);
  font-size: 12px;
  font-weight: 750;
  padding: 0;
  cursor: pointer;
}
.lab-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 14px;
}
.btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  border: 1px solid #e4e5ef;
  border-radius: 12px;
  padding: 11px 16px;
  background: #fff;
  color: #454b66;
  font: inherit;
  font-size: 13px;
  font-weight: 750;
  cursor: pointer;
}
.btn:hover:not(:disabled) {
  background: #f7f7fb;
  border-color: #d5d8e6;
}
.btn-primary {
  background: var(--primary);
  border-color: var(--primary);
  color: #fff;
}
.btn-primary:hover:not(:disabled) {
  background: #574be0;
  border-color: #574be0;
}
.btn-soft {
  background: var(--primary-soft);
  border-color: #e9e4ff;
  color: var(--primary);
}
.btn-soft:hover:not(:disabled) {
  background: #f4efff;
  border-color: #d8cffd;
}
.btn-small {
  font-size: 12px;
  padding: 8px 11px;
}
.btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}
.compare-row {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
}
.compare-card {
  border: 1px solid #e6e8f1;
  border-radius: 14px;
  background: #fff;
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.compare-card.changed {
  border-color: #cfc8f5;
  background: #f6f4ff;
}
.compare-label {
  font-size: 11px;
  font-weight: 750;
  color: #8a90a5;
}
.compare-card strong {
  font-size: 18px;
  color: var(--ink);
}
.change-tip {
  margin: 10px 0 0;
  font-size: 12px;
  font-weight: 700;
  color: #4f46a8;
}
.change-tip.muted {
  color: #8a90a5;
  font-weight: 650;
}
.story-steps {
  display: flex;
  gap: 8px;
  margin: 0 0 16px;
  flex-wrap: wrap;
}
.story-step {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  border: 1px solid #e4e6f2;
  background: #fff;
  color: #6b7290;
  border-radius: 999px;
  padding: 6px 12px 6px 7px;
  font: inherit;
  font-size: 12px;
  font-weight: 750;
  cursor: pointer;
}
.story-step:hover:not(:disabled) {
  border-color: #cfc8f5;
  background: #f8f7ff;
}
.story-step.current {
  border-color: var(--primary);
  background: #f0edff;
  color: #3f35a6;
}
.story-step.done:not(.current) {
  color: #4f5670;
}
.story-step:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}
.story-step-num {
  width: 20px;
  height: 20px;
  border-radius: 50%;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  background: #eef0f8;
  color: inherit;
  font-size: 11px;
}
.story-step.current .story-step-num {
  background: var(--primary);
  color: #fff;
}
.story-screen {
  border: 1px solid #e6e8f1;
  border-radius: 16px;
  background: #fbfcff;
  padding: 16px 16px 18px;
}
.story-setting {
  margin: 0 0 14px;
  font-size: 15px;
  font-weight: 700;
  color: var(--ink);
  line-height: 1.7;
}
.story-meanings {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
  margin-bottom: 16px;
}
.story-meaning {
  border: 1px solid #e8eaf3;
  border-radius: 14px;
  background: #fff;
  padding: 12px 14px;
}
.story-meaning h3 {
  margin: 0 0 6px;
  font-size: 13px;
  color: #3f35a6;
}
.story-meaning p {
  margin: 0;
  font-size: 13px;
  color: #4f5670;
  line-height: 1.6;
}
.story-profiles {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
}
.story-profile {
  border: 1px solid #e8eaf3;
  border-radius: 14px;
  background: #fff;
  padding: 12px;
}
.story-profile-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 8px;
}
.story-profile-head strong {
  font-size: 14px;
  color: var(--ink);
}
.story-tag {
  font-size: 11px;
  font-weight: 750;
  padding: 2px 7px;
  border-radius: 999px;
  background: #ede9ff;
  color: #4f42c2;
}
.story-pay {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 13px;
  font-weight: 750;
  margin-bottom: 8px;
}
.pay-good {
  color: #1f7a4d;
}
.pay-bad {
  color: #b5472a;
}
.story-table th.hot,
.story-table td.hot {
  background: #f0edff;
}
.story-table th.dim,
.story-table td.dim {
  opacity: 0.42;
}
.story-table tr.picked th {
  background: #f0edff;
  color: #3f35a6;
}
.story-table td.pos {
  color: #1f7a4d;
  font-weight: 750;
}
.story-table td.neg {
  color: #b5472a;
  font-weight: 750;
}
.story-table th .tiny {
  display: block;
  margin-top: 2px;
}
.story-screen .lab-table {
  width: max-content;
  min-width: 100%;
}
.story-screen .lab-actions {
  margin-top: 16px;
}
.story-q-pos {
  margin: 12px 0 6px;
}
.story-q h3 {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 2px;
  margin: 0 0 6px;
  font-size: 16px;
  color: var(--ink);
}
.story-feedback {
  margin: 12px 0 0;
  padding: 8px 10px;
  border-radius: 10px;
  font-size: 13px;
  font-weight: 750;
  background: #f0edff;
  color: #3f35a6;
}
.story-feedback.hit {
  background: #e8f7ef;
  color: #1f7a4d;
}
.story-feedback.miss {
  background: #fff3ee;
  color: #b5472a;
}
.story-lead {
  margin: 8px 0 10px;
  font-size: 14px;
  font-weight: 750;
  color: #3f4660;
  line-height: 1.7;
}
.story-points {
  margin: 0 0 14px;
  padding-left: 18px;
  font-size: 13px;
  color: #4f5670;
  line-height: 1.75;
}
.story-ev {
  border: 1px solid #e8eaf3;
  border-radius: 14px;
  background: #fff;
  padding: 12px;
  margin-bottom: 14px;
}
.story-ev-line {
  display: grid;
  grid-template-columns: 88px minmax(0, 1fr) auto;
  gap: 8px;
  align-items: baseline;
  padding: 7px 4px;
  font-size: 13px;
  color: #4f5670;
}
.story-ev-line + .story-ev-line {
  border-top: 1px solid #f0f1f6;
}
.story-ev-line.best {
  background: #f6f4ff;
  border-radius: 8px;
  color: #3f35a6;
  font-weight: 750;
}
.story-ev-name {
  font-weight: 750;
}
.story-ev-formula {
  font-variant-numeric: tabular-nums;
}
.story-ev-val {
  font-weight: 800;
  white-space: nowrap;
}
.story-flip {
  border: 1px dashed #d9d6f0;
  border-radius: 14px;
  background: #f7f6ff;
  padding: 12px 14px;
}
@media (max-width: 860px) {
  .story-meanings,
  .story-profiles {
    grid-template-columns: 1fr;
  }
  .story-ev-line {
    grid-template-columns: 1fr auto;
  }
  .story-ev-formula {
    grid-column: 1 / -1;
    order: 3;
  }
}
.play-wait {
  padding: 16px 12px;
  border: 1px dashed #d9d6f0;
  border-radius: 12px;
  background: #f7f6ff;
  color: #4f5670;
}
.play-wait p {
  margin: 0 0 6px;
  font-weight: 750;
}
.play-wait p.tiny {
  font-weight: 500;
  margin: 0;
}
.guess-block {
  margin-top: 12px;
}
.guess-row {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
  gap: 10px;
  margin-top: 12px;
}
.guess-btn {
  display: flex;
  align-items: center;
  gap: 12px;
  min-height: 52px;
  padding: 14px 16px;
  border: 1.5px solid #c8cee3;
  border-radius: 14px;
  background: #fff;
  color: #2f3650;
  font: inherit;
  font-size: 15px;
  font-weight: 750;
  text-align: left;
  cursor: pointer;
  box-shadow: 0 1px 0 rgba(35, 42, 70, 0.04);
  transition:
    border-color 0.15s ease,
    background-color 0.15s ease,
    box-shadow 0.15s ease,
    color 0.15s ease;
}
.guess-btn:hover:not(:disabled) {
  border-color: #8b7de8;
  background: #f7f5ff;
  box-shadow: 0 4px 14px rgba(79, 66, 194, 0.12);
}
.guess-btn:focus-visible {
  outline: 2px solid var(--primary);
  outline-offset: 2px;
}
.guess-btn.selected {
  border-color: var(--primary);
  background: #f0edff;
  color: #3f35a6;
  box-shadow: 0 0 0 1px var(--primary), 0 4px 14px rgba(79, 66, 194, 0.14);
}
.guess-btn:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}
.guess-radio {
  width: 18px;
  height: 18px;
  flex: none;
  border: 1.5px solid #aeb5cd;
  border-radius: 50%;
  background: #fff;
  box-shadow: inset 0 0 0 0 var(--primary);
  transition:
    border-color 0.15s ease,
    box-shadow 0.15s ease,
    background-color 0.15s ease;
}
.guess-btn:hover:not(:disabled) .guess-radio {
  border-color: #8b7de8;
}
.guess-btn.selected .guess-radio {
  border-color: var(--primary);
  background: var(--primary);
  box-shadow: inset 0 0 0 3.5px #fff;
}
.guess-label {
  flex: 1;
  line-height: 1.35;
}
.guess-verdict {
  margin-bottom: 10px;
  padding: 8px 10px;
  border-radius: 10px;
  font-size: 13px;
  font-weight: 750;
}
.guess-verdict.hit {
  background: #e8f7ef;
  color: #1f7a4d;
}
.guess-verdict.miss {
  background: #fff3ee;
  color: #b5472a;
}
.flip-prob {
  margin-bottom: 8px;
}
.ev-strip {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 10px;
}
.ev-chip {
  padding: 4px 8px;
  border-radius: 8px;
  background: #eef0f6;
  color: #4f5670;
  font-size: 12px;
  font-weight: 700;
}
.ev-chip.best {
  background: #ece8ff;
  color: #3f35a6;
}
.concept-box {
  background: #f1f0ff;
  border-radius: 13px;
  padding: 14px 16px;
  font-size: 13px;
  color: #3f4660;
  line-height: 1.7;
}
.concept-box h4 {
  margin: 0 0 8px;
  font-size: 14px;
  color: #2a3148;
}
.explain-box {
  margin-top: 12px;
  background: #f7f8fc;
}
.panel-md {
  font-size: 13px;
  line-height: 1.75;
}
.err {
  margin-top: 10px;
  color: var(--bad);
  font-size: 13px;
}
.tiny {
  font-size: 12px;
  color: var(--muted);
}
@media (max-width: 1240px) {
  .weight-row {
    grid-template-columns: 1fr 78px;
    row-gap: 6px;
  }
  .weight-range {
    grid-column: 1 / -1;
    order: 3;
  }
}
@media (max-width: 980px) {
  .lab-grid {
    grid-template-columns: 1fr;
  }
}
@media (max-width: 720px), (orientation: landscape) and (max-height: 500px) and (max-width: 1000px) and (pointer: coarse) {
  .lab-grid { grid-template-columns: minmax(0, 1fr); }
  .lab-block { min-width: 0; padding: 10px; }
  .field-row select, .field-row input { min-width: 0; }
  .decision-matrix-scroll { max-width: 100%; overflow-x: auto; }
  .lab-actions .btn, .weight-num { min-height: 44px; }
  .weight-row { grid-template-columns: minmax(0, 1fr) 78px; }
  .weight-range { min-width: 0; min-height: 28px; }
}
</style>
