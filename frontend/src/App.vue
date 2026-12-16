<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from "vue";
import { api } from "./api";
import { useAuth } from "./composables/useAuth";
import { prefetchLines, useSpeech, warmClassroomOpenings } from "./composables/useSpeech";
import {
  addFavorite,
  addWrong,
  isFavorite,
  numLearned,
  recordQuizAnswer,
  removeFavorite,
  removeWrong,
  saveProgress,
  store,
  switchStoreUser,
  toggleFavorite,
  wrongFor,
} from "./composables/useStore";
import AskSpace from "./components/AskSpace.vue";
import AvatarPanel from "./components/AvatarPanel.vue";
import CaseLab from "./components/CaseLab.vue";
import CourseMindmap from "./components/CourseMindmap.vue";
import HintTip from "./components/HintTip.vue";
import LessonReadingPanel from "./components/LessonReadingPanel.vue";
import LoginView from "./components/LoginView.vue";
import LandingView from "./components/LandingView.vue";
import PptClassroom from "./components/PptClassroom.vue";
import SpiritFloat from "./components/SpiritFloat.vue";
import MobileSpirit from "./components/MobileSpirit.vue";
import { casesFor } from "./data/cases";
import {
  chapters,
  course,
  findTopic,
  lectureEntriesFromCatalog,
  readyTopics,
  resolveTopicRef,
} from "./data/catalog";
import {
  clipForLabCase,
  clipForLessonSection,
  estimateClipMs,
  getClip,
  greetingClipId,
} from "./data/avatarClips";
import { deckForChapter, hasLectureDeck } from "./data/lectureSlides";
import { narrativeFor } from "./data/topicNarratives";
import { renderRichText } from "./utils/renderRichText";
import { clipForSpeak, readingBodyForSpeak, readingTitleForSpeak } from "./utils/speakPlain";
import { fileToAskImage, isAskImageFile } from "./utils/imageAsk";

const { user, ready: authReady, isLoggedIn, bootstrap, login, register, logout } = useAuth();

const view = ref("home");
/** 未登录时的页面阶段：landing 宣传页 → login 登录页 */
const authStage = ref("landing");
const narrow = window.matchMedia("(max-width: 720px), (orientation: landscape) and (max-height: 500px) and (max-width: 1000px) and (pointer: coarse)");
const mobileUI = ref(narrow.matches);
const MOBILE_SPIRIT_KEY = "zhixu_mobile_spirit_enabled_v1";
const mobileSpiritEnabled = ref(false);
try { mobileSpiritEnabled.value = localStorage.getItem(MOBILE_SPIRIT_KEY) === "1"; } catch { /* optional */ }
function setMobileSpirit(enabled) {
  mobileSpiritEnabled.value = enabled;
  try { localStorage.setItem(MOBILE_SPIRIT_KEY, enabled ? "1" : "0"); } catch { /* optional */ }
}
const mobileAsk = ref(false);
const mobileAskTopic = ref("");
const askDialogEl = ref(null);
const viewportHeight = ref(null);
function updateMobileViewport() {
  mobileUI.value = narrow.matches;
  viewportHeight.value = window.visualViewport?.height || window.innerHeight;
  if (!mobileUI.value && mobileAsk.value) closeMobileAsk();
}
function closeMobileAsk() {
  askDialogEl.value?.close();
  mobileAsk.value = false;
}
watch(view, closeMobileAsk);

const chapterFilter = ref("all");
const search = ref("");
const activeTopicId = ref("lecture_ch2");
const section = ref(0);
const caseIndex = ref(0);
const labIndex = ref(0);
const labSessionNonce = ref(0);
const reviewTab = ref("summary");
const topicNotes = ref([]);
const allNotes = ref([]);
const notesLoading = ref(false);
const classroomChapterId = ref("ch2");
/** 全屏课件返回去处：lesson | catalog */
const classroomReturn = ref("catalog");
/** 桌面侧栏 / 目录页：讲次展开状态 */
const outlineOpen = ref(Object.fromEntries(chapters.map((ch) => [ch.id, false])));
const SIDEBAR_KEY = "zhixu_sidebar_collapsed";
const sidebarCollapsed = ref(
  (() => {
    try {
      return localStorage.getItem(SIDEBAR_KEY) === "1";
    } catch {
      return false;
    }
  })()
);

function toggleSidebar() {
  sidebarCollapsed.value = !sidebarCollapsed.value;
  try {
    localStorage.setItem(SIDEBAR_KEY, sidebarCollapsed.value ? "1" : "0");
  } catch {
    /* ignore */
  }
}

const health = ref(null);
const question = ref("");
const askInputEl = ref(null);
const askSpaceRef = ref(null);
const spiritFloatRef = ref(null);
let topicLoadSeq = 0;
let suppressHashSync = false;
let initializedSessionFor = "";
let pendingPresetQuestion = "";
const pendingScrollNote = ref(null);
/** 从星标题目回流时，定位到具体题号 */
let pendingQuizFocusId = "";

function formatSourceItem(s) {
  const cleanTitle = String(s?.title || "").replace(/^[\ufeff\s]*#+\s*/, "").trim();
  return `${s?.source || ""}${cleanTitle ? " · " + cleanTitle : ""}`;
}

const defaultHint = {
  goal: "按本知识点步骤卡听讲，再做案例与练习。",
  formulaLabel: "本知识点提示",
  formula: "以步骤卡展开的要点为准；不同知识点不再共用同一条口诀。",
  casePill: "案例拆解 / 验算",
  askDemo: "这一段最容易混淆的点是什么？",
  askSymbols: "本知识点里的关键术语分别指什么？",
};

const methodHints = {
  overview_scope: {
    goal: "学完后，你应能说明本课取广义决策，并区分狭义与广义。",
    formulaLabel: "课程立场",
    formula: "狭义：只选方案｜广义：发现问题 → 提出问题 → 解决问题全过程｜本课取广义（西蒙：管理就是决策）",
    casePill: "导引案例 · 田忌赛马看整体策略",
    askDemo: "为什么本课强调广义决策，而不是只学怎么选方案？",
    askSymbols: "狭义决策和广义决策分别指什么？",
  },
  overview_elements: {
    goal: "学完后，你应能用鸡蛋煎饼例说出六要素，并分清状态与方案。",
    formulaLabel: "六要素口诀（仅本知识点）",
    formula: "决策者 → 目标 → 方案 → 自然状态 → 结果 → 准则\n状态不可控但可预见；方案可控。分不清后面损益表会建反。",
    casePill: "鸡蛋煎饼 · 逐项对齐六要素",
    askDemo: "鸡蛋煎饼例里，自然状态和行动方案分别是什么？",
    askSymbols: "决策六要素各是什么？状态和方案怎么区分？",
  },
  overview_types: {
    goal: "学完后，你应能按有无概率分流风险型与不确定型。",
    formulaLabel: "最重要分流",
    formula: "有概率 → 风险型（第二讲期望值等）\n无概率 → 不确定型（第三讲五准则）\n先判类型，再选方法。",
    casePill: "风险型 vs 不确定型对照",
    askDemo: "风险型和不确定型唯一差别是什么？",
    askSymbols: "确定型、风险型、不确定型分别怎么划分？",
  },
  overview_process: {
    goal: "学完后，你应能复述五原则与五步骤，并说明目标三性。",
    formulaLabel: "五步骤口诀",
    formula: "形成问题 → 定目标 → 拟方案 → 选方案 → 实施反馈\n目标要有针对性、准确性、约束性。",
    casePill: "五步骤检查清单",
    askDemo: "科学决策的五步骤按什么顺序？",
    askSymbols: "五原则和目标三性分别是什么？",
  },
  decision_overview: {
    goal: "学完后，你应能说明这门课学什么、为何取广义决策，并掌握六要素、风险/不确定分流与五步骤。",
    formulaLabel: "第一讲总览",
    formula: "先定广义决策 → 再学六要素 → 再按有无概率分流 → 最后用五步骤落地",
    casePill: "教材案例拆解 · 先对齐概念，再进入后面计算讲",
    askDemo: "这门课主要解决什么问题？为什么先学概述而不是直接算期望值？",
    askSymbols: "第一讲里广义决策、六要素和风险/不确定分流分别解决什么？",
  },
  utility_combine: {
    goal: "学完后，你应能说明目标准则体系三原则，并区分序列型结构与常用效用并合规则。",
    formulaLabel: "距离并合（示意，见第四讲教案）",
    formula: "W(u₁,u₂)=1−√½[(1−u₁)²+(1−u₂)²]",
    casePill: "教案规则对照 · 注明教材第5章位置",
    askDemo: "多维效用并合适用于哪种目标准则体系结构？",
    askSymbols: "效用并合里 u、W、H 和并合运算∘分别表示什么？",
  },
  dea: {
    goal: "学完后，你应能说明何时传统比率失效，以及 DMU、投入产出与相对有效性含义。",
    formulaLabel: "相对效率思想（示意）",
    formula: "max (uᵀy₀)/(vᵀx₀)（CCR 比率形式，细节见第五讲）",
    casePill: "教案四引例拆解 · 量纲不同为何需要 DEA",
    askDemo: "第五讲引例4为什么说明必须引入 DEA？",
    askSymbols: "DEA 里 DMU、投入、产出分别指什么？相对有效是什么意思？",
  },
  goal_programming: {
    goal: "学完后，你应能写出正负偏差变量含义，并区分加权目标规划与优先目标规划。",
    formulaLabel: "达成函数（加权示意）",
    formula: "min Σ (w⁻d⁻ + w⁺d⁺)",
    casePill: "偏差变量与优先级 · 对齐第六讲符号",
    askDemo: "目标规划为什么不要求所有目标都精确最优？",
    askSymbols: "d_k^- 与 d_k^+ 分别表示什么？优先因子法有何约束？",
  },
  ahp: {
    goal: "学完后，你应能说出 AHP 四步，并解释判断矩阵与 CR 一致性检验。",
    formulaLabel: "一致性（教案）",
    formula: "CI=(λ_max−n)/(n−1)，CR=CI/RI",
    casePill: "层次结构与判断矩阵 · 对齐第七讲教案",
    askDemo: "AHP 为什么适合难以直接量化的多准则问题？",
    askSymbols: "判断矩阵、λ_max、CI、RI、CR 各是什么？",
  },
  markov: {
    goal: "学完后，你应能说明马尔可夫性，并用转移矩阵做状态分布预测。",
    formulaLabel: "分布预测",
    formula: "S^(k)=S^(0)P^k",
    casePill: "转移矩阵读写 · 对齐第八讲 PPT 页码",
    askDemo: "什么是无后效性（马尔可夫性）？",
    askSymbols: "一步转移概率 p_ij 与转移矩阵 P 怎么读？",
  },
  discrete_sim: {
    goal: "学完后，你应能说明为何仿真，并列举离散事件系统要素与九大部件。",
    formulaLabel: "概念框架",
    formula: "事件推进：初始化 → 定时取下一事件 → 更新状态/统计",
    casePill: "大纲第十讲要点拆解 · 含教材页码提示",
    askDemo: "仿真时钟和计算机运行时间有什么区别？",
    askSymbols: "实体、事件、仿真时钟、事件表分别指什么？",
  },
  madm: {
    goal: "学完后，你应能用决策矩阵描述问题，并说明属性预处理的原因与常用变换。",
    formulaLabel: "标准0-1（效益型示意）",
    formula: "z_ij=(y_ij−ymin)/(ymax−ymin)",
    casePill: "决策矩阵与预处理 · 对齐第九讲 PPT / 教材第九章",
    askDemo: "多属性决策为什么要做数据预处理？",
    askSymbols: "效益型与成本型属性在规范化时有何不同？",
  },
  expected_value: {
    goal: "学完后，你应能说明期望值准则的前提，并按期望损益值选优。",
    formulaLabel: "期望值（示意）",
    formula: "E(aᵢ) = Σ payoffsᵢⱼ × pⱼ",
    casePill: "教材例3-1 / 例3-6 · 后端按原表验算",
    askDemo: "期望值准则的前提是什么？",
    askSymbols: "期望值准则里 E、θ、p、a 分别表示什么？标准公式怎么写？",
  },
  decision_tree: {
    goal: "学完后，你应能识别决策点与状态点，并说明从右向左回推剪枝的思路。",
    formulaLabel: "决策树回推（示意）",
    formula: "E(状态点) = Σ 结果值 × 概率；决策点取最优枝",
    casePill: "教材例3-6 · 十年净收益等价表做剪枝验算",
    askDemo: "决策树里方框和圆圈分别表示什么？",
    askSymbols: "决策树中决策点、状态点与节点期望值 E 怎么对应？回推公式怎么写？",
  },
  bayes: {
    goal: "学完后，你应能说出先验→后验的修正思路，并用后验概率做期望值决策。",
    formulaLabel: "贝叶斯修正（示意）",
    formula: "P(θ|I) ∝ P(I|θ) · P(θ)  →  再用后验算 E(a)",
    casePill: "后验已给定 · 后端按期望值准则验算选优",
    askDemo: "贝叶斯决策和普通期望值决策差在哪里？",
    askSymbols: "先验 P(θ)、后验 P(θ|I) 与补充信息 I 分别是什么？贝叶斯公式怎么写？",
  },
  uncertainty_criteria: {
    goal: "学完后，你应能区分五准则，并说明同一收益表下为何可能选不同方案。",
    formulaLabel: "五大准则怎么选（收益型）",
    formula:
      "乐观：看每个方案的最好结果，再选其中最好的那个方案\n悲观：看每个方案的最差结果，再选其中最好的那个方案\n折中：把最好与最差按系数α加权后比较\n等概率：假定各状态一样可能，取平均后比较\n后悔值：先算相对最优的后悔，再选「最大后悔」最小的方案",
    casePill: "教材生产线贯穿例 · 同一张表换五准则",
    askDemo: "不确定型决策的乐观准则和悲观准则有何不同？",
    askSymbols: "不确定型五准则里 α、后悔值 R 是什么？各准则指标怎么表示？",
  },
};

const askLoading = ref(false);
const askResult = ref(null);
const askError = ref("");
const chatsByTopic = ref({});
const chat = computed(() => chatsByTopic.value[activeTopicId.value] || []);

function pushTopicChat(topicId, entry) {
  const prev = chatsByTopic.value[topicId] || [];
  chatsByTopic.value = {
    ...chatsByTopic.value,
    [topicId]: [...prev, entry],
  };
}

function popLastUserChat(topicId, text) {
  const prev = chatsByTopic.value[topicId] || [];
  if (prev.length && prev[prev.length - 1].role === "user" && prev[prev.length - 1].text === text) {
    chatsByTopic.value = {
      ...chatsByTopic.value,
      [topicId]: prev.slice(0, -1),
    };
  }
}

const computeResult = ref(null);
const computeLoading = ref(false);
const computeError = ref("");
const caseBrief = ref(null);

const quizItems = ref([]);
const quizIndex = ref(0);
const quizChoice = ref(null);
const quizChecked = ref(false);
const quizFeedback = ref(null);
/** 未选选项时的提示 */
const quizHint = ref("");
/** 本讲练习是否已做完 */
const quizDone = ref(false);
/** 判分请求进行中，防双击重复入库 */
const quizSubmitting = ref(false);
const lessonReading = ref([]);
const lessonReadingSource = ref("");
const stepCard = ref(null);
const askOpen = ref(false);
const pendingSection = ref(null);
/** 首页大知知是否仍在视口内；在则隐藏浮层小知知，避免双份 */
const heroArtEl = ref(null);
const heroZhizhiInView = ref(true);
let heroObserver = null;
/** 课件页 / 答疑空间口播状态（供浮层知知同步） */
const pptRef = ref(null);
const classroomSpeaking = ref(false);
const classroomPaused = ref(false);
const classroomLine = ref("");
const qaSpeaking = ref(false);
const qaPaused = ref(false);
const qaLine = ref("");
/** 口播/短片说完后定格的最后一句；勿回落到「第N讲学习台」课标题 */
const frozenSpiritLine = ref("");

/** 数字人短片阶段：播 Q 版 webm + 字幕，结束后再接 TTS 讲解 */
const clipPlaying = ref(false);
const clipCaption = ref("");
const activeClipId = ref("");
let clipTimer = null;
let pendingTeachAfterClip = null;
/** 短片自动播放被拦 / 超时未出声时，讲解 TTS 需补念短片原文 */
let clipEndedBlocked = false;
/** 切讲后等课件/讲义加载完再播开场短片+口播 */
let pendingSpeakAfterLoad = false;
/** 点击进讲时解锁有声自动播放（loadTopicAssets 异步后 gesture 已断） */
let unlockAudioEl = null;
let unlockAudioCtx = null;

function unlockMediaPlayback() {
  if (typeof window === "undefined") return;
  try {
    const AC = window.AudioContext || window.webkitAudioContext;
    if (AC) {
      if (!unlockAudioCtx) unlockAudioCtx = new AC();
      if (unlockAudioCtx.state === "suspended") unlockAudioCtx.resume().catch(() => {});
    }
    if (!unlockAudioEl) {
      unlockAudioEl = new Audio(
        "data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YQAAAAA="
      );
    }
    unlockAudioEl.volume = 0.01;
    unlockAudioEl.currentTime = 0;
    const p = unlockAudioEl.play();
    if (p?.then) {
      p.then(() => {
        try {
          unlockAudioEl.pause();
        } catch {
          /* ignore */
        }
      }).catch(() => {});
    }
  } catch {
    /* ignore */
  }
}

const activeClipVideoSrc = computed(() => {
  const id = activeClipId.value || greetingClipId();
  return getClip(id)?.video || `/avatar/${id}.webm`;
});
const activeClipPoster = computed(() => "/avatar/idle/gen-reading.webp");

const CASE_SECTION = 1;
function topicHasComputeLab(topicId = activeTopicId.value) {
  const hit = findTopic(topicId) || resolveTopicRef(topicId);
  const t = hit?.topic;
  const id = t?.casesId || t?.methodId;
  return (casesFor(id) || []).some((c) => !!c.computeKind);
}
function quizSectionFor(topicId = activeTopicId.value) {
  return topicHasComputeLab(topicId) ? 3 : 2;
}
function labSectionFor(topicId = activeTopicId.value) {
  return topicHasComputeLab(topicId) ? 2 : -1;
}
function clampSection(i, topicId = activeTopicId.value) {
  return Math.max(0, Math.min(quizSectionFor(topicId), Number(i) || 0));
}
function persistLesson(topicId, sec = section.value, extra = {}) {
  const s = clampSection(sec, topicId);
  const quiz = quizSectionFor(topicId);
  const lab = labSectionFor(topicId);
  saveProgress(topicId, {
    section: s,
    lessonMode: s >= quiz ? "practice" : s === lab ? "lab" : s === CASE_SECTION ? "case" : "teach",
    caseIndex: caseIndex.value,
    labIndex: labIndex.value,
    ...extra,
  });
}

/** 一讲的真实进度：看过讲解 30%，做题按答题数递增，答满 100%。
    旧实现只看 section，打开讲解就 50%、切到做题就 100%，是误判。 */
/** 本讲是否真的学完（答满题库），而不是「打开过」 */
function isLectureDone(topicId) {
  const p = store.progress[topicId];
  if (!p) return false;
  const answered = Number(p.answered) || 0;
  const total = Math.max(1, Number(p.quizTotal) || 0);
  return answered > 0 && answered >= total;
}

function lectureProgress(topicId) {
  const p = store.progress[topicId];
  if (!p) return 0;
  const answered = Math.max(0, Number(p.answered) || 0);
  const total = Math.max(1, Number(p.quizTotal) || 8);
  const quiz = quizSectionFor(topicId);
  const lab = labSectionFor(topicId);
  const base = p.section >= quiz ? 20 : p.section === lab ? 15 : p.section >= CASE_SECTION ? 12 : 10;
  if (answered <= 0) return base;
  return Math.min(100, Math.round(base + (answered / total) * (100 - base)));
}
const {
  speaking,
  paused,
  currentLine,
  queue: speechQueue,
  index: speechIndex,
  supported,
  stop,
  pause,
  resume,
  speakLines,
  speakText,
} = useSpeech();

/**
 * 浮层「播放/停止」续播任务：
 * - 暂停后从原位置继续（短片 currentTime / TTS pause·resume）
 * - 无暂停任务：按当前页默认顺序重播
 */
const resumeJob = ref(null);
/** 短片原位暂停中（clipPlaying 仍为 true，只是画面停住） */
const clipPaused = ref(false);

/** 记录页讲次行的次要信息：上次学到哪个环节 + 进度 */
function reviewSubLabel(topicId) {
  const p = store.progress[topicId];
  if (!p) return "还没开始 · 从讲解进入";
  const part = ["讲解", "案例 / 实验台", "做题答疑"][clampSection(p.section)];
  const pct = lectureProgress(topicId);
  return `上次学到 · ${part} · ${pct}%`;
}

const backendOk = computed(() => health.value?.ok === true);
const current = computed(() => resolveTopicRef(activeTopicId.value));
const topicReady = computed(() => current.value?.topic?.status === "ready");

/** 把旧 id / methodId / bankId 收成可进入的 ready 知识点 */
function resolveReadyTopicId(refId) {
  const hit = resolveTopicRef(refId);
  if (hit?.topic?.status === "ready") return hit.topic.id;

  const progressIds = Object.keys(store.progress || {}).sort(
    (a, b) => (store.progress[b]?.updated || 0) - (store.progress[a]?.updated || 0)
  );
  for (const pid of progressIds) {
    const p = resolveTopicRef(pid);
    if (p?.topic?.status === "ready") return p.topic.id;
  }
  return readyTopics()[0]?.id || "lecture_ch2";
}
const methodId = computed(
  () => current.value?.topic?.methodId || activeTopicId.value || "expected_value"
);
const bankId = computed(() => current.value?.topic?.bankId || methodId.value);
const casesId = computed(() => current.value?.topic?.casesId || methodId.value);
const hint = computed(() => methodHints[methodId.value] || defaultHint);
const topicCases = computed(() => casesFor(casesId.value));
const walkthroughCases = computed(() => (topicCases.value || []).filter((c) => !c.computeKind));
const labCases = computed(() => (topicCases.value || []).filter((c) => !!c.computeKind));
/** 有对照文案用对照；没有则把实验情景当只读案例，避免空段 */
const storyCases = computed(() =>
  walkthroughCases.value.length ? walkthroughCases.value : labCases.value
);
const activeStory = computed(() => {
  const list = storyCases.value;
  if (!list.length) return null;
  return list[caseIndex.value % list.length];
});
const activeLab = computed(() => {
  const list = labCases.value;
  if (!list.length) return null;
  return list[labIndex.value % list.length];
});
const hasComputeLab = computed(() => labCases.value.length > 0);
const CASE_PART = "案例";
const lessonParts = computed(() =>
  hasComputeLab.value ? ["讲解", CASE_PART, "决策现场", "做题答疑"] : ["讲解", CASE_PART, "做题答疑"]
);
const labSectionIndex = computed(() => labSectionFor());
const quizSectionIndex = computed(() => quizSectionFor());
const activeCase = computed(() =>
  section.value === labSectionIndex.value ? activeLab.value : activeStory.value
);
const isWalkthroughCase = computed(
  () => section.value === CASE_SECTION || (!!activeCase.value && !activeCase.value.computeKind)
);
/** 导入/步骤叙事：只用本知识点步骤卡；不再回退整讲叙事（避免六要素口诀串台） */
const overviewStory = computed(() => {
  const fromApi = stepCard.value?.intro_story;
  if (fromApi?.length) return fromApi;
  return narrativeFor(methodId.value)?.intro_story || [];
});
const overviewDetails = computed(() => {
  const fromApi = stepCard.value?.step_details;
  if (fromApi?.length) return fromApi;
  return narrativeFor(methodId.value)?.step_details || [];
});
const hasRichIntro = computed(() => overviewStory.value.length > 0);
const topicWrong = computed(() => wrongFor(activeTopicId.value));
const flatTopics = computed(() =>
  chapters.flatMap((ch) => ch.topics.map((t) => ({ ...t, chapterTitle: ch.title, chapterId: ch.id })))
);
const filteredTopics = computed(() => {
  const q = search.value.trim().toLowerCase();
  return flatTopics.value.filter((t) => {
    const chapOk = chapterFilter.value === "all" || t.chapterId === chapterFilter.value;
    const text = `${t.title}${t.desc}${t.chapterTitle}`.toLowerCase();
    return chapOk && (!q || text.includes(q));
  });
});
const crumb = computed(() => {
  if (view.value === "home") return "首页";
  if (view.value === "catalog") return "课程学习 / 知识点目录";
  if (view.value === "qa") return "答疑空间";
  if (view.value === "classroom") {
    const d = activeDeck.value;
    return d ? `课程学习 / ${d.chapterTitle} / 课件讲解` : "课件讲解";
  }
  if (view.value === "review") {
    if (reviewTab.value === "notes") return "复习与记录 / 我的标注";
    if (reviewTab.value === "wrong") return "复习与记录 / 历史错题";
    if (reviewTab.value === "favorites") return "复习与记录 / 星标题目";
    if (reviewTab.value === "summary") return "复习与记录 / 课程脑图";
    return "复习与记录";
  }
  if (view.value === "lesson" && current.value) {
    return `课程学习 / ${current.value.chapter.title} / ${current.value.topic.title} / ${lessonParts.value[section.value]}`;
  }
  return "";
});
const noteCount = computed(() => allNotes.value.length);
const activeDeck = computed(() => deckForChapter(classroomChapterId.value));
/** 当前知识点所属讲的课堂课件（嵌在学习台讲解区） */
const lessonDeck = computed(() => {
  const chId = current.value?.chapter?.id;
  return chId && hasLectureDeck(chId) ? deckForChapter(chId) : null;
});
const lectureEntries = computed(() =>
  chapters
    .filter((ch) => hasLectureDeck(ch.id))
    .map((ch) => ({
      id: ch.id,
      title: ch.title,
      deckTitle: deckForChapter(ch.id)?.title || ch.title,
      slideCount: deckForChapter(ch.id)?.slides?.length || 0,
      topicId: deckForChapter(ch.id)?.topicId || ch.topics?.find((t) => t.status === "ready")?.id,
    }))
);

/** 目录主列表：一讲一个学习台 */
const catalogLectures = computed(() => {
  const q = search.value.trim().toLowerCase();
  return lectureEntriesFromCatalog().filter((lec) => {
    if (!q) return true;
    const blob = `${lec.chapterTitle} ${lec.title} ${lec.desc} ${(lec.outline || []).join(" ")}`.toLowerCase();
    return blob.includes(q);
  });
});

const homeContinue = computed(() => {
  const id = resolveReadyTopicId(store.lastTopicId || "lecture_ch2");
  const hit = resolveTopicRef(id);
  const title = hit?.chapter?.title || hit?.topic?.title || "第二讲 · 风险型决策";
  const chapterTitle = hit?.chapter?.title || "";
  return {
    topicId: id,
    chapterId: hit?.chapter?.id || "ch2",
    title,
    chapterTitle,
    eyebrow: "今天，从这里开始",
    headline: `你好，今天我们学${title}。`,
    continueFrom: chapterTitle || title,
  };
});

const homeAvatarRef = ref(null);

/** 首页默认口播是 G01 问候短片，不是「欢迎回来·继续学习」 */
function playHomeGreeting() {
  stop();
  const clip = getClip(greetingClipId());
  if (clip?.text) currentLine.value = clip.text;
  if (homeAvatarRef.value?.replayGreeting) {
    homeAvatarRef.value.replayGreeting();
    return;
  }
  // 兜底：无短片组件时用云口播念问候句
  if (clip?.text) speakLines([clip.text], { preferCloud: true });
}

function stopHomeGreeting() {
  homeAvatarRef.value?.stopGreeting?.();
  stop();
}

function toggleOutline(chapterId) {
  outlineOpen.value = {
    ...outlineOpen.value,
    [chapterId]: !outlineOpen.value[chapterId],
  };
}

function selectChapterFilter(chapterId) {
  chapterFilter.value = chapterId;
  if (chapterId !== "all") {
    outlineOpen.value = { ...outlineOpen.value, [chapterId]: true };
  }
  if (view.value !== "catalog") go("catalog");
}

/** 课件讲解：全屏课堂页；入口在学习台/目录，不把幻灯片嵌进讲解正文 */
function openClassroom(chapterId, from = "catalog") {
  if (!hasLectureDeck(chapterId)) return;
  const already = view.value === "classroom" && classroomChapterId.value === chapterId;
  if (already) return;
  hardStopAllSpeech();
  // 必须在点击手势里解锁音频，否则挂载后再 Audio.play 会被浏览器拦住
  unlockMediaPlayback();
  warmClassroomOpenings(chapterId);
  classroomChapterId.value = chapterId;
  classroomReturn.value = from === "lesson" ? "lesson" : "catalog";
  askOpen.value = false;
  view.value = "classroom";
}

function leaveClassroom() {
  if (classroomReturn.value === "lesson") go("lesson");
  else go("catalog");
}

watch(
  view,
  (v) => {
    const lock = v === "classroom" || v === "qa";
    document.documentElement.style.overflow = lock ? "hidden" : "";
    document.body.style.overflow = lock ? "hidden" : "";
    if (v !== "classroom") {
      classroomSpeaking.value = false;
      classroomPaused.value = false;
      classroomLine.value = "";
    }
    syncHashFromState();
  },
  { immediate: true }
);

watch(
  () => current.value?.chapter?.id,
  (id) => {
    if (id) outlineOpen.value = { ...outlineOpen.value, [id]: true };
  }
);
const nextReady = computed(() => {
  const list = readyTopics();
  const i = list.findIndex((t) => t.id === activeTopicId.value);
  if (!list.length) return null;
  if (i < 0) return list[0];
  return list[(i + 1) % list.length];
});
const coach = computed(() => {
  const title = current.value?.topic?.title || "本知识点";
  const backCase = { label: "返回案例", run: "case" };
  const backLab = hasComputeLab.value
    ? { label: "返回决策现场", run: "lab" }
    : backCase;
  if (section.value === 0) {
    return {
      now: `正在学：${title} · 讲解`,
      tip: stepCard.value?.source
        ? `来源：${stepCard.value.source}`
        : hasComputeLab.value
          ? "先听讲解，再看案例，然后进决策现场自己选一次。"
          : "先听讲解，再看本讲案例对照。",
      primary: { label: "进入案例", run: "case" },
      secondary: [
        { label: "听本讲口播", run: "play" },
        ...(hasComputeLab.value ? [{ label: "去决策现场", run: "lab" }] : []),
        { label: "去做小测答疑", run: "practice" },
      ],
    };
  }
  if (section.value === CASE_SECTION) {
    return {
      now: `正在学：${title} · 案例`,
      tip: "展开案例对照教材规则。有决策现场的讲，对照说明和自己选一次是分开的。",
      primary: hasComputeLab.value
        ? { label: "进入决策现场", run: "lab" }
        : { label: "去做小测答疑", run: "practice" },
      secondary: [
        { label: "返回讲解", run: "teach" },
        { label: "听本段口播", run: "play" },
      ],
    };
  }
  if (section.value === labSectionIndex.value) {
    return {
      now: `正在学：${title} · 决策现场`,
      tip:
        activeLab.value?.play?.story
          ? activeLab.value.play.scene?.lead || "先看清情景和数字，再选一个；下一屏再看怎么算。"
          : activeLab.value?.play?.guessFirst
          ? "先选一个方案，再看计算结果；有的现场还可以拖概率，看最优会不会变。"
          : activeLab.value?.computeKind === "madm"
            ? "改权重或换方法后点计算；数字以计算结果为准，再让知知解释变化。"
            : "改概率或收益后点计算；数字以计算结果为准，再让知知解释变化。",
      primary: { label: "去做小测答疑", run: "practice" },
      secondary: [
        { label: "返回案例", run: "case" },
        { label: "听本段口播", run: "play" },
      ],
    };
  }
  if (quizChecked.value && quizFeedback.value?.correct) {
    return {
      now: `正在学：${title} · 小测通过`,
      tip: nextReady.value ? `可以继续「${nextReady.value.title}」，或再练一题。` : "可以再练一题巩固。",
      primary: nextReady.value
        ? { label: `下一知识点：${nextReady.value.title}`, run: "next-topic" }
        : { label: "再练一题", run: "retry-quiz" },
      secondary: [
        { label: "再练一题", run: "retry-quiz" },
        backLab,
        { label: "返回讲解", run: "teach" },
      ],
    };
  }
  if (quizChecked.value && quizFeedback.value && !quizFeedback.value.correct) {
    return {
      now: `正在学：${title} · 本题需巩固`,
      tip: "错题已收入复习本。可返回讲解对照步骤，或直接追问错因。",
      primary: { label: "返回讲解重听", run: "reteach" },
      secondary: [
        { label: "追问错因", run: "ask" },
        { label: "去复习本", run: "review" },
      ],
    };
  }
  return {
    now: `正在学：${title} · 做题答疑`,
    tip: "做题检验掌握；不会的就在本页追问，不必跳来跳去。",
    primary: backLab,
    secondary: [{ label: "返回讲解", run: "teach" }],
  };
});
const caseAskPreset = computed(() => {
  const c = activeCase.value;
  if (!c) return "";
  const title = caseBrief.value?.title || c.title;
  if (isWalkthroughCase.value) {
    if (methodId.value === "overview_elements" || methodId.value === "decision_overview") {
      return `请结合当前案例「${title}」说明：它分别对应决策六要素里的哪些项？自然状态和行动方案在本例中是什么？`;
    }
    const topicName = current.value?.chapter?.title || current.value?.topic?.title || "本讲";
    return `请结合当前案例「${title}」说明：它体现了「${topicName}」里的哪些核心规则与关键结论？`;
  }
  if (computeResult.value?.best) {
    return `刚才程序验算最优方案是「${computeResult.value.best}」，请按教材符号说明为什么是它。结合案例：${title}`;
  }
  return `请结合当前案例「${title}」说明适用条件与关键步骤。`;
});

const askSuggestions = computed(() => {
  const base = [hint.value.askDemo, hint.value.askSymbols, "风险型决策和不确定型决策有什么区别？"];
  if (
    section.value === quizSectionIndex.value &&
    currentQuiz.value?.type === "choice" &&
    !quizDone.value &&
    quizChecked.value &&
    quizFeedback.value
  ) {
    if (!quizFeedback.value.correct) {
      return ["这道题为什么会错？", "正确选项为什么对？", "我选的那项错在哪里？"];
    }
    return ["请再讲一遍这道题的依据。", "这道题最容易和哪个概念搞混？", hint.value.askSymbols];
  }
  if (section.value === quizSectionIndex.value && caseAskPreset.value) {
    return [caseAskPreset.value, ...base.filter((q) => q !== caseAskPreset.value)];
  }
  return base;
});
async function refreshTopicNotes() {
  if (!isLoggedIn.value || !topicReady.value) {
    topicNotes.value = [];
    return;
  }
  try {
    const data = await api.listNotes(methodId.value);
    topicNotes.value = data.items || [];
  } catch {
    topicNotes.value = [];
  }
}

async function refreshAllNotes() {
  if (!isLoggedIn.value) {
    allNotes.value = [];
    return;
  }
  notesLoading.value = true;
  try {
    const data = await api.listNotes();
    allNotes.value = data.items || [];
  } catch {
    allNotes.value = [];
  } finally {
    notesLoading.value = false;
  }
}

async function createLessonNote(payload) {
  const data = await api.createNote({
    method_id: methodId.value,
    quote: payload.quote,
    section_index: payload.section_index ?? 0,
    color: payload.color || "amber",
    tag: payload.tag || "",
    remark: payload.remark || "",
  });
  topicNotes.value = [data.item, ...topicNotes.value];
  allNotes.value = [data.item, ...allNotes.value.filter((n) => n.id !== data.item.id)];
  return data.item;
}

async function updateLessonNote(id, payload) {
  const data = await api.updateNote(id, payload);
  const updated = data.item;
  if (updated) {
    topicNotes.value = topicNotes.value.map((n) => (n.id === id ? updated : n));
    allNotes.value = allNotes.value.map((n) => (n.id === id ? updated : n));
  }
  return updated;
}

async function removeNote(id) {
  await api.deleteNote(id);
  topicNotes.value = topicNotes.value.filter((n) => n.id !== id);
  allNotes.value = allNotes.value.filter((n) => n.id !== id);
}

function noteTopicTitle(methodOrTopicId) {
  const resolved = resolveTopicRef(methodOrTopicId);
  if (resolved?.topic?.title) return resolved.topic.title;
  return methodOrTopicId;
}

function scrollToPendingNote() {
  const target = pendingScrollNote.value;
  if (!target) return;
  pendingScrollNote.value = null;
  nextTick(() => {
    requestAnimationFrame(() => {
      setTimeout(() => {
        const mark =
          document.querySelector(`mark.zhixu-hl[data-note-id="${target.id}"]`) ||
          document.querySelector(`[data-section-index="${target.section_index ?? 0}"]`);
        if (mark) {
          mark.scrollIntoView({ behavior: "auto", block: "center" });
          if (mark.classList?.contains("zhixu-hl")) {
            mark.classList.add("hl-flash");
            setTimeout(() => mark.classList.remove("hl-flash"), 1800);
          }
        }
      }, 120);
    });
  });
}

function openNoteTarget(note) {
  const resolved = resolveTopicRef(note.method_id);
  const targetId = resolved?.topic?.id;
  if (!targetId) return;
  pendingScrollNote.value = note;
  const sameTopic = activeTopicId.value === targetId;
  openTopic(targetId, { section: 0, skipScrollTop: true, speak: false });
  if (sameTopic) {
    scrollToPendingNote();
  }
}

function clearTransientSessionState() {
  topicNotes.value = [];
  allNotes.value = [];
  chatsByTopic.value = {};
  askSpaceRef.value?.clearChat?.();
  labSessionNonce.value += 1;
  section.value = 0;
  caseIndex.value = 0;
  labIndex.value = 0;
  quizIndex.value = 0;
  quizDone.value = false;
  quizHint.value = "";
  quizChoice.value = null;
  quizChecked.value = false;
  quizFeedback.value = null;
  askResult.value = null;
  askError.value = "";
  question.value = "";
}

async function handleLogout() {
  hardStopAllSpeech();
  if (typeof window !== "undefined") {
    window.history.replaceState(null, "", window.location.pathname + window.location.search);
  }
  await logout();
  switchStoreUser("");
  clearTransientSessionState();
  view.value = "home";
  // 登出后回到宣传页，而不是直接停在登录表单
  authStage.value = "landing";
}

function teardownHeroObserver() {
  if (heroObserver) {
    heroObserver.disconnect();
    heroObserver = null;
  }
}

function setupHeroObserver() {
  teardownHeroObserver();
  if (view.value !== "home") {
    heroZhizhiInView.value = false;
    return;
  }
  // 首页挂载初期默认认为主形象在视口中，防止登录后一瞬间右下角浮层闪烁到屏幕中间
  heroZhizhiInView.value = true;
  if (!heroArtEl.value || typeof IntersectionObserver === "undefined") return;
  heroObserver = new IntersectionObserver(
    ([entry]) => {
      heroZhizhiInView.value = !!entry?.isIntersecting;
    },
    { root: null, threshold: 0 }
  );
  heroObserver.observe(heroArtEl.value);
}

const spiritFloatVisible = computed(() => {
  // 目录是索引页：浮层会压住卡片右下角主按钮，且此页无需就地提问
  if (view.value === "catalog") return false;
  // 首页大知知还在视口时不重复出现
  if (view.value === "home" && heroZhizhiInView.value) return false;
  // 学习台只留可拖浮层；课件 / 答疑同样靠浮层口播
  return true;
});

const spiritExternalSpeaking = computed(() => {
  if (clipPlaying.value) return !clipPaused.value;
  if (view.value === "classroom") return classroomSpeaking.value && !classroomPaused.value;
  if (view.value === "qa") return qaSpeaking.value && !qaPaused.value;
  return speaking.value && !paused.value;
});
const spiritExternalPaused = computed(() => {
  if (clipPlaying.value) return clipPaused.value;
  if (view.value === "classroom") return classroomPaused.value;
  if (view.value === "qa") return qaPaused.value;
  return paused.value;
});
function activeSpiritLine() {
  if (clipPlaying.value && clipCaption.value) return clipCaption.value;
  if (view.value === "classroom") return classroomLine.value || "";
  if (view.value === "qa") return qaLine.value || "";
  return currentLine.value || "";
}

const spiritExternalLine = computed(() => activeSpiritLine() || frozenSpiritLine.value);

watch(
  () => [
    clipPlaying.value,
    clipCaption.value,
    view.value,
    classroomLine.value,
    qaLine.value,
    currentLine.value,
  ],
  () => {
    const line = activeSpiritLine();
    if (line) frozenSpiritLine.value = line;
  }
);

function onClassroomSpeech({ speaking: sp, paused: pa, line } = {}) {
  classroomSpeaking.value = !!sp;
  classroomPaused.value = !!pa;
  // 说完定格：空串不覆盖上一句
  if (line) classroomLine.value = line;
  else if (sp) classroomLine.value = "";
}

function onQaSpeech({ speaking: sp, paused: pa, line } = {}) {
  qaSpeaking.value = !!sp;
  qaPaused.value = !!pa;
  if (line) qaLine.value = line;
  else if (sp) qaLine.value = "";
}

function clearClipPhase({ runTeach = false } = {}) {
  if (clipTimer) {
    clearTimeout(clipTimer);
    clipTimer = null;
  }
  const teach = pendingTeachAfterClip;
  pendingTeachAfterClip = null;
  clipPlaying.value = false;
  clipPaused.value = false;
  if (!runTeach) {
    // 保留 activeClipId：停止后不要闪回问候片（画面会忽大忽小），也方便「播短片」重播当前条
    return;
  }
  if (teach) teach();
}

function replaySpiritClip() {
  toggleSpiritPlayback();
}

watch(speechIndex, (i) => {
  if (!resumeJob.value || resumeJob.value.interrupted) return;
  if (resumeJob.value.phase !== "tts") return;
  if (i >= 0) resumeJob.value.lineIndex = i;
});

function onAvatarClipEnded(payload) {
  // 短片结束（真实 video ended / 自动播放被拦 / 超时）→ 再讲正式讲解
  if (!clipPlaying.value) return;
  if (payload?.blocked) clipEndedBlocked = true;
  clearClipPhase({ runTeach: true });
}

/**
 * 切页强制停播：短片 + 学习台 TTS + 答疑 + 课件 + 浮层本地口播。
 * 必须在改 view 之前调用，否则 KeepAlive 下 askSpaceRef 可能已空。
 */
function hardStopAllSpeech() {
  pendingSpeakAfterLoad = false;
  resumeJob.value = null;
  clipPaused.value = false;
  clearClipPhase({ runTeach: false });
  stop();
  askSpaceRef.value?.stopSpeech?.();
  pptRef.value?.stopAll?.();
  spiritFloatRef.value?.stopLocalSpeech?.();
  qaSpeaking.value = false;
  qaPaused.value = false;
  classroomSpeaking.value = false;
  classroomPaused.value = false;
}

function markResumeJob(partial) {
  resumeJob.value = {
    type: "section",
    clipId: "",
    lines: [],
    phase: "tts",
    lineIndex: 0,
    interrupted: false,
    ...(resumeJob.value || {}),
    ...partial,
  };
}

function clearResumeJobIfDone() {
  if (resumeJob.value && !resumeJob.value.interrupted) resumeJob.value = null;
}

function bindTeachDone(lines, startAt = 0) {
  speakLines(lines, {
    startAt,
    onDone: () => clearResumeJobIfDone(),
  });
}

/** 浮层合并按钮：讲话中→原位暂停；再点播放从暂停位置继续 */
function softStopSpiritPlayback() {
  const job = resumeJob.value || {
    type: view.value === "qa" ? "qa" : view.value === "classroom" ? "classroom" : "section",
    clipId: activeClipId.value || "",
    lines: [],
    phase: "tts",
    lineIndex: 0,
    interrupted: false,
  };

  // 短片：保持 clipPlaying，只暂停 video 当前帧
  if (clipPlaying.value && !clipPaused.value) {
    job.phase = "clip";
    job.clipId = activeClipId.value || job.clipId;
    job.interrupted = true;
    resumeJob.value = job;
    clipPaused.value = true;
    if (clipTimer) {
      clearTimeout(clipTimer);
      clipTimer = null;
    }
    spiritFloatRef.value?.pauseClipInPlace?.();
    return;
  }

  // TTS：原生 pause，音频进度留在当前位置
  if (speaking.value && !paused.value) {
    job.phase = "tts";
    job.lineIndex = speechIndex.value >= 0 ? speechIndex.value : job.lineIndex || 0;
    if (speechQueue.value.length) job.lines = speechQueue.value.slice();
    job.interrupted = true;
    resumeJob.value = job;
    pause();
    spiritFloatRef.value?.stopLocalSpeech?.();
    return;
  }

  // 浮层侧栏自己问出来的口播（与 App 学习台 TTS 是两路实例）
  if (spiritFloatRef.value?.isLocalSpeaking?.()) {
    job.type = "spirit-local";
    job.phase = "spirit-local";
    job.interrupted = true;
    resumeJob.value = job;
    spiritFloatRef.value.pauseLocalSpeech?.();
    return;
  }

  if (qaSpeaking.value && !qaPaused.value) {
    job.phase = "qa";
    job.interrupted = true;
    resumeJob.value = job;
    askSpaceRef.value?.stopSpeech?.();
    qaSpeaking.value = false;
    qaPaused.value = false;
    return;
  }

  if (classroomSpeaking.value && !classroomPaused.value) {
    job.phase = "classroom";
    job.interrupted = true;
    resumeJob.value = job;
    pptRef.value?.stopAll?.();
    classroomSpeaking.value = false;
    classroomPaused.value = false;
  }
}

function resumeSpiritPlayback() {
  unlockMediaPlayback();

  // 短片从暂停帧继续
  if (clipPlaying.value && clipPaused.value) {
    clipPaused.value = false;
    if (resumeJob.value) resumeJob.value.interrupted = false;
    spiritFloatRef.value?.resumeClipInPlace?.();
    const left = Math.max(800, Number(spiritFloatRef.value?.getClipRemainingMs?.()) || 6000);
    if (clipTimer) clearTimeout(clipTimer);
    clipTimer = setTimeout(() => onAvatarClipEnded({ blocked: false }), left + 400);
    return true;
  }

  // TTS 从暂停进度继续
  if (paused.value) {
    if (resumeJob.value) resumeJob.value.interrupted = false;
    resume();
    return true;
  }

  // 浮层本地口播从暂停点续播
  if (spiritFloatRef.value?.isLocalPaused?.()) {
    if (resumeJob.value) resumeJob.value.interrupted = false;
    return !!spiritFloatRef.value.resumeLocalSpeech?.();
  }

  // 兼容：没有原生暂停态时，按任务重开（短片从头 / 句从当前句）
  const job = resumeJob.value;
  if (!job?.interrupted) return false;
  if (job.phase === "spirit-local") {
    job.interrupted = false;
    return !!spiritFloatRef.value?.resumeLocalSpeech?.();
  }
  job.interrupted = false;

  if (job.phase === "clip" && job.clipId) {
    const clip = getClip(job.clipId);
    if (!clip) {
      resumeJob.value = null;
      return false;
    }
    playAvatarClip(clip, {
      then: () => {
        if (resumeJob.value?.interrupted) return;
        const lines = job.lines?.length ? job.lines : sectionSpeech({ afterClip: clip });
        markResumeJob({
          type: job.type,
          clipId: clip.id,
          lines,
          phase: "tts",
          lineIndex: 0,
          interrupted: false,
        });
        if (lines.length) bindTeachDone(lines, 0);
        else clearResumeJobIfDone();
      },
    });
    return true;
  }

  if (job.lines?.length) {
    markResumeJob({ ...job, phase: "tts", interrupted: false });
    bindTeachDone(job.lines, job.lineIndex || 0);
    return true;
  }

  resumeJob.value = null;
  return false;
}

function playDefaultForView() {
  unlockMediaPlayback();
  if (view.value === "lesson") {
    playSection();
    return;
  }
  if (view.value === "qa") {
    playAvatarClip("G03");
    return;
  }
  if (view.value === "classroom") {
    pptRef.value?.toggleNarration?.();
    return;
  }
  const id = activeClipId.value || greetingClipId();
  const clip = getClip(id);
  if (clip) playAvatarClip(clip);
}

function toggleSpiritPlayback() {
  const live =
    (clipPlaying.value && !clipPaused.value) ||
    (speaking.value && !paused.value) ||
    (qaSpeaking.value && !qaPaused.value) ||
    (classroomSpeaking.value && !classroomPaused.value) ||
    !!spiritFloatRef.value?.isLocalSpeaking?.();
  if (live) {
    softStopSpiritPlayback();
    return;
  }
  if (
    clipPaused.value ||
    paused.value ||
    !!spiritFloatRef.value?.isLocalPaused?.() ||
    resumeJob.value?.interrupted
  ) {
    if (resumeSpiritPlayback()) return;
  }
  playDefaultForView();
}

function stopSpiritExternal() {
  softStopSpiritPlayback();
}

function syncHashFromState() {
  if (suppressHashSync || typeof window === "undefined" || !isLoggedIn.value) return;
  let targetHash = `#${view.value}`;
  if (view.value === "lesson") {
    targetHash = `#lesson/${activeTopicId.value}/${section.value}`;
  } else if (view.value === "classroom") {
    targetHash = `#classroom/${classroomChapterId.value}`;
  } else if (view.value === "review") {
    targetHash = `#review/${reviewTab.value}`;
  }
  // 一律 replace：避免口播时触控板侧滑/浏览器后退打到旧 hash，再被 applyStateFromHash 拉去滚顶停播
  if (window.location.hash !== targetHash) {
    window.history.replaceState(null, "", targetHash);
  }
}

function applyStateFromHash() {
  if (typeof window === "undefined" || !isLoggedIn.value) return;
  const raw = window.location.hash.replace(/^#\/?/, "").trim();
  if (!raw) return;
  const parts = raw.split("/");
  suppressHashSync = true;
  try {
    const head = parts[0];
    if (head === "lesson") {
      const tid = resolveReadyTopicId(parts[1] || store.lastTopicId);
      const sec = parts[2] != null ? clampSection(parts[2], tid) : 0;
      openTopic(tid, { section: sec, speak: false, skipScrollTop: true });
    } else if (head === "classroom" && parts[1] && hasLectureDeck(parts[1])) {
      openClassroom(parts[1]);
    } else if (head === "review") {
      if (parts[1] && ["summary", "wrong", "favorites", "notes"].includes(parts[1])) {
        reviewTab.value = parts[1];
      }
      go("review");
    } else if (["home", "catalog", "qa"].includes(head)) {
      if (head === "qa") openQaSpace();
      else go(head);
    }
  } finally {
    suppressHashSync = false;
  }
}

async function initAuthenticatedSession() {
  const uid = user.value?.id ? String(user.value.id) : "";
  if (!uid || initializedSessionFor === uid) return;
  initializedSessionFor = uid;
  switchStoreUser(uid);
  clearTransientSessionState();
  try {
    health.value = await api.health();
  } catch {
    health.value = null;
  }
  store.lastTopicId = resolveReadyTopicId(store.lastTopicId);
  const prevTopic = activeTopicId.value;
  const nextTopic = resolveReadyTopicId(store.lastTopicId);
  activeTopicId.value = nextTopic;
  if (prevTopic === nextTopic) {
    await loadTopicAssets();
    restoreTopicProgress();
  }
  await refreshAllNotes();
  applyStateFromHash();
  syncHashFromState();
  await nextTick();
  setupHeroObserver();
}

onMounted(async () => {
  updateMobileViewport();
  narrow.addEventListener("change", updateMobileViewport);
  window.addEventListener("resize", updateMobileViewport);
  window.visualViewport?.addEventListener("resize", updateMobileViewport);
  window.addEventListener("hashchange", applyStateFromHash);
  window.addEventListener("popstate", applyStateFromHash);
  await bootstrap();
  try {
    health.value = await api.health();
  } catch {
    health.value = null;
  }
  if (isLoggedIn.value) {
    await initAuthenticatedSession();
  }
});
onUnmounted(() => {
  narrow.removeEventListener("change", updateMobileViewport);
  window.removeEventListener("resize", updateMobileViewport);
  window.visualViewport?.removeEventListener("resize", updateMobileViewport);
  window.removeEventListener("hashchange", applyStateFromHash);
  window.removeEventListener("popstate", applyStateFromHash);
  teardownHeroObserver();
  hardStopAllSpeech();
});

watch(activeTopicId, async () => {
  const topicAtStart = activeTopicId.value;
  const desired =
    pendingSection.value != null ? clampSection(pendingSection.value) : 0;
  pendingSection.value = null;

  caseIndex.value = 0;
  labIndex.value = 0;
  quizIndex.value = 0;
  quizChoice.value = null;
  quizChecked.value = false;
  quizFeedback.value = null;
  quizDone.value = false;
  quizHint.value = "";
  computeResult.value = null;
  caseBrief.value = null;
  computeError.value = "";
  askResult.value = null;
  askError.value = "";
  stepCard.value = null;
  quizItems.value = [];
  lessonReading.value = [];
  lessonReadingSource.value = "";
  topicNotes.value = [];
  question.value = pendingPresetQuestion || "";
  pendingPresetQuestion = "";
  const wantSpeak = pendingSpeakAfterLoad;
  pendingSpeakAfterLoad = false;
  clearClipPhase({ runTeach: false });
  stop();

  section.value = desired;
  askOpen.value = desired === quizSectionIndex.value;
  if (!pendingScrollNote.value) scrollLessonTop();
  syncHashFromState();

  await loadTopicAssets();
  if (activeTopicId.value !== topicAtStart) return;

  restoreTopicProgress();
  if (section.value === desired) {
    askOpen.value = desired === quizSectionIndex.value;
    persistLesson(activeTopicId.value, desired);
  }
  if (pendingScrollNote.value) scrollToPendingNote();
  applyPendingQuizFocus();
  // 目录/首页进讲：资源就绪后再播 LnA + 讲解口播
  if (wantSpeak && view.value === "lesson") playSection();
});

watch([section, caseIndex, reviewTab], () => {
  if (topicReady.value) persistLesson(activeTopicId.value);
  syncHashFromState();
});

watch(view, async (v) => {
  if (v === "lesson" && !pendingScrollNote.value) scrollLessonTop();
  await nextTick();
  setupHeroObserver();
});

watch(
  () => user.value?.id,
  async (uid) => {
    if (!uid) {
      initializedSessionFor = "";
      switchStoreUser("");
      teardownHeroObserver();
      return;
    }
    if (isLoggedIn.value) {
      await initAuthenticatedSession();
    }
  }
);

function scrollLessonTop() {
  nextTick(() => {
    window.scrollTo({ top: 0, left: 0, behavior: "auto" });
    document.documentElement.scrollTop = 0;
    document.body.scrollTop = 0;
    const main = document.querySelector(".main");
    if (main) main.scrollTop = 0;
  });
}

function restoreTopicProgress() {
  const p = store.progress[activeTopicId.value];
  if (p) {
    caseIndex.value = p.caseIndex ?? 0;
    labIndex.value = p.labIndex ?? 0;
  } else {
    caseIndex.value = 0;
    labIndex.value = 0;
  }
}

async function loadTopicAssets() {
  const mySeq = ++topicLoadSeq;
  if (!topicReady.value) {
    stepCard.value = null;
    quizItems.value = [];
    lessonReading.value = [];
    lessonReadingSource.value = "";
    topicNotes.value = [];
    return;
  }
  const mid = methodId.value;
  const bid = bankId.value;
  const [scRes, bankRes, readingRes, notesRes] = await Promise.all([
    api.stepCard(mid).catch(() => null),
    api.listQuiz(bid).catch(() => null),
    api.lessonReading(mid).catch(() => null),
    isLoggedIn.value ? api.listNotes(mid).catch(() => null) : Promise.resolve(null),
  ]);
  // 防止快速切讲时旧讲慢响应覆盖当前讲内容
  if (mySeq !== topicLoadSeq || methodId.value !== mid) return;
  stepCard.value = scRes?.card || null;
  quizItems.value = bankRes?.items || [];
  lessonReading.value = readingRes?.sections || [];
  lessonReadingSource.value = readingRes?.source || "";
  topicNotes.value = notesRes?.items || [];
}

function go(v) {
  if (view.value !== v) hardStopAllSpeech();
  view.value = v;
  if (v !== "lesson") askOpen.value = false;
  if (v === "review") refreshAllNotes();
  scrollLessonTop();
}

const homeAsk = ref("");
const homeAskImage = ref("");
const homeAskImageErr = ref("");
const homeAskFileEl = ref(null);
const qaSeed = ref("");
const qaSeedImage = ref("");
const homeAskPresets = [
  "风险型和不确定型怎么区分？",
  "期望值准则怎么用？",
  "AHP 适合什么问题？",
];

function openQaSpace(seed = "", image = "") {
  hardStopAllSpeech();
  askOpen.value = false;
  qaSeed.value = typeof seed === "string" ? seed.trim() : "";
  qaSeedImage.value = typeof image === "string" ? image.trim() : "";
  view.value = "qa";
  playAvatarClip("G03");
}

function submitHomeAsk() {
  const q = homeAsk.value.trim();
  const image = homeAskImage.value;
  if (!q && !image) return;
  homeAsk.value = "";
  homeAskImage.value = "";
  homeAskImageErr.value = "";
  openQaSpace(q, image);
}

async function onHomeAskImage(e) {
  const file = e?.target?.files?.[0];
  if (e?.target) e.target.value = "";
  if (!file) return;
  homeAskImageErr.value = "";
  if (!isAskImageFile(file)) {
    homeAskImageErr.value = "请选择 JPG / PNG / WebP / GIF";
    return;
  }
  try {
    const { dataUrl } = await fileToAskImage(file);
    homeAskImage.value = dataUrl;
  } catch (err) {
    homeAskImageErr.value = err?.message || "图片处理失败";
  }
}

function clearHomeAskImage() {
  homeAskImage.value = "";
  homeAskImageErr.value = "";
}

function onHomeAskKeydown(e) {
  if (e.isComposing || e.keyCode === 229) return;
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    submitHomeAsk();
  }
}
function onLessonAskKeydown(e) {
  if (e.isComposing || e.keyCode === 229) return;
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    doAsk();
  }
}
function openTopic(id, opts = {}) {
  const hit = resolveTopicRef(id);
  const topicId = hit?.topic?.id || resolveReadyTopicId(id);
  let desiredSection = 0;
  if (opts.ask) desiredSection = quizSectionFor(topicId);
  else if (opts.section != null) desiredSection = clampSection(opts.section, topicId);
  else if (opts.resume) {
    const prev = store.progress[topicId];
    desiredSection = clampSection(prev?.section ?? 0, topicId);
  }
  const same = activeTopicId.value === topicId;
  const alreadyThere =
    view.value === "lesson" &&
    same &&
    section.value === desiredSection &&
    !opts.ask &&
    !opts.question;
  // hash 回放 / 浮层「学习台」重复点进：不要 hardStop + 滚顶，否则口播中会突然跳回页首
  if (alreadyThere && opts.speak === false) {
    store.lastTopicId = topicId;
    return;
  }
  if (alreadyThere && opts.speak !== true) {
    store.lastTopicId = topicId;
    return;
  }

  // 必须在点击同步路径里解锁，否则等讲义加载完再播短片会被浏览器静音拦截
  unlockMediaPlayback();
  // 先停答疑/课件/旧讲口播，再进学习台，避免两路叠音
  hardStopAllSpeech();
  store.lastTopicId = topicId;
  pendingSection.value = desiredSection;
  askOpen.value = !!opts.ask;
  // 默认进讲就播开场短片；hash 恢复 / 笔记跳转 / 追问进做题 传 speak:false
  const wantSpeak = opts.speak !== false && !opts.ask;
  if (opts.question) {
    if (same) question.value = opts.question;
    else pendingPresetQuestion = opts.question;
  }
  if (same) {
    pendingSpeakAfterLoad = false;
    activeTopicId.value = topicId;
    view.value = "lesson";
    section.value = clampSection(pendingSection.value, topicId);
    pendingSection.value = null;
    if (section.value === quizSectionIndex.value) askOpen.value = true;
    persistLesson(topicId);
    if (!opts.skipScrollTop) scrollLessonTop();
    if (wantSpeak) playSection();
  } else {
    pendingSpeakAfterLoad = wantSpeak;
    activeTopicId.value = topicId;
    view.value = "lesson";
    persistLesson(
      topicId,
      askOpen.value ? quizSectionFor(topicId) : clampSection(opts.section ?? 0, topicId)
    );
  }
}
function useAskSuggestion(q) {
  question.value = q;
  nextTick(() => {
    const el = askInputEl.value;
    if (!el) return;
    el.focus();
    const len = el.value.length;
    el.setSelectionRange(len, len);
  });
}
function openAsk(preset) {
  if (mobileUI.value && view.value === "lesson") {
    if (preset) question.value = preset;
    mobileAskTopic.value = lessonParts.value[section.value] || "本讲";
    mobileAsk.value = true;
    nextTick(() => {
      if (askDialogEl.value && !askDialogEl.value.open) askDialogEl.value.showModal();
    });
    return;
  }
  if (preset) question.value = preset;
  const id = resolveReadyTopicId(store.lastTopicId || activeTopicId.value || "lecture_ch2");
  if (view.value !== "lesson") openTopic(id, { section: quizSectionFor(id), ask: true });
  else {
    if (section.value !== quizSectionIndex.value) gotoSection(quizSectionIndex.value, { speak: false });
    askOpen.value = true;
  }
  // P2：点了「课中追问」要把提问框带到眼前并聚焦，否则用户以为没反应
  nextTick(() => {
    if (preset) useAskSuggestion(preset);
    const el = askInputEl.value;
    if (el) {
      el.scrollIntoView({ block: "center", behavior: "smooth" });
      el.focus({ preventScroll: true });
    }
  });
}
/** 台内切段：丢掉待接的短片后讲解，停 TTS/短片（不含答疑空间/课件全屏） */
function stopLessonSpeech() {
  pendingSpeakAfterLoad = false;
  resumeJob.value = null;
  clipPaused.value = false;
  clearClipPhase({ runTeach: false });
  stop();
}

function gotoSection(i, { speak = true } = {}) {
  const next = clampSection(i);
  const changed = next !== section.value;
  // 讲解到一半切到案例/决策现场等：先结束当前再播新段
  if (changed || speak) stopLessonSpeech();
  section.value = next;
  askOpen.value = section.value === quizSectionIndex.value;
  scrollLessonTop();
  if (speak) playSection();
}

function sectionSpeech({ afterClip = null } = {}) {
  const t = current.value?.topic;
  if (!t) return [];
  const skipOpen = !!afterClip; // 开场短片已说过，正式讲解从正文起
  if (section.value === 0) {
    const lines = [];
    if (!skipOpen) lines.push(stepCard.value?.speak_intro || `欢迎学习${t.title}。`);
    const story = overviewStory.value;
    if (story?.length) lines.push(...story);
    else lines.push(t.desc);
    if (lessonReading.value?.length) {
      lines.push("下面按课程讲义讲解。");
      lessonReading.value.slice(0, 2).forEach((sec) => {
        const title = readingTitleForSpeak(sec.title);
        const body = readingBodyForSpeak(sec.text, { maxLen: 220, omitTitle: title });
        if (title) lines.push(title);
        if (body) lines.push(body);
      });
    }
    const details = overviewDetails.value;
    if (details?.length) {
      lines.push("本讲提纲如下。");
      details.forEach((d, i) => {
        lines.push(`第${i + 1}部分：${d.title}。`);
        (d.points || []).forEach((p) => lines.push(p));
      });
    } else {
      const steps = stepCard.value?.steps || [];
      lines.push(...steps.map((s, i) => `第${i + 1}步：${s}`));
    }
    lines.push(
      hasComputeLab.value
        ? "讲解结束后，可以先看案例说明，再进决策现场自己选一次，然后去做小测答疑。"
        : "讲解结束后，可以进入案例对照教材规则，再去做小测答疑。"
    );
    return lines;
  }
  if (section.value === CASE_SECTION) {
    const c = activeStory.value;
    const lines = [];
    if (!skipOpen) lines.push(`现在进入案例，对照教材规则巩固「${t.title}」。`);
    else lines.push(`对照教材规则，巩固「${t.title}」。`);
    if (c) {
      lines.push(c.title, c.intro);
      lines.push("本段只做案例说明，不改参数。");
      if (hasComputeLab.value) lines.push("看完说明后，可以去决策现场自己做一次决策。");
    } else {
      lines.push("本讲暂无案例，可以回到讲解或去做小测。");
    }
    return lines;
  }
  if (section.value === labSectionIndex.value) {
    const c = activeLab.value;
    const lines = [];
    if (!skipOpen) {
      lines.push(`现在进入决策现场。先看清眼前的情景，再选一个方案。正在学「${t.title}」。`);
    } else {
      lines.push("先看清眼前的情景，再选一个方案。");
    }
    if (c) {
      lines.push(c.title, c.intro);
      if (c.play?.story) {
        lines.push(
          c.play.scene?.setting || "这里分两屏：先看清情景和数字再选，再看怎么算。",
          "先凭直觉选一个；下一屏的数字以计算结果为准。"
        );
      } else if (c.play?.guessFirst) {
        lines.push("先选一个方案，再看计算结果。有的现场还可以拖概率，看最优会不会变。");
      } else if (c.computeKind === "madm") {
        lines.push("你可以改属性权重，或在加权和、加权积、TOPSIS 之间切换，看排序会不会变。数字以计算结果为准。");
      } else {
        lines.push("你可以改概率或收益，点计算看最优方案会不会变。数字以计算结果为准。");
      }
    } else {
      lines.push("本讲暂无决策现场，可以回到案例或去做小测。");
    }
    return lines;
  }
  const quizLines = [];
  if (!skipOpen) {
    quizLines.push(`现在进入做题答疑：做一道练习，检验你是否掌握${t.title}。`);
  } else {
    quizLines.push(`做一道练习，检验你是否掌握${t.title}。`);
  }
  quizLines.push("不会的题目可以直接追问；答错会进入错题记录；答对也可收入星标题目。");
  return quizLines;
}

function resolveSectionClip() {
  return clipForLessonSection({
    section: section.value,
    topicId: activeTopicId.value,
    caseId: section.value === labSectionIndex.value ? activeLab.value?.id || "" : "",
    caseSection: CASE_SECTION,
    labSection: labSectionIndex.value,
    quizSection: quizSectionIndex.value,
  });
}

/** 播放一条短片；ended / 超时后执行 then */
function playAvatarClip(clipOrId, { then = null } = {}) {
  const clip = typeof clipOrId === "string" ? getClip(clipOrId) : clipOrId;
  if (!clip?.id) {
    then?.();
    return;
  }
  // 不要先清空 activeClipId，否则 src 会闪回问候片再切到目标成片，容易拆掉 video
  if (clipTimer) {
    clearTimeout(clipTimer);
    clipTimer = null;
  }
  pendingTeachAfterClip = null;
  stop();
  clipEndedBlocked = false;
  clipPaused.value = false;
  const needRetrigger = clipPlaying.value && activeClipId.value === clip.id;
  activeClipId.value = clip.id;
  clipCaption.value = clip.text || "";
  pendingTeachAfterClip = () => {
    then?.();
  };
  if (needRetrigger) {
    // 同短片重播：同一 tick 内 true→false→true 会被合并，需 nextTick 才能再次触发 play
    clipPlaying.value = false;
    nextTick(() => {
      if (activeClipId.value !== clip.id) return;
      clipPlaying.value = true;
    });
  } else {
    clipPlaying.value = true;
  }
  // 以 video @ended 为主；超时当「未出声」兜底，避免干等且补念短片原文
  clipTimer = setTimeout(
    () => onAvatarClipEnded({ blocked: true }),
    Math.round(estimateClipMs(clip.text) * 1.85) + 2500
  );
}

/** 按序播多条短片，全部结束后 then */
function playClipChain(ids, then = null) {
  const queue = (ids || []).map((id) => getClip(id)).filter(Boolean);
  const step = () => {
    if (!queue.length) {
      then?.();
      return;
    }
    const next = queue.shift();
    playAvatarClip(next, { then: step });
  };
  step();
}

function startClipThenTeach(clip) {
  const lines = sectionSpeech({ afterClip: clip });
  // 短片播放期间预热全部讲解句（desk_map 直出 URL，不再逐句等 POST）
  prefetchLines(lines);
  markResumeJob({
    type: "section",
    clipId: clip.id,
    lines,
    phase: "clip",
    lineIndex: 0,
    interrupted: false,
  });
  playAvatarClip(clip, {
    then: () => {
      if (resumeJob.value?.interrupted) return;
      // 短片没出声（自动播放被拦 / 节点被拆 / 超时）：用 TTS 补念开场句
      const teachLines =
        clipEndedBlocked && clip?.text ? [clip.text, ...lines] : lines;
      clipEndedBlocked = false;
      prefetchLines(teachLines);
      markResumeJob({
        type: "section",
        clipId: clip.id,
        lines: teachLines,
        phase: "tts",
        lineIndex: 0,
        interrupted: false,
      });
      if (teachLines.length) bindTeachDone(teachLines, 0);
      else clearResumeJobIfDone();
    },
  });
}

function playSection() {
  unlockMediaPlayback();
  const clip = resolveSectionClip();
  if (clip?.text) {
    startClipThenTeach(clip);
    return;
  }
  clearClipPhase({ runTeach: false });
  const lines = sectionSpeech();
  prefetchLines(lines);
  markResumeJob({
    type: "section",
    clipId: "",
    lines,
    phase: "tts",
    lineIndex: 0,
    interrupted: false,
  });
  if (lines.length) bindTeachDone(lines, 0);
  else clearResumeJobIfDone();
}
function onPause() {
  pause();
}
function onResume() {
  resume();
}
function prevSection() {
  if (section.value > 0) gotoSection(section.value - 1);
}
function nextSection() {
  if (section.value < quizSectionIndex.value) gotoSection(section.value + 1);
}
function changeStoryCase() {
  caseIndex.value = (caseIndex.value + 1) % Math.max(storyCases.value.length, 1);
  caseBrief.value = null;
}
function selectStoryCase(idx) {
  const n = storyCases.value.length;
  if (!n) return;
  const target = Number(idx);
  if (!Number.isInteger(target) || target < 0 || target >= n) return;
  caseIndex.value = target;
  caseBrief.value = null;
}
function changeLabCase() {
  labIndex.value = (labIndex.value + 1) % Math.max(labCases.value.length, 1);
  computeResult.value = null;
  caseBrief.value = null;
  computeError.value = "";
}
function selectLabCase(idx) {
  const n = labCases.value.length;
  if (!n) return;
  const target = Number(idx);
  if (!Number.isInteger(target) || target < 0 || target >= n) return;
  labIndex.value = target;
  computeResult.value = null;
  caseBrief.value = null;
  computeError.value = "";
  const clip = clipForLabCase(labCases.value[target]?.id);
  if (clip && section.value === labSectionIndex.value) playAvatarClip(clip);
}
function goLabFromCase(caseId) {
  const i = labCases.value.findIndex((c) => c.id === caseId);
  if (i >= 0) labIndex.value = i;
  gotoSection(labSectionIndex.value, { speak: false });
  const clip = clipForLabCase(caseId);
  if (clip) playAvatarClip(clip);
}

function onLabSpeak(payload) {
  // 新格式：{ clips: ['G05','G06'], lines: [...] }
  if (payload && typeof payload === "object" && !Array.isArray(payload)) {
    const clips = Array.isArray(payload.clips) ? payload.clips : [];
    const lines = Array.isArray(payload.lines) ? payload.lines.filter(Boolean) : [];
    if (clips.length) {
      playClipChain(clips, () => {
        if (lines.length) speakLines(lines);
      });
      return;
    }
    if (lines.length) speakLines(lines);
    return;
  }
  const list = Array.isArray(payload) ? payload.filter(Boolean) : [];
  if (list.length) speakLines(list);
}

function formatQuizOptions(options) {
  if (!options || typeof options !== "object") return "";
  return Object.keys(options)
    .sort()
    .map((key) => `${key}. ${options[key]}`)
    .join("\n");
}

/** 做题页追问时附上当前题，聊天记录里仍只显示学生原话。未交卷不泄露答案。 */
function quizAskContext() {
  if (section.value !== quizSectionIndex.value || quizDone.value) return "";
  const item = currentQuiz.value;
  if (!item || item.type !== "choice" || !item.question) return "";
  const lines = ["【当前小测】", `题干：${item.question}`];
  const opts = formatQuizOptions(item.options);
  if (opts) lines.push("选项：", opts);
  if (!quizChecked.value || !quizFeedback.value) {
    lines.push("学生尚未提交。可以讲题意，不要直接说出正确选项。");
    return lines.join("\n");
  }
  const choice = quizChoice.value;
  const chosenText = choice ? `${choice}. ${item.options?.[choice] ?? ""}` : "（未记录）";
  const right = quizFeedback.value.answer;
  const rightText = right ? `${right}. ${item.options?.[right] ?? ""}` : "（未知）";
  lines.push(`学生选择：${chosenText}`);
  lines.push(quizFeedback.value.correct ? "判定：正确" : "判定：不正确");
  lines.push(`正确选项：${rightText}`);
  const reason = String(quizFeedback.value.reason || "").trim();
  if (reason) lines.push(`教材错因：${reason}`);
  lines.push(
    "若学生是在问这道题、错因或某个选项，必须依据以上事实讲解，不要说没看到题目或作答，也不要改写选项与对错。若学生问的是别的概念，按问题本身回答即可。"
  );
  return lines.join("\n");
}

function withQuizContext(q) {
  const context = quizAskContext();
  if (!context) return q;
  const sep = "\n\n";
  const room = 2000 - q.length - sep.length;
  if (room < 80) return q;
  const clipped = context.length > room ? context.slice(0, room) : context;
  return `${q}${sep}${clipped}`;
}

async function doAsk() {
  const q = question.value.trim();
  if (!q || askLoading.value || !backendOk.value) return;
  const topicAtAsk = activeTopicId.value;
  const history = (chatsByTopic.value[topicAtAsk] || [])
    .slice(-6)
    .map((m) => ({ role: m.role, text: m.text }));
  askLoading.value = true;
  askError.value = "";
  pushTopicChat(topicAtAsk, { role: "user", text: q });
  question.value = "";
  try {
    const res = await api.ask(withQuizContext(q), methodId.value, {
      section: section.value,
      sectionLabel: lessonParts.value[section.value],
      history,
    });
    askResult.value = res;
    pushTopicChat(topicAtAsk, {
      role: "assistant",
      text: res.answer,
      sources: res.sources,
      topic: current.value?.topic?.title,
    });
    askOpen.value = true;
  } catch (e) {
    popLastUserChat(topicAtAsk, q);
    askError.value = e.message || String(e);
    if (!question.value.trim()) question.value = q;
  } finally {
    askLoading.value = false;
  }
}

function speakAsk() {
  if (askResult.value?.answer) speakText(clipForSpeak(askResult.value.answer, 280));
}

const choiceQuizzes = computed(() => quizItems.value.filter((x) => x.type === "choice"));
const currentQuiz = computed(() => {
  const list = choiceQuizzes.value;
  if (!list.length) return quizItems.value[0] || null;
  return list[quizIndex.value % list.length];
});
const currentQuizFavorited = computed(() => {
  const q = currentQuiz.value;
  if (!q) return false;
  return isFavorite(activeTopicId.value, q.id, q.question);
});

function applyPendingQuizFocus() {
  const qid = pendingQuizFocusId;
  if (!qid) return;
  pendingQuizFocusId = "";
  const list = choiceQuizzes.value;
  const idx = list.findIndex((x) => x.id === qid);
  if (idx < 0) return;
  quizDone.value = false;
  quizIndex.value = idx;
  resetQuiz();
}

function toggleCurrentFavorite() {
  const item = currentQuiz.value;
  if (!item || item.type !== "choice") return;
  toggleFavorite({
    topic: activeTopicId.value,
    questionId: item.id,
    question: item.question,
    bankId: bankId.value,
    methodId: methodId.value,
    options: item.options || null,
  });
}

function favoriteTopicTitle(topicRef) {
  const hit = resolveTopicRef(topicRef);
  return hit?.topic?.title || topicRef || "未知讲次";
}

async function submitQuiz() {
  const item = currentQuiz.value;
  if (!item || item.type !== "choice") return;
  if (quizChoice.value == null) {
    quizHint.value = "请先选择一个选项";
    return;
  }
  if (quizSubmitting.value || quizChecked.value) return;
  quizSubmitting.value = true;
  quizHint.value = "";
  let fb;
  try {
    fb = await api.grade({
      question_id: item.id,
      method_id: bankId.value,
      choice: quizChoice.value,
    });
  } catch (e) {
    quizHint.value = e?.message || "判分失败，请稍后重试";
    return;
  } finally {
    quizSubmitting.value = false;
  }
  quizFeedback.value = fb;
  quizChecked.value = true;
  // 按唯一题目 ID 统计本讲已答题数，防止「重做本题」刷爆进度条
  recordQuizAnswer(activeTopicId.value, item.id, choiceQuizzes.value.length, {
    section: clampSection(section.value),
    lessonMode: "practice",
    caseIndex: caseIndex.value,
  });
  if (!fb.correct) {
    const rightKey = fb.answer ?? item.answer;
    addWrong({
      topic: activeTopicId.value,
      questionId: item.id,
      question: item.question,
      chosen: `${quizChoice.value}. ${item.options?.[quizChoice.value] ?? ""}`,
      correct: rightKey ? `${rightKey}. ${item.options?.[rightKey] ?? ""}` : "",
      reason: fb.reason || item.reason || "",
    });
  }
  const followLines = fb.correct
    ? [
        ...(fb.speak || []),
        nextReady.value
          ? `这题过了。可以继续学习${nextReady.value.title}，或再练一题。`
          : "这题过了。可以再练一题巩固。",
      ]
    : [
        ...(fb.speak || []),
        "建议不要离开这个知识点。按教材步骤卡把这道题再听一遍。",
      ];
  playAvatarClip(fb.correct ? "G10" : "G11", {
    then: () => speakLines(followLines),
  });
}

function resetQuiz() {
  quizHint.value = "";
  quizChoice.value = null;
  quizChecked.value = false;
  quizFeedback.value = null;
}

let nextQuizLock = 0;
function nextQuiz() {
  const n = choiceQuizzes.value.length;
  if (!n) return;
  // 防抖：同 tick / 快速连点只前进一题
  const now = Date.now();
  if (now - nextQuizLock < 300) return;
  nextQuizLock = now;
  if (quizIndex.value >= n - 1) {
    quizDone.value = true;
    return;
  }
  quizIndex.value += 1;
  quizHint.value = "";
  resetQuiz();
}

/** 从完成态重新开始本讲练习 */
function restartQuiz() {
  quizDone.value = false;
  quizIndex.value = 0;
  quizHint.value = "";
  resetQuiz();
}

function reteachWrong() {
  askOpen.value = false;
  gotoSection(0, { speak: false });
  speakLines([
    "我们回到讲解，按教材步骤把这道题再过一遍。",
    ...(stepCard.value?.steps || []),
    quizFeedback.value?.reason || "对照步骤，看哪一步判断反了。",
  ]);
}

/** 复习本：回到对应知识点的「讲解」段，并带上错因提示 */
function openWrongReteach(w) {
  const hit = resolveTopicRef(w?.topic);
  if (!hit) {
    go("catalog");
    return;
  }
  const reason = w?.reason || "";
  const q = w?.question || "";
  openTopic(hit.topic.id, {
    section: 0,
    ask: false,
    speak: false,
    question: q ? `请按教材步骤重讲这道错题：${q}${reason ? `。错因提示：${reason}` : ""}` : undefined,
  });
  // openTopic 异步切课后再口播；短延迟等步骤卡加载
  setTimeout(() => {
    speakLines([
      "我们回到这道错题对应的知识点，先按讲解把概念理清。",
      reason || "对照正确选项，看哪一步判断反了。",
      "听完讲解后，可以再去做题答疑巩固。",
    ]);
  }, 600);
}

/** 星标本：回到对应讲的做题段，并尽量定位到该题 */
function openFavoriteQuiz(fav) {
  const hit = resolveTopicRef(fav?.topic);
  if (!hit) {
    go("catalog");
    return;
  }
  const topicId = hit.topic.id;
  pendingQuizFocusId = fav?.questionId || "";
  const quizSec = quizSectionFor(topicId);
  const same = activeTopicId.value === topicId && view.value === "lesson";
  openTopic(topicId, {
    section: quizSec,
    ask: false,
    speak: false,
  });
  if (same) {
    // 同讲已加载：直接定位；异讲等 watch(activeTopicId) 里 applyPendingQuizFocus
    nextTick(() => applyPendingQuizFocus());
  }
}

function unfavoriteFromReview(fav) {
  removeFavorite(fav);
}

function removeWrongFromReview(w) {
  removeWrong(w);
}

function starWrongFromReview(w) {
  if (!w) return;
  addFavorite({
    topic: w.topic,
    questionId: w.questionId,
    question: w.question,
    options: w.options || null,
  });
}

function wrongIsStarred(w) {
  return isFavorite(w?.topic, w?.questionId, w?.question);
}

function sectionAskPreset() {
  if (section.value === quizSectionIndex.value && currentQuiz.value && !quizDone.value) {
    if (quizChecked.value && quizFeedback.value && !quizFeedback.value.correct) {
      return "这道题为什么会错？请对照我的选项和正确选项说明。";
    }
    if (quizChecked.value && quizFeedback.value?.correct) {
      return "请按教材步骤再讲一遍这道题为什么这样选。";
    }
    return `这道题在考什么？先不要公布答案。题干：${currentQuiz.value.question}`;
  }
  if (
    (section.value === CASE_SECTION || section.value === labSectionIndex.value) &&
    activeCase.value
  ) {
    return caseAskPreset.value;
  }
  if (activeCase.value && (caseBrief.value || computeResult.value)) return caseAskPreset.value;
  return hint.value.askDemo;
}

function runCoach(run) {
  if (run === "practice" || run === "quiz") gotoSection(quizSectionIndex.value);
  else if (run === "lab") gotoSection(labSectionIndex.value >= 0 ? labSectionIndex.value : CASE_SECTION);
  else if (run === "case") gotoSection(CASE_SECTION);
  else if (run === "teach") gotoSection(0);
  else if (run === "play") playSection();
  else if (run === "ask") openAsk(sectionAskPreset());
  else if (run === "ask-compute") openAsk(sectionAskPreset());
  else if (run === "change-case") {
    if (section.value === labSectionIndex.value) changeLabCase();
    else changeStoryCase();
  }
  else if (run === "next-topic" && nextReady.value) openTopic(nextReady.value.id, { section: 0 });
  else if (run === "retry-quiz") {
    if (choiceQuizzes.value.length > 1) nextQuiz();
    else resetQuiz();
  }
  else if (run === "reteach") reteachWrong();
  else if (run === "review") {
    reviewTab.value = "wrong";
    go("review");
  }
}

</script>

<template>
  <div v-if="!authReady" class="boot-screen">正在恢复登录状态…</div>
  <LandingView
    v-else-if="!isLoggedIn && authStage === 'landing'"
    @login="authStage = 'login'"
  />
  <LoginView
    v-else-if="!isLoggedIn"
    :do-login="login"
    :do-register="register"
    @back="authStage = 'landing'"
  />
  <template v-else>
  <PptClassroom
    v-if="view === 'classroom' && activeDeck"
    ref="pptRef"
    :deck="activeDeck"
    @back="leaveClassroom"
    @open-topic="(id) => openTopic(id)"
    @speech="onClassroomSpeech"
  >
    <template v-if="mobileUI" #mobile-assistant>
      <button class="mobile-spirit-toggle" type="button" :aria-pressed="mobileSpiritEnabled" aria-label="显示悬浮知知"
        @click="setMobileSpirit(!mobileSpiritEnabled)">知知</button>
    </template>
  </PptClassroom>
  <div v-else class="shell" :class="{ 'mobile-qa': view === 'qa' }"
    :style="viewportHeight ? { '--mobile-visible-height': viewportHeight + 'px' } : null">
    <aside class="sidebar desktop-only" :class="{ collapsed: sidebarCollapsed }">
      <div class="brand">
        <div class="brand-mark">知</div>
        <div class="brand-copy">
          <div class="brand-text">{{ course.assistant }}</div>
          <div class="brand-sub">决策理论与方法</div>
        </div>
        <button
          class="sidebar-toggle"
          type="button"
          :title="sidebarCollapsed ? '展开侧栏' : '收起侧栏'"
          :aria-label="sidebarCollapsed ? '展开侧栏' : '收起侧栏'"
          :aria-expanded="!sidebarCollapsed"
          @click="toggleSidebar"
        >
          {{ sidebarCollapsed ? "›" : "‹" }}
        </button>
      </div>
      <button
        class="nav-item"
        :class="{ active: view === 'home' }"
        type="button"
        title="首页"
        aria-label="首页"
        @click="go('home')"
      >
        <span class="nav-short">首</span>
        <span class="nav-label">首页</span>
      </button>
      <button
        class="nav-item"
        :class="{ active: view === 'catalog' || view === 'lesson' }"
        type="button"
        title="课程学习"
        aria-label="课程学习"
        @click="go('catalog')"
      >
        <span class="nav-short">课</span>
        <span class="nav-label">课程学习</span>
      </button>
      <button
        class="nav-item"
        :class="{ active: view === 'qa' }"
        type="button"
        title="答疑空间"
        aria-label="答疑空间"
        @click="openQaSpace()"
      >
        <span class="nav-short">问</span>
        <span class="nav-label">答疑空间</span>
      </button>
      <button
        v-if="view === 'lesson'"
        class="nav-item"
        type="button"
        title="课中追问"
        aria-label="课中追问"
        @click="openAsk()"
      >
        <span class="nav-short">追</span>
        <span class="nav-label">课中追问</span>
      </button>
      <button
        class="nav-item"
        :class="{ active: view === 'review' }"
        type="button"
        title="复习与记录"
        aria-label="复习与记录"
        @click="go('review')"
      >
        <span class="nav-short">记</span>
        <span class="nav-label">复习与记录</span>
      </button>

      <div class="sidebar-bottom">
        <div class="user-mini">
          <div class="user-icon" :title="user?.display_name || user?.username || '学生'">
            {{ (user?.display_name || user?.username || "学").slice(0, 1) }}
          </div>
          <div class="user-meta">
            {{ user?.display_name || user?.username || "学生" }}
            <small>@{{ user?.username }} · <button type="button" class="logout-link" @click="handleLogout">退出</button></small>
          </div>
        </div>
        <button
          v-if="sidebarCollapsed"
          type="button"
          class="collapsed-logout"
          title="退出登录"
          aria-label="退出登录"
          @click="handleLogout"
        >
          退出
        </button>
      </div>
    </aside>

    <header class="m-app-header mobile-only">
      <div class="m-brand">
        <div class="brand-mark">知</div>
        <div class="m-brand-text">
          <strong>知序 AI</strong>
          <small>{{ view === "lesson" ? current?.topic?.title || "学习中" : crumb }}</small>
        </div>
      </div>
      <div class="mobile-header-actions">
        <button class="mobile-spirit-toggle" type="button" :aria-pressed="mobileSpiritEnabled" aria-label="显示悬浮知知"
          @click="setMobileSpirit(!mobileSpiritEnabled)">知知</button>
        <button class="m-user-chip" type="button" @click="handleLogout" title="退出登录" aria-label="退出登录">
          {{ (user?.display_name || user?.username || "学").slice(0, 1) }}
        </button>
      </div>
    </header>

    <main class="main">
      <div v-if="view !== 'home'" class="topbar desktop-only" :class="{ slim: view === 'qa' }">
        <div class="breadcrumb">{{ crumb }}</div>
      </div>
      <div class="m-status-bar mobile-only">
        <span>{{ user?.display_name || user?.username }}</span>
      </div>

      <div class="content" :class="{ 'home-mode': view === 'home', 'qa-mode': view === 'qa' }">
        <!-- QA（KeepAlive 保持会话，切页不丢对话） -->
        <KeepAlive>
          <AskSpace
            v-if="view === 'qa'"
            ref="askSpaceRef"
            :backend-ok="backendOk"
            :seed-question="qaSeed"
            :seed-image="qaSeedImage"
            :user-id="user?.id || user?.username || ''"
            @back="go('home')"
            @open-topic="(id) => openTopic(id)"
            @seed-consumed="qaSeed = ''; qaSeedImage = ''"
            @speech="onQaSpeech"
          />
        </KeepAlive>

        <!-- HOME -->
        <template v-if="view === 'home'">
          <div class="home-screen">
            <section class="hero hero-compact">
              <div class="hero-glow" aria-hidden="true" />
              <div class="hero-copy">
                <div class="hero-brand">
                  <span class="hero-mark">知</span>
                  <strong>知序 AI</strong>
                </div>
                <p class="hero-eyebrow desktop-only">{{ homeContinue.eyebrow }}</p>
                <p class="hero-eyebrow mobile-only">按自己的节奏学</p>
                <h1 class="desktop-only">{{ homeContinue.headline }}</h1>
                <h1 class="mobile-only">{{ homeContinue.title }}</h1>
                <div class="hero-buttons">
                  <button class="btn" type="button" @click="go('catalog')"><span class="desktop-only">开始学习</span><span class="mobile-only">查看全部课程</span></button>
                  <div class="hero-continue">
                    <button
                      class="btn btn-primary"
                      type="button"
                      @click="openTopic(homeContinue.topicId, { resume: true })"
                    >
                      {{ mobileUI && !store.progress[homeContinue.topicId] ? "开始本讲 →" : "继续学习 →" }}
                     </button>
                    <span class="hero-continue-from desktop-only">从「{{ homeContinue.continueFrom }}」继续</span>
                     <span class="hero-continue-from mobile-only">{{ store.progress[homeContinue.topicId] ? `上次学到 · ${["讲解", "案例 / 实验台", "做题答疑"][clampSection(store.progress[homeContinue.topicId].section)]}` : "从讲解开始，读完可以做题或提问" }}</span>
                  </div>
                </div>
              </div>
              <div ref="heroArtEl" class="hero-art">
                <AvatarPanel
                  ref="homeAvatarRef"
                  compact
                  :speaking="speaking"
                  :paused="paused"
                  :line="currentLine || getClip(greetingClipId())?.text || '你好，我是知知。'"
                  :supported="supported"
                  section-label="首页"
                  engine-label="知知问候短片"
                  @play="playHomeGreeting"
                  @pause="onPause"
                  @resume="onResume"
                  @stop="stopHomeGreeting"
                  @prev="playHomeGreeting"
                  @next="playHomeGreeting"
                />
              </div>
            </section>

            <section class="home-ask" aria-label="向知知提问">
              <div class="home-ask-greet">
                <span class="home-ask-mark">知</span>
                <h2>你好，想问知知什么？</h2>
              </div>
              <form class="home-ask-box" @submit.prevent="submitHomeAsk">
                <div v-if="homeAskImage" class="home-ask-attach">
                  <img :src="homeAskImage" alt="待发送图片" />
                  <button class="home-ask-attach-clear" type="button" aria-label="移除图片" @click="clearHomeAskImage">×</button>
                </div>
                <p v-if="homeAskImageErr" class="home-ask-image-err">{{ homeAskImageErr }}</p>
                <textarea
                  v-model="homeAsk"
                  rows="1"
                  placeholder="给知知发送问题，也可贴课件截图…"
                  aria-label="输入问题"
                  @keydown="onHomeAskKeydown"
                />
                <div class="home-ask-bar">
                  <span class="home-ask-tag">全课答疑</span>
                  <input
                    ref="homeAskFileEl"
                    class="sr-only"
                    type="file"
                    accept="image/jpeg,image/png,image/webp,image/gif,.jpg,.jpeg,.png,.webp,.gif"
                    @change="onHomeAskImage"
                  />
                  <button
                    class="home-ask-attach-btn"
                    type="button"
                    title="上传图片"
                    aria-label="上传图片"
                    :disabled="!backendOk"
                    @click="homeAskFileEl?.click()"
                  >
                    图
                  </button>
                  <button
                    class="home-ask-send"
                    type="submit"
                    :disabled="(!homeAsk.trim() && !homeAskImage) || !backendOk"
                    title="发送并进入答疑空间"
                  >
                    ↑
                  </button>
                </div>
              </form>
              <div class="home-ask-presets">
                <button
                  v-for="q in homeAskPresets"
                  :key="q"
                  class="chip"
                  type="button"
                  @click="openQaSpace(q)"
                >
                  {{ q }}
                </button>
              </div>
            </section>
          </div>
        </template>

        <!-- CATALOG：一讲一个学习台入口 -->
        <template v-else-if="view === 'catalog'">
          <div class="catalog-head">
            <h1 class="h1">课程学习</h1>
            <p class="tiny" style="margin: 8px 0 0">每讲一个学习台，连续学完本讲再进课件或练习。</p>
          </div>

          <div class="catalog-topics-head">
            <h2 class="h2">各讲学习台</h2>
            <div class="search">
              <span>⌕</span>
              <input v-model="search" placeholder="搜索关键词..." aria-label="搜索关键词" />
            </div>
          </div>

          <div v-if="!catalogLectures.length" class="card empty-search">
            <p>没有匹配「{{ search }}」的讲次。</p>
            <button class="btn btn-small" type="button" @click="search = ''">清空搜索</button>
          </div>
          <div v-else class="topic-grid lecture-desk-grid">
            <article v-for="lec in catalogLectures" :key="lec.topicId" class="card topic-card">
              <div class="topic-card-top">
                <span class="pill">整讲</span>
                <span class="tiny" v-if="isLectureDone(lec.topicId)">已学完</span>
                <span class="tiny" v-else-if="store.progress[lec.topicId]">学习中</span>
              </div>
              <div class="tiny" style="margin-top: 10px">{{ lec.chapterTitle }}</div>
              <h3>{{ lec.title }}</h3>
              <p>{{ lec.desc }}</p>
              <ul v-if="lec.outline?.length" class="lecture-outline-preview">
                <li v-for="(item, i) in lec.outline" :key="i">{{ item }}</li>
              </ul>
              <div class="progress-track" v-if="store.progress[lec.topicId]">
                <div class="progress-fill" :style="{ width: lectureProgress(lec.topicId) + '%' }" />
              </div>
              <div class="topic-card-footer">
                <button
                  v-if="hasLectureDeck(lec.chapterId)"
                  class="btn btn-small btn-soft"
                  type="button"
                  @click="openClassroom(lec.chapterId)"
                >
                  课件
                </button>
                <button class="btn btn-primary btn-small" type="button" @click="openTopic(lec.topicId)">
                  {{ isLectureDone(lec.topicId) ? "再学一遍" : store.progress[lec.topicId] ? "继续本讲" : "进入学习台" }}
                </button>
              </div>
            </article>
          </div>
        </template>

        <!-- LESSON -->
        <template v-else-if="view === 'lesson'">
          <div class="workspace-header">
            <button class="btn mobile-only mobile-back" type="button" @click="go('catalog')">‹ 返回目录</button>
            <div>
              <div class="eyebrow">课程学习 · 整讲学习台</div>
              <h1 class="h1">
                {{ current?.chapter?.title || current?.topic?.title }}
                <HintTip v-if="current?.topic?.desc" :text="current.topic.desc" />
              </h1>
            </div>
            <div class="workspace-actions">
              <div class="step-dots" role="tablist" aria-label="学习阶段">
                <button
                  v-for="(name, i) in lessonParts"
                  :key="i"
                  class="step-dot"
                  :class="{ active: section === i, done: section > i }"
                  type="button"
                  role="tab"
                  :aria-selected="section === i"
                  :title="name"
                  :aria-label="name"
                  @click="gotoSection(i)"
                >
                  <span class="num">{{ i + 1 }}</span>
                  <span class="step-dot-label">{{ name }}</span>
                </button>
              </div>
              <button class="btn desktop-only" type="button" @click="go('catalog')">返回目录</button>
            </div>
          </div>

          <div v-if="!topicReady" class="card" style="padding: 24px">
            <h3>该知识点内容建设中</h3>
            <button class="btn btn-primary" type="button" @click="go('catalog')">去知识点目录</button>
          </div>

          <div v-else class="workspace-main">
            <section class="card lesson-card">
              <!-- 讲解：知识库正文为主，提纲为辅 -->
              <div class="lesson-body" v-if="section === 0">
                <h2>本讲讲解</h2>
                <template v-if="overviewStory.length">
                  <p v-for="(para, i) in overviewStory" :key="'intro-' + i" class="intro-plain">{{ para }}</p>
                </template>
                <p v-else class="intro-plain">{{ current.topic.desc }}</p>

                <details class="outline-fold" open>
                  <summary>本讲提纲</summary>
                  <ol v-if="current.topic.outline?.length">
                    <li v-for="(item, i) in current.topic.outline" :key="'o-' + i">{{ item }}</li>
                  </ol>
                  <template v-else-if="overviewDetails.length">
                    <div v-for="(d, i) in overviewDetails" :key="'d-' + i" class="outline-block">
                      <b>{{ i + 1 }}. {{ d.title }}</b>
                      <ul>
                        <li v-for="(p, j) in d.points || []" :key="j">{{ p }}</li>
                      </ul>
                    </div>
                  </template>
                  <ol v-else>
                    <li v-for="(s, i) in stepCard?.steps || []" :key="i">{{ s }}</li>
                  </ol>
                  <div v-if="Object.keys(stepCard?.symbols || {}).length" class="symbol-row">
                    <span v-for="(v, k) in stepCard.symbols" :key="k" class="symbol-chip">
                      <b>{{ k }}</b> {{ v }}
                    </span>
                  </div>
                  <div class="formula" style="margin-top: 12px">
                    <small>{{ hint.formulaLabel }}</small>
                    {{ hint.formula }}
                  </div>
                </details>

                <h3 class="teach-h3">讲解正文</h3>
                <LessonReadingPanel
                  :sections="lessonReading"
                  :notes="topicNotes"
                  :source="lessonReadingSource"
                  :create-note="createLessonNote"
                  :update-note="updateLessonNote"
                  :delete-note="removeNote"
                  empty-hint="讲义暂未加载"
                  @reload="loadTopicAssets"
                />
                <div v-if="topicNotes.length" class="topic-notes-mini">
                  <button class="btn btn-small btn-soft" type="button" @click="reviewTab = 'notes'; go('review')">
                    标注 {{ topicNotes.length }}
                  </button>
                </div>

                <div v-if="lessonDeck" class="lesson-ppt-entry">
                  <div class="lesson-ppt-copy">
                    <b>本讲课堂课件</b>
                    <span class="tiny">{{ lessonDeck.slides.length }} 页 · 全屏讲解</span>
                  </div>
                  <button class="btn btn-primary" type="button" @click="openClassroom(lessonDeck.chapterId, 'lesson')">
                    进入课件讲解 →
                  </button>
                </div>
              </div>

              <!-- 案例说明：每讲都有；与决策现场拆开 -->
              <div class="lesson-body" v-if="section === CASE_SECTION">
                <CaseLab
                  :key="`case-${activeTopicId}`"
                  :case-item="activeStory"
                  :cases="storyCases"
                  :case-index="caseIndex"
                  :cases-count="storyCases.length"
                  :method-id="methodId"
                  :backend-ok="backendOk"
                  part-name="案例"
                  mode="case"
                  :can-go-lab="hasComputeLab"
                  @change-case="changeStoryCase"
                  @select-case="selectStoryCase"
                  @go-lab="goLabFromCase"
                  @speak="onLabSpeak"
                />
              </div>

              <!-- 决策现场：仅有 Solver 的讲（KeepAlive 保留同讲切 Tab 参数） -->
              <div class="lesson-body" v-show="hasComputeLab && section === labSectionIndex">
                <KeepAlive :max="1">
                  <CaseLab
                    v-if="hasComputeLab && section === labSectionIndex"
                    :key="`${labSessionNonce}-${activeTopicId}-quiet`"
                    :case-item="activeLab"
                    :cases="labCases"
                    :case-index="labIndex"
                    :cases-count="labCases.length"
                    :method-id="methodId"
                    :backend-ok="backendOk"
                    part-name="决策现场"
                    mode="lab"
                    @change-case="changeLabCase"
                    @select-case="selectLabCase"
                    @speak="onLabSpeak"
                  />
                </KeepAlive>
              </div>

              <!-- 做题答疑：小测 + 追问 -->
              <div class="lesson-body" v-if="section === quizSectionIndex || mobileAsk" :class="{ 'ask-only': section !== quizSectionIndex }">
                <template v-if="section === quizSectionIndex">
                <h2>做题答疑</h2>

                <h3 class="teach-h3">小测</h3>
                <p class="tiny" v-if="choiceQuizzes.length">
                  {{ (quizIndex % choiceQuizzes.length) + 1 }} / {{ choiceQuizzes.length }}
                </p>
                <div v-if="quizDone" class="quiz quiz-done">
                  <h3 style="font-size: 15px">本讲练习已完成</h3>
                  <p class="tiny">共 {{ choiceQuizzes.length }} 题。可以重做一遍，或回到讲解继续看。</p>
                  <div style="display: flex; gap: 8px; flex-wrap: wrap; margin-top: 12px">
                    <button class="btn btn-primary" type="button" @click="restartQuiz">再做一遍</button>
                    <button class="btn" type="button" @click="gotoSection(0)">返回讲解</button>
                  </div>
                </div>
                <div class="quiz" v-else-if="currentQuiz?.type === 'choice'">
                  <div class="quiz-head">
                    <h3 style="font-size: 15px; line-height: 1.8; margin: 0; flex: 1">{{ currentQuiz.question }}</h3>
                    <button
                      class="btn btn-small quiz-fav-btn"
                      type="button"
                      :class="{ active: currentQuizFavorited }"
                      :aria-pressed="currentQuizFavorited"
                      :title="currentQuizFavorited ? '取消星标' : '星标本题'"
                      @click="toggleCurrentFavorite"
                    >
                      {{ currentQuizFavorited ? "已星标" : "星标" }}
                    </button>
                  </div>
                  <label
                    v-for="(text, key) in currentQuiz.options"
                    :key="key"
                    class="option"
                    :class="{
                      selected: quizChoice === key,
                      correct: quizChecked && key === (quizFeedback?.answer ?? currentQuiz.answer),
                      incorrect:
                        quizChecked &&
                        quizChoice === key &&
                        key !== (quizFeedback?.answer ?? currentQuiz.answer),
                    }"
                  >
                    <input type="radio" :value="key" v-model="quizChoice" :disabled="quizChecked" />
                    <b>{{ key }}</b> <span>{{ text }}</span>
                  </label>
                  <div class="quiz-after-options">
                  <div v-if="quizChecked" class="feedback" role="status" :class="quizFeedback?.correct ? 'good' : 'bad'">
                    <b>{{ quizFeedback?.correct ? "回答正确" : "本题需要再巩固" }}</b><br />
                    {{ quizFeedback?.reason }}
                  </div>
                  <p v-if="quizHint" class="quiz-hint">{{ quizHint }}</p>
                  <div v-if="!quizChecked" class="quiz-actions">
                    <button
                      class="btn btn-primary"
                      type="button"
                      :disabled="quizSubmitting"
                      @click="submitQuiz"
                    >
                      {{ quizSubmitting ? "判分中…" : "提交答案" }}
                    </button>
                    <button class="btn" type="button" @click="openAsk(sectionAskPreset())">先追问再作答</button>
                  </div>
                  <div v-else class="quiz-actions">
                    <!-- 「返回讲解重听」由底部 coach-bar 提供，此处不再重复 -->
                    <button class="btn" type="button" @click="resetQuiz">重做本题</button>
                    <button
                      v-if="choiceQuizzes.length > 1"
                      class="btn btn-primary"
                      type="button"
                      @click="nextQuiz"
                    >
                      下一题
                    </button>
                  </div>
                 </div>
                </div>
                <div v-else class="empty">暂无选择题</div>

                <h3 class="teach-h3" v-show="!mobileAsk">答疑</h3>
                </template>
                <Teleport to="body">
                <dialog ref="askDialogEl" class="mobile-ask-dialog" aria-labelledby="mobile-ask-title"
                  :style="viewportHeight ? { '--mobile-visible-height': viewportHeight + 'px' } : null"
                  @cancel.prevent="closeMobileAsk" @close="mobileAsk = false">
                  <header class="mobile-ask-header">
                    <div><h2 id="mobile-ask-title">问知知</h2><p>{{ current?.topic?.title }} · {{ mobileAskTopic }}</p></div>
                    <button class="btn" type="button" autofocus @click="closeMobileAsk">返回原处</button>
                  </header>
                  <div class="mobile-dialog-content" />
                </dialog>
                </Teleport>
                <Teleport to=".mobile-dialog-content" :disabled="!mobileAsk || !askDialogEl">
                <section v-if="section === quizSectionIndex || mobileAsk" class="ask-inline ask-inline-open">
                  <div class="ask-suggest-row">
                    <button
                      v-for="q in askSuggestions"
                      :key="q"
                      class="chip"
                      type="button"
                      @click="useAskSuggestion(q)"
                    >
                      {{ q }}
                    </button>
                  </div>
                  <div class="chatlog ask-log">
                    <div v-for="(m, i) in chat" :key="i" class="message" :class="{ mine: m.role === 'user' }">
                      <div class="msg-icon">{{ m.role === "user" ? "我" : "知" }}</div>
                      <div>
                        <div
                          class="msg-content"
                          v-html="renderRichText(m.text, { math: m.role !== 'user' })"
                        />
                        <div class="msg-meta">{{ m.role === "user" ? "学生" : m.topic || "课程回答" }}</div>
                        <div v-if="m.sources?.length" class="msg-sources">
                          教材来源：
                          <span>
                            <template v-for="(s, si) in m.sources" :key="si">
                              {{ formatSourceItem(s) }}{{ si < m.sources.length - 1 ? "；" : "" }}
                            </template>
                          </span>
                        </div>
                      </div>
                    </div>
                  </div>
                  <div class="composer-box">
                    <textarea
                      ref="askInputEl"
                      v-model="question"
                      rows="2"
                      :placeholder="'点上方预设，或针对「' + current.topic.title + '」直接输入…'"
                      @keydown="onLessonAskKeydown"
                    />
                    <div class="composer-footer">
                      <button
                        class="btn btn-primary btn-small"
                        type="button"
                        :disabled="askLoading || !backendOk || !question.trim()"
                        @click="doAsk"
                      >
                        {{ askLoading ? "生成中…" : "发送" }}
                      </button>
                    </div>
                  </div>
                  <p class="err" v-if="askError">{{ askError }}</p>
                  <button v-if="askResult" class="btn btn-soft btn-small" style="margin-top: 8px" type="button" @click="speakAsk">
                    口播回答
                  </button>
                </section>
                </Teleport>
              </div>

              <div class="coach-bar">
                <div class="coach-actions">
                  <button
                    v-if="coach.primary.run !== 'noop'"
                    class="btn btn-primary btn-small"
                    type="button"
                    @click="runCoach(coach.primary.run)"
                  >
                    {{ coach.primary.label }}
                  </button>
                  <button
                    v-for="s in coach.secondary"
                    :key="s.run + s.label"
                    class="btn btn-small"
                    type="button"
                    @click="runCoach(s.run)"
                  >
                    {{ s.label }}
                  </button>
                </div>
              </div>
            </section>
          </div>
        </template>

        <!-- REVIEW -->
        <template v-else-if="view === 'review'">
          <h1 class="h1">复习与记录</h1>
          <div class="review-grid">
            <div class="card review-main">
              <div class="tabs" role="tablist" aria-label="复习与记录">
                <button
                  class="tab"
                  :class="{ active: reviewTab === 'summary' }"
                  type="button"
                  role="tab"
                  :aria-selected="reviewTab === 'summary'"
                  @click="reviewTab = 'summary'"
                >
                  课程脑图
                </button>
                <button
                  class="tab"
                  :class="{ active: reviewTab === 'wrong' }"
                  type="button"
                  role="tab"
                  :aria-selected="reviewTab === 'wrong'"
                  @click="reviewTab = 'wrong'"
                >
                  历史错题 ({{ store.wrong.length }})
                </button>
                <button
                  class="tab"
                  :class="{ active: reviewTab === 'favorites' }"
                  type="button"
                  role="tab"
                  :aria-selected="reviewTab === 'favorites'"
                  @click="reviewTab = 'favorites'"
                >
                  星标题目 ({{ store.favorites.length }})
                </button>
                <button
                  class="tab"
                  :class="{ active: reviewTab === 'notes' }"
                  type="button"
                  role="tab"
                  :aria-selected="reviewTab === 'notes'"
                  @click="reviewTab = 'notes'; refreshAllNotes()"
                >
                  我的标注 ({{ noteCount }})
                </button>
              </div>
              <div v-if="reviewTab === 'summary'">
                <CourseMindmap :progress-label="reviewSubLabel" @open-topic="(id) => openTopic(id)" />
              </div>
              <div v-else-if="reviewTab === 'wrong'">
                <div v-if="!store.wrong.length" class="empty">暂无错题</div>
                <div v-for="(w, i) in store.wrong.slice().reverse()" :key="i" class="wrong-item">
                  <div class="tiny">{{ new Date(w.date).toLocaleString("zh-CN") }}</div>
                  <h4>{{ w.question }}</h4>
                  <p>你的回答：{{ w.chosen }}</p>
                  <p>正确答案：{{ w.correct }}</p>
                  <p>{{ w.reason }}</p>
                  <div class="note-actions">
                    <button class="btn btn-small btn-soft" type="button" @click="openWrongReteach(w)">
                      回到该讲并按步骤重讲
                    </button>
                    <button
                      class="btn btn-small"
                      type="button"
                      :class="{ 'btn-soft': !wrongIsStarred(w) }"
                      :disabled="wrongIsStarred(w)"
                      @click="starWrongFromReview(w)"
                    >
                      {{ wrongIsStarred(w) ? "已星标" : "加入星标" }}
                    </button>
                    <button class="btn btn-small" type="button" @click="removeWrongFromReview(w)">
                      删除
                    </button>
                  </div>
                </div>
              </div>
              <div v-else-if="reviewTab === 'favorites'">
                <div v-if="!store.favorites.length" class="empty">暂无星标。做题时点「星标」，或在错题本里「加入星标」。</div>
                <div
                  v-for="(f, i) in store.favorites.slice().reverse()"
                  :key="f.questionId || i"
                  class="wrong-item"
                >
                  <div class="tiny">{{ favoriteTopicTitle(f.topic) }} · {{ new Date(f.date).toLocaleString("zh-CN") }}</div>
                  <h4>{{ f.question }}</h4>
                  <div class="note-actions">
                    <button class="btn btn-small btn-soft" type="button" @click="openFavoriteQuiz(f)">
                      回到该题
                    </button>
                    <button class="btn btn-small" type="button" @click="unfavoriteFromReview(f)">
                      取消星标
                    </button>
                  </div>
                </div>
              </div>
              <div v-else>
                <div v-if="notesLoading" class="empty">标注加载中…</div>
                <div v-else-if="!allNotes.length" class="empty">暂无标注</div>
                <div v-for="n in allNotes" :key="n.id" class="note-item">
                  <div class="note-head">
                    <span class="note-swatch" :class="n.color || 'amber'" />
                    <span class="pill purple" v-if="n.tag">{{ n.tag }}</span>
                    <span class="tiny">{{ noteTopicTitle(n.method_id) }}</span>
                    <span class="tiny">{{ new Date(n.created_at * 1000).toLocaleString("zh-CN") }}</span>
                  </div>
                  <blockquote>「{{ n.quote }}」</blockquote>
                  <p v-if="n.remark" class="note-remark">{{ n.remark }}</p>
                  <div class="note-actions">
                    <button class="btn btn-small btn-soft" type="button" @click="openNoteTarget(n)">回到原文</button>
                    <button class="btn btn-small" type="button" @click="removeNote(n.id)">删除</button>
                  </div>
                </div>
              </div>
            </div>
            <aside class="card review-detail">
              <h3>学习数据</h3>
              <p class="compact">账号：{{ user?.username }}</p>
              <p class="compact">已进入知识点：{{ numLearned() }}</p>
              <p class="compact">错题数：{{ store.wrong.length }}</p>
              <p class="compact">星标数：{{ store.favorites.length }}</p>
              <p class="compact">标注数：{{ noteCount }}</p>
            </aside>
          </div>
        </template>
      </div>
    </main>

    <nav class="m-bottom-nav mobile-only" aria-label="手机底部导航">
      <button type="button" class="m-bottom-item" :aria-current="view === 'home' ? 'page' : undefined" :class="{ active: view === 'home' }" @click="go('home')">
        <span class="m-ico">⌂</span>
        <span>首页</span>
      </button>
      <button
        type="button"
        class="m-bottom-item"
        :aria-current="view === 'catalog' || view === 'lesson' ? 'page' : undefined"
        :class="{ active: view === 'catalog' || view === 'lesson' }"
        @click="go('catalog')"
      >
        <span class="m-ico">书</span>
        <span>课程</span>
      </button>
      <button type="button" class="m-bottom-item" :aria-current="view === 'qa' ? 'page' : undefined" :class="{ active: view === 'qa' }" @click="openQaSpace()">
        <span class="m-ico">问</span>
        <span>答疑</span>
      </button>
      <button
        type="button"
        class="m-bottom-item"
        :class="{ active: view === 'review' }"
        :aria-current="view === 'review' ? 'page' : undefined"
        @click="go('review')"
      >
        <span class="m-ico">记</span>
        <span>记录</span>
      </button>
    </nav>
  </div>

  <MobileSpirit
    v-if="mobileUI"
    :enabled="mobileSpiritEnabled"
    :backend-ok="backendOk"
    :context-key="view === 'classroom' ? `classroom:${activeDeck?.topicId}` : view === 'lesson' ? `lesson:${activeTopicId}:${section}` : view"
    :context-title="view === 'classroom' ? activeDeck?.chapterTitle + ' · 课件讲解' : view === 'lesson' ? (current?.topic?.title || '') + ' · ' + (lessonParts[section] || '') : '全课答疑'"
    :method-id="view === 'lesson' ? methodId : view === 'classroom' && activeDeck ? (resolveTopicRef(activeDeck.topicId)?.topic?.methodId || activeDeck.topicId) : 'course'"
    :section="view === 'lesson' ? section : null"
    :section-label="view === 'lesson' ? lessonParts[section] : view === 'classroom' ? '课件讲解' : '全课答疑'"
    :bottom-reserve="view === 'classroom' ? 120 : 72"
    :can-listen="view === 'classroom' || view === 'lesson'"
    :speaking="view === 'classroom' ? classroomSpeaking : speaking"
    :paused="view === 'classroom' ? classroomPaused : paused"
    :line="view === 'classroom' ? classroomLine : currentLine"
    @hide="setMobileSpirit(false)"
    @listen="view === 'classroom' ? pptRef?.toggleNarration() : speaking ? (paused ? onResume() : onPause()) : playSection()"
    @stop="stopSpiritExternal"
  />
  <SpiritFloat
    v-else
    ref="spiritFloatRef"
    :visible="spiritFloatVisible"
    :context-id="view === 'classroom' && activeDeck ? activeDeck.topicId : store.lastTopicId || activeTopicId || 'lecture_ch2'"
    :backend-ok="backendOk"
    :external-speaking="spiritExternalSpeaking"
    :external-paused="spiritExternalPaused"
    :external-line="spiritExternalLine"
    :default-expanded="false"
    :scene="view"
    :bottom-pad="16"
    :video-src="activeClipVideoSrc"
    :video-poster="activeClipPoster"
    :clip-playing="clipPlaying"
    @open-qa="openQaSpace"
    @open-topic="(id) => openTopic(id)"
    @stop-external="stopSpiritExternal"
    @clip-ended="onAvatarClipEnded"
    @toggle-play="toggleSpiritPlayback"
  />
  </template>
</template>

<style scoped>
.shell {
  display: flex;
  min-height: 100vh;
}
.sidebar {
  width: 272px;
  background: #18263f;
  color: #dbdeef;
  min-height: 100vh;
  position: sticky;
  top: 0;
  height: 100vh;
  padding: 24px 14px 16px;
  display: flex;
  flex-direction: column;
  flex-shrink: 0;
  overflow: hidden;
  transition: width 0.2s ease;
}
.sidebar.collapsed {
  width: 76px;
  padding: 20px 10px 14px;
}
.brand {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 2px 4px 18px 10px;
  color: #fff;
  position: relative;
}
.sidebar.collapsed .brand {
  flex-direction: column;
  gap: 10px;
  padding: 2px 0 14px;
}
.brand-mark {
  width: 38px;
  height: 38px;
  border-radius: 11px;
  background: #cfeee3;
  color: #18263f;
  display: grid;
  place-items: center;
  font-weight: 900;
  flex-shrink: 0;
}
.brand-copy {
  min-width: 0;
  flex: 1;
}
.sidebar.collapsed .brand-copy {
  display: none;
}
.sidebar-toggle {
  width: 28px;
  height: 28px;
  border: 1px solid #40516a;
  border-radius: 8px;
  background: #24364f;
  color: #cfeee3;
  font-size: 16px;
  line-height: 1;
  cursor: pointer;
  flex-shrink: 0;
  display: grid;
  place-items: center;
}
.sidebar-toggle:hover {
  background: #304560;
  color: #fff;
}
.brand-text {
  font-weight: 850;
  font-size: 18px;
}
.brand-sub {
  color: #92a7b2;
  font-size: 10px;
  letter-spacing: 0.12em;
}
.nav-caption {
  font-size: 11px;
  letter-spacing: 2px;
  color: #8188a7;
  padding: 4px 12px 8px;
}
.nav-item {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  padding: 11px 14px;
  border: 0;
  background: transparent;
  color: #b6c8d0;
  border-radius: 12px;
  text-align: left;
  font-weight: 650;
  margin: 2px 0;
}
.nav-short {
  display: none;
  width: 100%;
  text-align: center;
  font-weight: 800;
}
.nav-label {
  min-width: 0;
}
.sidebar.collapsed .nav-item {
  padding: 12px 0;
  justify-content: center;
}
.sidebar.collapsed .nav-short {
  display: block;
}
.sidebar.collapsed .nav-label {
  display: none;
}
.nav-item:hover {
  background: #304560;
  color: #fff;
}
.nav-item.active {
  background: #304560;
  color: #fff;
}
.outline-caret {
  display: inline-block;
  color: #a8d9cc;
  font-size: 16px;
  line-height: 1;
  transition: transform 0.2s;
  flex-shrink: 0;
  margin-top: 1px;
}
.outline-caret.open {
  transform: rotate(90deg);
}
.sidebar-bottom {
  flex-shrink: 0;
  margin-top: auto;
  padding-top: 12px;
  border-top: 1px solid #40516a;
}
.sidebar.collapsed .sidebar-bottom {
  padding-top: 10px;
}
.sidebar.collapsed .user-meta {
  display: none;
}
.sidebar.collapsed .user-mini {
  justify-content: center;
  padding-top: 8px;
}
.collapsed-logout {
  display: block;
  width: 100%;
  margin-top: 8px;
  padding: 5px 0;
  border: 1px solid #354762;
  border-radius: 8px;
  background: rgba(36, 54, 79, 0.7);
  color: #b6c8d0;
  font-size: 11px;
  font-weight: 700;
  cursor: pointer;
}
.collapsed-logout:hover {
  background: #304560;
  color: #fff;
}

/* 做题选项补 hover（原先 cursor:pointer 但零反馈） */
.option:hover:not(.selected):not(.correct):not(.incorrect) {
  border-color: #c8cbe0;
  background: #fafbff;
}
.option {
  cursor: pointer;
}
/* P1：主要可点元素补 hover 反馈（原先 .btn 一条 :hover 都没有） */
.btn:hover:not(:disabled) {
  background: #f7f7fb;
  border-color: #d5d8e6;
}
.btn-primary:hover:not(:disabled) {
  background: #574be0;
  border-color: #574be0;
}
.btn-soft:hover:not(:disabled) {
  /* 原 #e7e1ff 会把前景 #6658df 的对比度从 4.54 压到 4.13；改浅底保持 >=4.5 */
  background: #f4efff;
  border-color: #d8cffd;
}
.btn-small:hover:not(:disabled) {
  transform: none;
}
.tab:hover:not(.active) {
  background: #f2f3f9;
  color: #4b5470;
}
.step-dot:hover:not(.active) {
  border-color: #c8cbe0;
  color: #4b5470;
}
.player-btn:hover:not(:disabled) {
  background: #f0edff;
  border-color: #d8cffd;
}

/* 只保留模板中真实存在的选择器；时长统一 0.16s */
.btn,
.nav-item,
.topic-card,
.tab,
.chip,
.switch,
.step-dot,
.player-btn,
.option {
  transition:
    background-color 0.16s ease,
    border-color 0.16s ease,
    color 0.16s ease,
    box-shadow 0.16s ease,
    transform 0.16s ease;
}
:focus-visible {
  outline: 2px solid var(--primary);
  outline-offset: 2px;
}
.sidebar :focus-visible {
  outline-color: #cfeee3;
}
.boot-screen {
  min-height: 100vh;
  display: grid;
  place-items: center;
  color: #6b7290;
  background: #f4f5fb;
}
.logout-link {
  border: 0;
  background: none;
  color: #9aa3c7;
  cursor: pointer;
  padding: 0;
  text-decoration: underline;
  font-size: inherit;
}
.topic-notes-mini {
  margin-top: 12px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
}
.lecture-outline-preview {
  margin: 10px 0 0;
  padding-left: 1.15em;
  color: #5a6a78;
  font-size: 12px;
  line-height: 1.55;
}
.lecture-outline-preview li {
  margin: 2px 0;
}
.lecture-desk-grid {
  margin-bottom: 24px;
}
.lecture-entry-block {
  padding: 18px 18px 14px;
  margin: 18px 0 20px;
}
.lecture-entry-head {
  margin-bottom: 12px;
}
.lecture-entry-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
  gap: 10px;
}
.lecture-entry {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 6px;
  text-align: left;
  border: 1px solid #e8ebf5;
  background: #fbfbfd;
  border-radius: 14px;
  padding: 14px 14px 12px;
  cursor: pointer;
  color: inherit;
}
.lecture-entry:hover {
  border-color: #c5befa;
  background: #f8f6ff;
}
.lecture-entry-title {
  font-size: 13px;
  font-weight: 800;
  line-height: 1.45;
}
.lecture-entry-meta {
  font-size: 11px;
  color: #8a91ab;
}
.lecture-entry-go {
  margin-top: 4px;
  font-size: 12px;
  font-weight: 800;
  color: #6658df;
}
.clickable-stat {
  cursor: pointer;
}
.clickable-stat:hover {
  outline: 1px solid rgba(102, 88, 223, 0.25);
}
.note-item {
  border: 1px solid #e8ebf5;
  border-radius: 14px;
  padding: 14px;
  margin-bottom: 12px;
  background: #fbfbfd;
}
.note-head {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
  margin-bottom: 8px;
}
.note-swatch {
  width: 12px;
  height: 12px;
  border-radius: 999px;
}
.note-swatch.amber {
  background: #f6d56a;
}
.note-swatch.mint {
  background: #7ddec0;
}
.note-swatch.rose {
  background: #f3a6b5;
}
.note-swatch.sky {
  background: #8ec5f5;
}
.note-item blockquote {
  margin: 0;
  color: #24253b;
  line-height: 1.7;
  font-size: 14px;
}
.note-remark {
  margin: 8px 0 0;
  color: #6b7290;
  font-size: 13px;
}
.note-actions {
  margin-top: 10px;
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
.user-mini {
  display: flex;
  gap: 9px;
  align-items: center;
  padding: 18px 5px 0;
  font-size: 12px;
}
.user-icon {
  width: 32px;
  height: 32px;
  display: grid;
  place-items: center;
  border-radius: 50%;
  background: #e7ddff;
  color: #544ba7;
  font-weight: 800;
}
.user-mini small {
  display: block;
  color: #848cac;
}
.main {
  flex: 1;
  min-width: 0;
}
.topbar {
  height: 78px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 38px;
  background: rgba(255, 255, 255, 0.88);
  border-bottom: 1px solid #e9eaf1;
  position: sticky;
  top: 0;
  z-index: 4;
  backdrop-filter: blur(12px);
  transition: height 0.2s ease;
}
.topbar.slim {
  height: 52px;
}
.breadcrumb {
  font-size: 13px;
  font-weight: 650;
  color: #686f85;
}
.top-tag {
  background: #effaf7;
  color: #287d71;
  border-radius: 20px;
  font-size: 11px;
  font-weight: 800;
  padding: 8px 12px;
}
.content {
  max-width: 1510px;
  padding: 36px 42px 80px;
  margin: auto;
}
.content.home-mode {
  /* 首页去掉顶栏白带，高度吃满主栏 */
  height: 100dvh;
  max-height: 100dvh;
  padding: 16px 42px 20px;
  box-sizing: border-box;
  overflow: hidden;
  display: flex;
  flex-direction: column;
}
@media (max-height: 620px) {
  /* 矮窗口：让首页整体可滚，而不是裁掉内容 */
  .content.home-mode {
    height: auto;
    max-height: none;
    overflow: visible;
  }
  .home-screen {
    min-height: 0;
  }
}
.content.qa-mode {
  height: calc(100dvh - 52px);
  max-height: calc(100dvh - 52px);
  padding: 12px 28px 20px;
  box-sizing: border-box;
  overflow: hidden;
  display: flex;
  flex-direction: column;
  max-width: none;
}
.home-screen {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  gap: 14px;
  overflow-y: auto;
  overflow-x: hidden;
}
.home-screen .hero {
  flex: 0 0 auto;
  min-height: 0;
}
.home-screen .hero-art {
  min-height: 0;
}
.home-ask {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 14px;
  padding: 8px 12px 4px;
}
.home-ask-greet {
  display: inline-flex;
  align-items: center;
  gap: 10px;
}
.home-ask-mark {
  width: 28px;
  height: 28px;
  border-radius: 9px;
  background: linear-gradient(145deg, #8b7cf5, #6658df);
  color: #fff;
  display: grid;
  place-items: center;
  font-size: 13px;
  font-weight: 900;
}
.home-ask-greet h2 {
  margin: 0;
  font-size: clamp(22px, 2.4vw, 28px);
  font-weight: 850;
  color: var(--ink);
  letter-spacing: -0.02em;
}
.home-ask-box {
  width: min(720px, 100%);
  border: 1px solid #e6e8f2;
  border-radius: 28px;
  background: #fff;
  box-shadow: 0 10px 40px rgba(25, 33, 75, 0.08);
  padding: 14px 16px 12px;
  transition: border-color 0.15s ease, box-shadow 0.15s ease;
}
.home-ask-box:focus-within {
  border-color: #c8c3f2;
  box-shadow: 0 12px 40px rgba(102, 88, 223, 0.12);
}
.home-ask-box textarea {
  width: 100%;
  border: 0;
  outline: 0;
  resize: none;
  min-height: 28px;
  max-height: 96px;
  padding: 2px 4px;
  background: transparent;
  font: inherit;
  font-size: 15px;
  line-height: 1.55;
  color: var(--ink);
}
.home-ask-box textarea::placeholder {
  color: #9aa1b5;
}
.home-ask-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-top: 10px;
}
.home-ask-attach {
  position: relative;
  display: inline-flex;
  margin: 0 14px 8px;
  padding: 6px;
  border-radius: 12px;
  background: #f5f6fb;
  border: 1px solid #e6e7f2;
}
.home-ask-attach img {
  display: block;
  max-width: 120px;
  max-height: 72px;
  object-fit: contain;
  border-radius: 8px;
}
.home-ask-attach-clear {
  position: absolute;
  top: 2px;
  right: 2px;
  width: 20px;
  height: 20px;
  border: 0;
  border-radius: 50%;
  background: rgba(24, 28, 48, 0.72);
  color: #fff;
  font-size: 13px;
  line-height: 1;
  cursor: pointer;
}
.home-ask-image-err {
  margin: 0 14px 6px;
  font-size: 12px;
  color: #b42318;
}
.home-ask-attach-btn {
  margin-left: auto;
  width: 36px;
  height: 36px;
  border: 1px solid #e2e4ef;
  border-radius: 12px;
  background: #f5f6fb;
  color: #5b6280;
  font-size: 13px;
  font-weight: 800;
  cursor: pointer;
}
.home-ask-attach-btn:hover:not(:disabled) {
  background: #eef0ff;
  color: #4f46a8;
}
.home-ask-attach-btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}
.sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
  border: 0;
}
.home-ask-tag {
  display: inline-flex;
  align-items: center;
  border-radius: 999px;
  padding: 6px 11px;
  background: #eef2ff;
  color: #4f46a8;
  font-size: 12px;
  font-weight: 750;
}
.home-ask-send {
  width: 36px;
  height: 36px;
  border: 0;
  border-radius: 50%;
  background: var(--primary);
  color: #fff;
  font-size: 18px;
  font-weight: 800;
  line-height: 1;
  display: grid;
  place-items: center;
  cursor: pointer;
}
.home-ask-send:hover:not(:disabled) {
  background: #5749c9;
}
.home-ask-send:disabled {
  opacity: 0.35;
  cursor: not-allowed;
}
.home-ask-presets {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  justify-content: center;
  width: min(720px, 100%);
}
.eyebrow {
  font-size: 12px;
  letter-spacing: 1.5px;
  font-weight: 800;
  color: var(--primary);
  margin-bottom: 9px;
}
.h1 {
  font-size: 31px;
  font-weight: 850;
  margin: 0;
  line-height: 1.32;
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 2px;
}
.h2 {
  font-size: 21px;
  font-weight: 820;
  margin: 0;
}
.sub {
  font-size: 14px;
  color: var(--muted);
  line-height: 1.8;
  margin: 10px 0 0;
}
.card {
  background: #fff;
  border: 1px solid var(--border);
  border-radius: var(--radius);
  box-shadow: var(--shadow);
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
  font-size: 13px;
  font-weight: 750;
}
.btn-primary {
  background: var(--primary);
  border-color: var(--primary);
  color: #fff;
}
.btn-soft {
  background: var(--primary-soft);
  border-color: #e9e4ff;
  color: var(--primary);
}
.btn-small {
  font-size: 12px;
  padding: 8px 11px;
}
.pill {
  display: inline-flex;
  border-radius: 30px;
  padding: 5px 9px;
  background: #f4f5fa;
  color: #686f84;
  font-size: 11px;
  font-weight: 750;
}
.pill.purple {
  background: var(--primary-soft);
  color: var(--primary);
}
.pill.green {
  background: #e6f8f0;
  color: #158a65;
}
.pill.amber {
  background: #fff3d9;
  color: #b37a19;
}
.hero {
  min-height: 360px;
  position: relative;
  overflow: hidden;
  background:
    radial-gradient(ellipse 70% 80% at 12% 20%, rgba(185, 223, 211, 0.85), transparent 55%),
    radial-gradient(ellipse 55% 60% at 88% 78%, rgba(207, 232, 220, 0.7), transparent 50%),
    linear-gradient(145deg, #e7f1ea 0%, #f2f6f1 48%, #ddece4 100%);
  border: 1px solid #d5e6db;
  border-radius: 28px;
  padding: 0;
  display: grid;
  grid-template-columns: minmax(0, 1.12fr) minmax(320px, 0.88fr);
  gap: 0;
}
.hero.hero-compact {
  min-height: 0;
  border-radius: 22px;
  grid-template-columns: minmax(0, 1.35fr) minmax(220px, 0.65fr);
}
.hero.hero-compact .hero-copy {
  padding: 18px 22px 20px;
}
.hero.hero-compact .hero-brand {
  margin-bottom: 10px;
}
.hero.hero-compact .hero-mark {
  width: 36px;
  height: 36px;
  border-radius: 11px;
  font-size: 15px;
}
.hero.hero-compact .hero-brand strong {
  font-size: 16px;
}
.hero.hero-compact .hero-eyebrow {
  margin-bottom: 4px;
  font-size: 11px;
}
.hero.hero-compact h1 {
  font-size: clamp(20px, 2.2vw, 26px);
  margin-bottom: 10px;
  max-width: 18em;
}
.hero.hero-compact .hero-buttons {
  margin-top: 12px;
  gap: 8px;
}
.hero.hero-compact .hero-buttons .btn {
  padding: 8px 12px;
  font-size: 12px;
}
.hero.hero-compact .hero-continue-from {
  font-size: 11px;
}
.hero.hero-compact .hero-art {
  min-height: 0;
  padding: 12px 14px;
}
.hero.hero-compact .hero-art :deep(.avatar-scene) {
  /* 给 Q 版半身留出脸部空间 */
  height: 260px;
}
.hero.hero-compact .hero-art :deep(.avatar-panel) {
  padding: 10px;
}
.hero-glow {
  position: absolute;
  width: 280px;
  height: 280px;
  right: 18%;
  top: -60px;
  border-radius: 50%;
  background: rgba(155, 201, 186, 0.35);
  filter: blur(40px);
  pointer-events: none;
  animation: heroFloat 7s ease-in-out infinite;
}
@keyframes heroFloat {
  0%,
  100% {
    transform: translateY(0);
  }
  50% {
    transform: translateY(18px);
  }
}
.hero-copy {
  max-width: none;
  position: relative;
  z-index: 1;
  padding: clamp(32px, 4.5vw, 64px);
  display: flex;
  flex-direction: column;
  justify-content: center;
  align-items: flex-start;
  animation: heroRise 0.7s ease both;
}
@keyframes heroRise {
  from {
    opacity: 0;
    transform: translateY(16px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}
.hero-brand {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 22px;
}
.hero-mark {
  width: 46px;
  height: 46px;
  border-radius: 14px;
  background: #18263f;
  color: #cfeee3;
  display: grid;
  place-items: center;
  font-weight: 900;
  font-size: 18px;
  box-shadow: 0 12px 28px rgba(24, 38, 63, 0.16);
}
.hero-brand strong {
  font-size: 20px;
  font-weight: 900;
  color: #18263f;
  letter-spacing: -0.02em;
}
.hero-eyebrow {
  font-size: 12px;
  font-weight: 800;
  letter-spacing: 0.14em;
  color: #166c62;
  margin: 0 0 8px;
  animation: heroRise 0.75s ease 0.08s both;
}
.hero h1 {
  font-size: clamp(30px, 3.4vw, 44px);
  line-height: 1.28;
  margin: 0 0 14px;
  font-weight: 900;
  color: #18263f;
  letter-spacing: -0.03em;
  max-width: 14em;
  animation: heroRise 0.8s ease 0.12s both;
}
.hero-buttons {
  display: flex;
  gap: 12px;
  margin-top: 28px;
  flex-wrap: wrap;
  align-items: flex-start;
  animation: heroRise 0.9s ease 0.24s both;
}
.hero-continue {
  display: flex;
  flex-direction: column;
  gap: 6px;
  align-items: flex-start;
}
.hero-continue-from {
  font-size: 12px;
  color: #5f7a72;
  font-weight: 650;
  line-height: 1.4;
  max-width: 22em;
}
.hero-buttons .btn-primary {
  background: #18263f;
  border-color: #18263f;
}
.hero-buttons .btn-primary:hover {
  background: #24364f;
}
.hero-art {
  width: auto;
  position: relative;
  z-index: 1;
  min-height: 360px;
  background:
    radial-gradient(circle at 55% 32%, rgba(185, 223, 211, 0.95) 0%, rgba(213, 234, 225, 0.55) 46%, transparent 78%);
  display: flex;
  flex-direction: column;
  align-items: stretch;
  justify-content: center;
  gap: 12px;
  padding: 28px 24px;
  animation: heroRise 0.85s ease 0.16s both;
}
.hero-art :deep(.avatar-panel) {
  background: rgba(255, 255, 255, 0.82);
  border-color: rgba(213, 232, 223, 0.9);
  box-shadow: 0 18px 48px rgba(24, 38, 63, 0.1);
  backdrop-filter: blur(8px);
}
.hero-art :deep(.avatar-scene) {
  height: min(38vh, 280px);
}
.section-row {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  margin: 32px 0 17px;
}
.section-label {
  font-size: 12px;
  color: var(--muted);
}
.stats-row {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 16px;
}
.stat {
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 15px;
  padding: 20px;
}
.stat-num {
  font-size: 29px;
  font-weight: 850;
  margin: 6px 0;
}
.dim {
  font-size: 14px;
  color: #a2a5b5;
}
.stat-label {
  font-size: 12px;
  color: #838aa1;
}
.stat-note {
  font-size: 11px;
  color: #acaec0;
}
.three-cols {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 18px;
}
.feature-card {
  padding: 23px;
}
.feature-icon {
  width: 47px;
  height: 47px;
  display: grid;
  place-items: center;
  border-radius: 15px;
  margin-bottom: 16px;
  font-weight: 850;
}
.feature-icon.purple {
  background: #eeeaff;
  color: #6a57db;
}
.feature-icon.mint {
  background: #dff8f2;
  color: #228879;
}
.feature-icon.orange {
  background: #fff1dc;
  color: #d39435;
}
.feature-card p {
  color: #83899c;
  font-size: 12px;
  line-height: 1.8;
}
.catalog-head {
  display: flex;
  gap: 20px;
  justify-content: space-between;
  align-items: flex-start;
}
.catalog-topics-head {
  display: flex;
  gap: 16px;
  justify-content: space-between;
  align-items: center;
  margin: 22px 0 14px;
  flex-wrap: wrap;
}
.catalog-topics-head .h2 {
  margin: 0;
}
.search {
  height: 44px;
  border: 1px solid var(--border);
  background: #fff;
  border-radius: 12px;
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 0 13px;
  min-width: 255px;
}
.search input {
  border: 0;
  outline: 0;
  width: 100%;
  background: transparent;
}
/* P1：input 自带的 outline:0 会盖掉全局 :focus-visible，改在容器上给焦点环 */
.search:focus-within {
  border-color: var(--primary);
  box-shadow: 0 0 0 2px rgba(102, 88, 223, 0.18);
}
.catalog-layout {
  display: grid;
  grid-template-columns: 270px minmax(0, 1fr);
  gap: 20px;
  margin-top: 0;
}
.chapter-panel {
  padding: 14px;
  height: max-content;
  position: sticky;
  top: 90px;
}
.chapter-title {
  font-size: 12px;
  font-weight: 780;
  color: #878ca1;
  padding: 10px;
}
.chapter-btn {
  display: flex;
  width: 100%;
  border: 0;
  border-radius: 11px;
  background: none;
  padding: 13px;
  text-align: left;
  font-weight: 700;
  font-size: 13px;
  color: #5a6178;
  gap: 8px;
}
.chapter-btn span:first-child {
  flex: 1;
}
.chapter-btn.active {
  color: #12594f;
  background: #e0f0e7;
}
.catalog-tree-ch {
  border-bottom: 1px solid #eef1ef;
}
.catalog-tree-summary {
  align-items: flex-start;
}
.catalog-caret {
  color: #166c62;
  margin-right: 2px;
  margin-top: 2px;
}
.catalog-tree-topics {
  display: grid;
  gap: 2px;
  padding: 0 4px 10px 18px;
}
.catalog-tree-topic {
  border: 0;
  background: transparent;
  text-align: left;
  border-radius: 8px;
  padding: 8px 10px;
  font-size: 12px;
  color: #5a6178;
  line-height: 1.4;
}
.catalog-tree-topic:hover {
  background: #f0f4ef;
  color: #12594f;
}
.catalog-tree-topic.current {
  background: #dcefe6;
  color: #12594f;
  font-weight: 750;
}
.catalog-tree-topic.ppt {
  color: #166c62;
  font-weight: 750;
}
.topic-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
}
.topic-card {
  padding: 23px;
  min-height: 215px;
  display: flex;
  flex-direction: column;
}
.topic-card-top {
  display: flex;
  justify-content: space-between;
}
.topic-card h3 {
  font-size: 17px;
  margin: 8px 0;
}
.topic-card p {
  font-size: 12px;
  color: #8d94a8;
  line-height: 1.75;
  margin: 0 0 18px;
}
.topic-card-footer {
  margin-top: auto;
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.progress-track {
  height: 6px;
  background: #f0f0f8;
  border-radius: 10px;
  overflow: hidden;
  margin-bottom: 10px;
}
.progress-fill {
  height: 100%;
  background: linear-gradient(90deg, #7b70f0, #57c2b4);
}
.workspace-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  flex-wrap: wrap;
  gap: 16px 20px;
  margin-bottom: 21px;
}
.workspace-header > div:first-child {
  flex: 1 1 280px;
  min-width: 0;
}
.workspace-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-shrink: 0;
  flex-wrap: wrap;
  justify-content: flex-end;
}
.step-dots {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px;
  border-radius: 999px;
  background: #f4f5fa;
  border: 1px solid #e8eaf3;
}
.step-dot {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  border: 0;
  background: transparent;
  color: #9095a8;
  border-radius: 999px;
  padding: 6px 10px 6px 6px;
  font-size: 12px;
  font-weight: 750;
  cursor: pointer;
  transition: background 0.15s ease, color 0.15s ease;
}
.step-dot .num {
  width: 28px;
  height: 28px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  background: #fff;
  border: 1px solid #e6e7f2;
  /* 原 #9095a8 在白底仅 2.98:1 → #5f6781 提到 5.15:1 */
  color: #5f6781;
  font-size: 12px;
  font-weight: 800;
}
.step-dot.active {
  background: var(--primary-soft);
  color: var(--primary);
}
.step-dot.active .num {
  background: var(--primary);
  border-color: var(--primary);
  color: #fff;
}
.step-dot.done:not(.active) .num {
  background: #e9faf3;
  border-color: #bfe9d8;
  color: #158a65;
}
.step-dot:hover:not(.active) {
  color: #5b6280;
}
.step-dot-label {
  white-space: nowrap;
}
.workspace-main {
  display: block;
  min-width: 0;
}
.lesson-card {
  padding: 27px;
  min-height: 540px;
  /* P0：KaTeX 的 .katex-display 是 white-space:nowrap，
     会把 lesson-card 的 max-content 撑到 750px，手机端整页塌陷。
     加 min-width:0 让 grid/flex 能收缩，并允许公式块横向滚动而非撑宽父级。 */
  min-width: 0;
  max-width: 100%;
}
/* 学习台已去掉右栏大数字人，正文可略宽；超宽屏仍设上限，避免单行过长 */
@media (min-width: 1360px) {
  .lesson-body,
  .coach-bar {
    max-width: 960px;
  }
}
.lesson-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.step-list {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 22px 0 24px;
}
.step-list.two-steps .step {
  flex: 1;
  min-width: 140px;
  justify-content: center;
}
.teach-h3 {
  margin: 22px 0 8px;
  font-size: 16px;
  color: #2a3148;
}
.lesson-article {
  margin: 12px 0 18px;
  padding: 16px 18px;
  border: 1px solid #e7ebf4;
  border-radius: 14px;
  background: #fbfcff;
}
.lesson-article h4 {
  margin: 0 0 10px;
  font-size: 15px;
  color: #24324d;
}
.lesson-md {
  color: #3d465c;
  font-size: 14px;
  line-height: 1.85;
}
.lesson-md :deep(.md-h) {
  margin: 14px 0 8px;
  color: #2a3148;
}
.lesson-md :deep(.md-p) {
  margin: 0 0 10px;
}
.lesson-md :deep(.md-ul) {
  margin: 0 0 12px;
  padding-left: 1.2em;
}
.lesson-md :deep(.md-table-wrap) {
  overflow-x: auto;
  margin: 12px 0 14px;
  border: 1px solid #e2e7f2;
  border-radius: 12px;
  background: #fff;
}
.lesson-md :deep(.md-table) {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
}
.lesson-md :deep(.md-table th),
.lesson-md :deep(.md-table td) {
  border-bottom: 1px solid #e8ecf4;
  padding: 10px 12px;
  text-align: left;
  vertical-align: top;
  line-height: 1.55;
  color: #3d465c;
}
.lesson-md :deep(.md-table th) {
  background: #f3f6fb;
  color: #24324d;
  font-weight: 750;
}
.lesson-md :deep(.md-table tr:last-child td) {
  border-bottom: 0;
}
.lesson-md :deep(.md-arrow) {
  margin: 0 4px;
  color: #5b6f96;
  font-weight: 700;
}
.lesson-md :deep(.md-hr) {
  border: 0;
  border-top: 1px dashed #d9deea;
  margin: 14px 0;
}
.outline-fold {
  margin: 18px 0 8px;
  border: 1px dashed #d9deea;
  border-radius: 12px;
  padding: 10px 14px 12px;
  background: #f7f8fc;
}
.outline-fold summary {
  cursor: pointer;
  font-weight: 750;
  color: #3d4a66;
  font-size: 13px;
}
.outline-block {
  margin-top: 10px;
  font-size: 13px;
  color: #4a556c;
}
.outline-block ul {
  margin: 4px 0 0;
  padding-left: 1.2em;
}
.symbol-row {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 10px;
}
.symbol-chip {
  font-size: 11px;
  background: #fff;
  border: 1px solid #e2e7f2;
  border-radius: 999px;
  padding: 4px 9px;
  color: #52607a;
}
.symbol-chip b {
  color: #2f3d5c;
  margin-right: 4px;
}
.lesson-ppt-entry {
  margin-top: 22px;
  padding: 14px 16px;
  border: 1px solid #d7e3db;
  border-radius: 14px;
  background: #f3faf7;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}
.lesson-ppt-copy {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.lesson-ppt-copy b {
  font-size: 15px;
  color: #18352f;
}
.exit-teach {
  margin-top: 22px;
  padding-top: 16px;
  border-top: 1px solid #eceef5;
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
.ask-inline-open {
  margin-top: 8px;
  padding-top: 0;
  border-top: 0;
}
.step {
  display: flex;
  align-items: center;
  gap: 7px;
  background: #f7f7fb;
  color: #9095a8;
  border: 1px solid #edecf5;
  padding: 9px 11px;
  border-radius: 11px;
  font-size: 12px;
  font-weight: 700;
}
.step.active {
  background: var(--primary-soft);
  border-color: #dcd6ff;
  color: var(--primary);
}
.step.done {
  color: #438c83;
  background: #effaf7;
}
.step .num {
  width: 20px;
  height: 20px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  background: #fff;
  font-size: 10px;
}
.lesson-body h2 {
  font-size: 25px;
  margin: 5px 0 14px;
}
.lesson-body p {
  line-height: 1.95;
  color: #5b637d;
  font-size: 14px;
}
.intro-plain {
  margin: 0 0 10px;
  line-height: 1.75;
  color: #3d4458;
  font-size: 15px;
}
.concept-box {
  background: linear-gradient(135deg, #f7f5ff, #fafbff);
  border: 1px solid #e9e6ff;
  border-left: 4px solid var(--primary);
  border-radius: 14px;
  padding: 20px;
  margin: 20px 0;
}
.concept-box h4 {
  margin: 0 0 9px;
  color: #5249ac;
}
.formula {
  background: #262942;
  color: #fff;
  border-radius: 14px;
  padding: 19px 20px;
  margin: 18px 0;
  white-space: pre-line;
  line-height: 1.7;
  font-size: 13.5px;
}
.formula small {
  display: block;
  color: #b9bcdb;
  font-size: 11px;
  margin-bottom: 7px;
}
.case-tools {
  display: flex;
  justify-content: space-between;
  gap: 9px;
  margin: 16px 0;
  flex-wrap: wrap;
}
.case-title {
  font-weight: 820;
  font-size: 16px;
}
.help-note {
  padding: 11px 13px;
  background: #fff9ed;
  color: #a57e31;
  border: 1px solid #ffeed2;
  border-radius: 11px;
  font-size: 11px;
  line-height: 1.8;
}
.teach-actions {
  display: flex;
  justify-content: space-between;
  gap: 10px;
  border-top: 1px solid #eff0f5;
  margin-top: 26px;
  padding-top: 19px;
  flex-wrap: wrap;
}
.session-chip {
  margin: 14px 8px 0;
  padding: 12px 14px;
  border-radius: 14px;
  background: #1c1d30;
  color: #e8eaf8;
  font-size: 12px;
  line-height: 1.6;
}
.session-chip strong {
  display: block;
  font-size: 13px;
  margin-top: 4px;
}
.source-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 10px;
}
.coach-bar {
  margin-top: 22px;
  padding: 16px 18px;
  border-radius: 16px;
  background: linear-gradient(135deg, #f4f1ff, #eefbf7);
  border: 1px solid #e4e0ff;
  display: flex;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  align-items: center;
}
.coach-tip {
  font-size: 13px;
  color: #4f5670;
  margin-top: 4px;
  font-weight: 650;
}
.coach-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.ask-inline {
  margin-top: 18px;
  padding-top: 16px;
  border-top: 1px dashed #e4e6f0;
}
.ask-log {
  max-height: 240px;
  padding: 8px 0 12px;
}
.ask-suggest-row {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 10px;
}
.chip {
  border: 1px solid #e6e7f2;
  background: #fff;
  border-radius: 999px;
  padding: 7px 12px;
  font-size: 12px;
  line-height: 1.45;
  color: #5b6280;
  transition: border-color 0.15s ease, background 0.15s ease, color 0.15s ease;
}
.chip:hover {
  border-color: #cfc8f5;
  background: #f6f4ff;
  color: #4f46a8;
}
.msg-sources-label {
  font-weight: 700;
  display: block;
  margin-bottom: 3px;
}
.msg-sources-list {
  margin: 0;
  padding-left: 1.1em;
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.msg-sources-list li {
  line-height: 1.55;
}
.msg-sources {
  margin-top: 6px;
  font-size: 11px;
  color: #6b5fad;
  line-height: 1.6;
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.quiz {
  background: #fbfbff;
  border: 1px solid #ebebf5;
  border-radius: 16px;
  padding: 21px;
}
.option {
  display: flex;
  align-items: center;
  gap: 11px;
  border: 1px solid #e6e8f1;
  background: #fff;
  border-radius: 11px;
  padding: 12px 14px;
  margin: 9px 0;
  cursor: pointer;
  font-size: 13px;
}
.option.selected {
  border-color: #887bff;
  background: #f4f1ff;
}
.option.correct {
  border-color: #52b996;
  background: #e9faf3;
}
.option.incorrect {
  border-color: #eaa18c;
  background: #fff3ef;
}
.option input {
  width: auto !important;
  margin: 0 !important;
  accent-color: var(--primary);
}
.feedback {
  border-radius: 12px;
  padding: 14px 16px;
  font-size: 12px;
  line-height: 1.8;
  margin: 12px 0;
}
.feedback.good {
  background: #eafbf3;
  color: #2b7b5e;
}
.feedback.bad {
  background: #fff2ec;
  color: #a65c42;
}
.qa-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 320px;
  gap: 20px;
  margin-top: 24px;
}
.chat-card {
  overflow: hidden;
  display: flex;
  flex-direction: column;
  min-height: 620px;
}
.chat-head {
  border-bottom: 1px solid var(--border);
  padding: 20px 24px;
  display: flex;
  align-items: center;
  gap: 11px;
}
.chatlog {
  padding: 26px;
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 20px;
  max-height: 420px;
  overflow-y: auto;
}
.message {
  display: flex;
  gap: 10px;
  max-width: 94%;
}
.message.mine {
  align-self: flex-end;
  flex-direction: row-reverse;
}
.msg-icon {
  height: 31px;
  width: 31px;
  display: grid;
  place-items: center;
  border-radius: 11px;
  background: #efedff;
  color: #6758cf;
  font-size: 12px;
  font-weight: 850;
}
.message.mine .msg-icon {
  background: #e4f7ee;
  color: #2d8d77;
}
.msg-content {
  border-radius: 14px;
  background: #f6f7fb;
  padding: 14px 16px;
  font-size: 13px;
  line-height: 1.85;
  word-break: break-word;
}
.msg-content :deep(.katex-display) {
  margin: 0.6em 0;
  overflow-x: auto;
}
.panel-md {
  font-size: 12px;
  line-height: 1.8;
  color: #3f4660;
  margin-top: 8px;
}
/* P0：长公式自己横向滚动，不撑破卡片 */
.lesson-card :deep(.katex-display),
.lesson-md :deep(.katex-display),
.panel-md :deep(.katex-display) {
  max-width: 100%;
  overflow-x: auto;
  overflow-y: hidden;
}
.panel-md :deep(.katex-display) {
  margin: 0.5em 0;
  overflow-x: auto;
}
.message.mine .msg-content {
  background: #ebe8ff;
}
.msg-meta {
  font-size: 10px;
  color: #a5aab9;
  margin-top: 6px;
}
.composer {
  padding: 19px 22px;
  border-top: 1px solid var(--border);
}
.composer-box {
  border: 1px solid #e2e4ef;
  border-radius: 16px;
  padding: 12px 14px;
  background: #fafbff;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.8);
}
.composer-box:focus-within {
  border-color: #c8c3f2;
  background: #fff;
  box-shadow: 0 0 0 3px rgba(102, 88, 223, 0.08);
}
.composer-box textarea,
.composer textarea {
  display: block;
  width: 100%;
  border: 0;
  outline: 0;
  resize: none;
  min-height: 52px;
  max-height: 140px;
  padding: 2px 0;
  background: transparent;
  color: var(--ink);
  font: inherit;
  font-size: 14px;
  line-height: 1.65;
}
.composer-box textarea::placeholder,
.composer textarea::placeholder {
  color: #9aa1b5;
}
.composer-footer {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-top: 10px;
  padding-top: 10px;
  border-top: 1px solid #eceef5;
}
.qa-aside {
  padding: 20px;
  height: max-content;
}
.suggestion {
  display: block;
  width: 100%;
  border: 1px solid #eaeaf2;
  border-radius: 12px;
  padding: 13px;
  background: #fff;
  text-align: left;
  color: #59617d;
  font-size: 12px;
  line-height: 1.8;
  margin: 9px 0;
}
.mini-callout {
  background: #f1f0ff;
  border-radius: 13px;
  padding: 17px;
  font-size: 12px;
  color: #645a9a;
  line-height: 1.8;
}
.line {
  height: 1px;
  background: var(--border);
  margin: 18px 0;
}
.review-grid {
  display: grid;
  grid-template-columns: 1fr 340px;
  gap: 20px;
  margin-top: 23px;
}
.review-main {
  padding: 26px;
}
.review-detail {
  padding: 24px;
  height: max-content;
}
.tabs {
  display: flex;
  gap: 8px;
  border-bottom: 1px solid var(--border);
  padding-bottom: 13px;
  margin-bottom: 20px;
}
.tab {
  padding: 10px 15px;
  border: 0;
  border-radius: 10px;
  background: transparent;
  color: #8a90a6;
  font-weight: 750;
}
.tab.active {
  background: var(--primary-soft);
  color: var(--primary);
}
.wrong-item {
  padding: 16px;
  border-bottom: 1px solid var(--border);
}
.wrong-item h4 {
  margin: 0 0 8px;
  font-size: 14px;
}
.wrong-item p {
  font-size: 12px;
  color: #6e758f;
  margin: 4px 0;
}
.notice {
  font-size: 11px;
  line-height: 1.8;
  color: #9381a1;
  border-radius: 12px;
  background: #faf7ff;
  border: 1px solid #f1ebff;
  padding: 12px 14px;
}
.compact {
  font-size: 12px;
  color: #6c738c;
  line-height: 1.8;
}
.empty {
  padding: 40px 20px;
  text-align: center;
  color: #9aa0b3;
}
.footer-note {
  margin-top: 34px;
  color: #a2a5b8;
  font-size: 11px;
  text-align: center;
}
.tiny {
  font-size: 11px;
  color: var(--muted);
}
.err {
  color: var(--bad);
}
.mobile-only {
  display: none !important;
}
@media (max-width: 950px) {
  .workspace-main,
  .qa-grid,
  .review-grid,
  .catalog-layout,
  .stats-row,
  .three-cols {
    grid-template-columns: 1fr;
  }
  .topic-grid {
    grid-template-columns: 1fr;
  }
  /* P0：窄屏下让学习台卡片能收缩，不被内容 max-content 顶开 */
  .lesson-card,
  .lesson-body,
  .workspace-main {
    min-width: 0;
    max-width: 100%;
  }
}

/* —— 手机端（对齐原型：顶栏 + 底栏 + 单列可读） —— */
@media (max-width: 720px), (orientation: landscape) and (max-height: 500px) and (max-width: 1000px) and (pointer: coarse) {
  .desktop-only {
    display: none !important;
  }
  /* 手机端没有常驻侧栏，清掉为图标条预留的左侧空隙 */
  .shell {
    padding-left: 0 !important;
  }
  /* F8：复习页 tabs 会把卡片撑出视口 */
  .review-main {
    min-width: 0;
  }
  .mobile-only {
    display: flex !important;
  }
  .shell {
    display: flex;
    flex-direction: column;
    min-height: 100dvh;
    background: #f7f8fd;
  }
  .m-app-header {
    position: sticky;
    top: 0;
    z-index: 20;
    height: 58px;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    padding: 8px 14px;
    background: rgba(255, 255, 255, 0.94);
    border-bottom: 1px solid #ececf6;
    backdrop-filter: blur(12px);
  }
  .m-brand {
    display: flex;
    align-items: center;
    gap: 10px;
    min-width: 0;
  }
  .m-brand .brand-mark {
    width: 36px;
    height: 36px;
    font-size: 16px;
    flex: none;
  }
  .m-brand-text {
    min-width: 0;
  }
  .m-brand-text strong {
    display: block;
    font-size: 15px;
    color: #20223e;
  }
  .m-brand-text small {
    display: block;
    margin-top: 2px;
    font-size: 11px;
    color: #9299ad;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    max-width: 58vw;
  }
  .m-user-chip {
    width: 34px;
    height: 34px;
    border: 0;
    border-radius: 11px;
    background: #efeaff;
    color: #544ba7;
    font-weight: 800;
    flex: none;
  }
  .m-status-bar {
    display: flex !important;
    justify-content: space-between;
    gap: 8px;
    padding: 8px 14px 0;
    font-size: 11px;
    color: #8a91ab;
  }
  .main {
    flex: 1;
    min-width: 0;
  }
  .content {
    padding: 14px 14px calc(88px + env(safe-area-inset-bottom));
    max-width: none;
  }
  .m-bottom-nav {
    position: fixed;
    left: 0;
    right: 0;
    bottom: 0;
    z-index: 30;
    height: calc(64px + env(safe-area-inset-bottom));
    display: grid !important;
    grid-template-columns: repeat(4, 1fr);
    gap: 0;
    padding: 6px 8px calc(6px + env(safe-area-inset-bottom));
    background: #fff;
    border-top: 1px solid #ebeaf5;
    box-shadow: 0 -8px 24px rgba(40, 41, 90, 0.06);
  }
  .m-bottom-item {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 3px;
    border: 0;
    background: transparent;
    color: #989cb0;
    font-size: 11px;
    font-weight: 700;
    border-radius: 12px;
    min-width: 0;
    padding: 6px 0;
  }
  .m-bottom-item .m-ico {
    font-size: 14px;
    line-height: 1;
  }
  .m-bottom-item.active {
    color: #6c59e9;
    background: #f4f1ff;
  }
  .h1 {
    font-size: 22px;
    line-height: 1.35;
  }
  .h2 {
    font-size: 18px;
  }
  .sub {
    font-size: 13px;
    line-height: 1.7;
  }
  .content.home-mode,
  .content.qa-mode {
    height: auto;
    max-height: none;
    overflow: visible;
    padding: 12px 14px 88px;
  }
  .topbar.slim {
    height: 48px;
  }
  .hero,
  .hero.hero-compact {
    display: flex;
    flex-direction: column-reverse;
    min-height: 0;
    border-radius: 18px;
  }
  .hero-copy,
  .hero.hero-compact .hero-copy {
    padding: 14px 14px 16px;
  }
  .hero-brand,
  .hero.hero-compact .hero-brand {
    margin-bottom: 10px;
  }
  .hero-mark,
  .hero.hero-compact .hero-mark {
    width: 36px;
    height: 36px;
    font-size: 15px;
  }
  .hero-brand strong,
  .hero.hero-compact .hero-brand strong {
    font-size: 15px;
  }
  .hero h1,
  .hero.hero-compact h1 {
    font-size: 20px;
    max-width: none;
  }
  .hero-art,
  .hero.hero-compact .hero-art {
    width: 100%;
    min-height: 0;
    max-width: none;
    padding: 10px;
  }
  .hero-art :deep(.avatar-scene),
  .hero.hero-compact .hero-art :deep(.avatar-scene) {
    height: 220px;
  }
  .hero-buttons,
  .hero.hero-compact .hero-buttons {
    display: grid;
    grid-template-columns: 1fr;
    gap: 8px;
    margin-top: 10px;
  }
  .hero-buttons .btn {
    width: 100%;
  }
  .home-ask {
    justify-content: flex-start;
    padding: 4px 0 12px;
  }
  .home-ask-greet h2 {
    font-size: 20px;
  }
  .home-ask-box {
    border-radius: 22px;
  }
  .section-row {
    margin: 20px 0 12px;
    align-items: flex-start;
  }
  .section-label {
    display: none;
  }
  .stats-row,
  .three-cols,
  .topic-grid,
  .workspace-main,
  .review-grid,
  .catalog-layout {
    grid-template-columns: 1fr !important;
    gap: 12px;
  }
  .stat,
  .feature-card,
  .topic-card,
  .card {
    min-height: 0;
  }
  .feature-card {
    padding: 16px;
  }
  .catalog-head {
    display: block;
  }
  .catalog-topics-head {
    align-items: stretch;
  }
  .catalog-topics-head .search {
    width: 100%;
    min-width: 0;
  }
  .search {
    margin-top: 12px;
    width: 100%;
    min-width: 0;
  }
  .chapter-panel {
    display: flex;
    gap: 8px;
    overflow-x: auto;
    padding: 8px;
    -webkit-overflow-scrolling: touch;
  }
  .chapter-title {
    display: none;
  }
  .chapter-btn {
    white-space: nowrap;
    width: auto;
    flex: 0 0 auto;
  }
  .topic-card {
    padding: 16px;
  }
  .topic-card h3 {
    font-size: 16px;
  }
  .topic-card p {
    font-size: 12px;
  }
  .workspace-header {
    display: flex;
    flex-direction: column;
    align-items: stretch;
    gap: 10px;
    margin-bottom: 12px;
  }
  .workspace-actions {
    width: 100%;
    justify-content: space-between;
  }
  .step-dot-label {
    max-width: 4.5em;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .workspace-main {
    display: block;
    min-width: 0;
  }
  .lesson-card {
    padding: 16px 14px;
    min-height: 0;
  }
  .lesson-body h2 {
    font-size: 20px;
  }
  .lesson-body p,
  .lesson-md,
  .intro-plain {
    font-size: 14px;
    line-height: 1.85;
  }
  .exit-teach,
  .coach-actions,
  .composer-footer,
  .note-actions {
    display: flex;
    flex-direction: column;
    gap: 8px;
  }
  .exit-teach .btn,
  .coach-actions .btn,
  .composer-footer .btn,
  .note-actions .btn {
    width: 100%;
  }
  .coach-bar {
    flex-direction: column;
    align-items: stretch;
    gap: 10px;
  }
  .ask-inline,
  .ask-log,
  .chatlog {
    max-height: none;
  }
  .chatlog.ask-log {
    max-height: 42vh;
  }
  .message {
    max-width: 100%;
  }
  .tabs {
    overflow-x: auto;
    flex-wrap: nowrap;
    -webkit-overflow-scrolling: touch;
  }
  .tab {
    flex: 0 0 auto;
    white-space: nowrap;
  }
  .quiz,
  .option,
  .formula,
  .concept-box,
  .note-item {
    word-break: break-word;
  }
  .md-table-wrap {
    overflow-x: auto;
    -webkit-overflow-scrolling: touch;
  }
  .composer-box textarea {
    font-size: 14px;
  }
  .footer-note {
    font-size: 10px;
    margin-top: 18px;
    padding-bottom: 8px;
  }
}

/* —— 动效偏好：放在样式表末尾，确保覆盖上面所有 transition —— */
@media (prefers-reduced-motion: reduce) {
  .btn,
  .nav-item,
  .topic-card,
  .tab,
  .chip,
  .switch,
  .switch-knob,
  .step-dot,
  .player-btn,
  .option,
  .lecture-entry-wrap::after,
  .sidebar,
  .search,
  .btn-soft,
  .btn-primary,
  .step {
    transition: none !important;
    animation: none !important;
  }
  .switch.on .switch-knob {
    transform: translateX(17px);
  }
}

/* —— 子代理审查发现的补充修复 —— */
/* 课件入口副文案「41 页 · 全屏讲解」原 4.47:1，提到 5.15 */
.lesson-ppt-entry .tiny {
  color: #5f6781;
}
/* 首页提问区「知」徽标：渐变浅端白字仅 3.33:1，加深渐变 */
.home-ask-mark {
  background: linear-gradient(145deg, #6a5cd8, #5246c4);
}
/* D9：卡片简介原 #8d94a8 对比度仅 3.03:1，提高到 4.6:1 */
.topic-card p {
  color: #6b7290;
}
/* D10：答疑/右栏提示小字原 2.25:1 */
.qa-hint,
.composer-hint,
.ask-head-hint,
.ask-space .tiny {
  color: #6b7290;
}
/* D4：未选选项提交时的提示 */
.quiz-hint {
  margin: 10px 0 0;
  font-size: 12.5px;
  font-weight: 700;
  color: #b4632a;
}
/* D5：练习完成态 */
.quiz-done {
  border-style: dashed;
}
/* D6：搜索无结果 */
.empty-search {
  padding: 34px 24px;
  text-align: center;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
}
.empty-search p {
  margin: 0;
  color: var(--muted);
  font-size: 13px;
}
/* D11：Tab 组件语义（role/aria 由模板提供，这里只补非活动态对比度） */
.tab:not(.active) {
  color: #5f6781;
}

/* —— P2：对比度补到 AA 4.5:1 —— */
/* 步骤条未选中标签 2.74:1 */
.step,
.step-dot {
  color: #5f6781;
}
/* 浏览器语音播报 2.70:1 */
.player-sub,
.avatar-status .tiny {
  color: #626a85;
}
/* 标注提示 3.13:1 */
.tiny,
.topic-notes-mini,
.lesson-body .tiny {
  color: #6b7290;
}
/* 答疑空间右栏讲次标题 3.18:1 */
.ask-space .chapter-title,
.ask-space .tiny,
.qa-hint {
  color: #6b7290;
}
/* 首页「从…继续」4.17:1 */
.hero-continue-from {
  color: #4a635c;
}
/* 学习台副标题 4.38:1、系统提示 4.03:1 */
.workspace-header .tiny,
.msg-meta {
  color: #6b7290;
}
.quiz-head {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  margin-bottom: 10px;
}
.quiz-fav-btn.active {
  background: var(--primary-soft);
  color: var(--primary);
  border-color: transparent;
}
.quiz-actions { display: flex; gap: 8px; flex-wrap: wrap; }
.ask-only { display: none; }
.mobile-ask-dialog:not([open]) { display: none; }
@media (max-width: 720px), (orientation: landscape) and (max-height: 500px) and (max-width: 1000px) and (pointer: coarse) {
  .m-user-chip { width: 44px; height: 44px; }
  .mobile-header-actions { display: flex; flex: none; align-items: center; gap: 6px; }
  .mobile-spirit-toggle { min-height: 44px; flex: none; padding: 0 9px; border: 1px solid #ded8f5; border-radius: 10px; background: #fff; color: #514199; font: inherit; font-size: 13px; font-weight: 750; cursor: pointer; }
  .mobile-spirit-toggle[aria-pressed="true"] { background: #eee9ff; }
  .content.home-mode { padding-bottom: calc(88px + env(safe-area-inset-bottom)); }
  .hero.hero-compact { display: block; }
  .hero.hero-compact .hero-art, .hero.hero-compact .hero-brand { display: none; }
  .hero.hero-compact .hero-copy { padding: 20px 16px 16px; }
  .hero.hero-compact .hero-buttons { display: flex; flex-direction: column; align-items: stretch; }
  .hero-continue { order: -1; align-items: stretch; }
  .hero-continue-from { order: -1; margin-block: 0 6px; }
  .hero-buttons .btn, .topic-card .btn, .note-actions .btn, .coach-actions .btn { min-height: 44px; }
  .topic-card { display: flex; flex-direction: column; }
  .topic-card > :last-child { margin-top: auto; }
  .workspace-header .mobile-back { align-self: flex-start; align-items: center; min-height: 44px; }
  .workspace-header .tiny { font-size: 13px; }
  .workspace-actions .step-dots { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); width: 100%; gap: 4px; }
  .workspace-actions .step-dot { min-height: 44px; min-width: 0; padding: 4px 2px; display: flex; justify-content: center; gap: 4px; }
  .step-dot-label { max-width: none; overflow: visible; white-space: normal; }
  .step-dot .num { flex: none; }
  .lesson-body p, .lesson-md, .intro-plain { font-size: 16px; line-height: 1.75; }
  .lesson-card, .msg-content, .message > div:last-child { min-width: 0; }
  .lesson-md, .msg-content { overflow-wrap: anywhere; }
  .quiz .option { display: grid; grid-template-columns: auto auto minmax(0,1fr); align-items: start; gap: 8px; min-height: 44px; }
  .quiz .option input { margin-top: 3px; }
  .quiz-head { gap: 8px; }
  .quiz-fav-btn { flex: none; min-height: 44px; }
  .quiz-after-options { display: flex; flex-direction: column; }
  .quiz-after-options .quiz-actions { order: -1; display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); }
  .quiz-actions .btn { min-height: 44px; padding-inline: 6px; }
  .quiz-actions .btn-primary { grid-column: 1; grid-row: 1; }
  .mobile-qa { height: var(--mobile-visible-height, 100dvh); min-height: 0; }
  .mobile-qa .m-app-header, .mobile-qa .m-status-bar { flex: none; }
  .mobile-qa .main { min-height: 0; display: flex; flex-direction: column; }
  .mobile-qa .content.qa-mode { flex: 1; min-height: 0; display: flex; flex-direction: column; padding: 8px 10px calc(68px + env(safe-area-inset-bottom)); }
  .mobile-qa:has(.composer textarea:focus) .m-bottom-nav { display: none !important; }
  .mobile-qa:has(.composer textarea:focus) .content.qa-mode { padding-bottom: 4px; }
  .mobile-qa:has(.composer textarea:focus) .m-app-header,
  .mobile-qa:has(.composer textarea:focus) .m-status-bar { display: none !important; }
  .mobile-ask-dialog { width: min(calc(100% - 20px), 520px); max-width: none; max-height: calc(var(--mobile-visible-height, 100dvh) - 20px); margin: auto; padding: 12px; border: 1px solid var(--border); border-radius: var(--radius); color: var(--ink); background: #fff; overflow: auto; }
  .mobile-ask-dialog::backdrop { background: rgba(24, 38, 63, .46); }
  .mobile-ask-header { display: flex; align-items: start; justify-content: space-between; gap: 8px; margin-bottom: 8px; }
  .mobile-ask-header h2 { margin: 0; font-size: 18px; }
  .mobile-ask-header p { margin: 4px 0; font-size: 13px; color: var(--muted); }
  .mobile-ask-header .btn { min-height: 44px; flex: none; }
  .mobile-ask-dialog .chatlog.ask-log { max-height: min(32vh, 240px); }
  .mobile-ask-dialog .composer-footer, .composer-box .composer-footer { flex-direction: row; justify-content: flex-end; }
  .composer-box .composer-footer .btn { width: auto; min-height: 44px; min-width: 64px; }
  .composer-box textarea { font-size: 16px; }
}
@media (max-width: 720px), (orientation: landscape) and (max-height: 500px) and (max-width: 1000px) and (pointer: coarse) {
  /* 2.1 首页两个按钮整行 —— 根因：.hero-copy 是 flex + align-items:flex-start，
     .hero-buttons 被收缩到内容宽度（实测仅 165px） */
  .hero.hero-compact .hero-copy {
    align-items: stretch;
  }
  .hero-buttons,
  .hero.hero-compact .hero-buttons {
    display: flex;
    flex-direction: column;
    align-items: stretch;
    width: 100%;
    gap: 10px;
  }
  .hero-buttons > .btn,
  .hero-continue,
  .hero-continue .btn {
    width: 100%;
  }
  .hero-continue {
    order: -1;               /* 「继续学习」在主按钮位置（上） */
  }
  .hero-buttons .btn {
    justify-content: center;
    text-align: center;
  }
  /* 「上次学到 · 讲解」移到按钮下方居中 */
  .hero-continue-from {
    order: 1;
    text-align: center;
    margin-block: 2px 0;
    max-width: none;
  }

  /* 2.2 预设问题竖排，一行一个，填住下方空白 */
  .home-ask-presets {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    width: 100%;
    gap: 8px;
    justify-content: stretch;
  }
  .home-ask-presets .chip {
    width: 100%;
    min-height: 44px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    border-radius: 12px;
    padding: 10px 14px;
    text-align: left;
    font-size: 14px;
  }
  .home-ask-presets .chip::after {
    content: "›";
    color: #9aa0bb;
    font-size: 16px;
    line-height: 1;
    flex: none;
  }
}

/* 记录页讲次行：桌面也用小圆角，避免手机上沿用过大的 concept-box */
.concept-box .cb-main { min-width: 0; }
.concept-box .cb-sub {
  margin: 3px 0 0;
  font-size: 12px;
  color: #6b7290;
  line-height: 1.45;
}
.concept-box .cb-go { flex: none; }

@media (max-width: 720px), (orientation: landscape) and (max-height: 500px) and (max-width: 1000px) and (pointer: coarse) {
  /* 4.1 三个标签等分，不横向滚动 */
  .review-main .tabs {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 6px;
    overflow: visible;
    padding-bottom: 10px;
    margin-bottom: 14px;
  }
  .review-main .tab {
    flex: none;
    min-width: 0;
    padding: 10px 4px;
    font-size: 12px;
    line-height: 1.3;
    text-align: center;
    white-space: normal;
    word-break: keep-all;
  }

  /* 4.2 讲次卡改列表行：左标题+副信息，右「进入」 */
  .concept-box {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    padding: 10px 14px;
    margin: 0 0 6px;
    border-radius: 12px;
  }
  .concept-box:last-child { margin-bottom: 0; }
  .concept-box h4 {
    margin: 0;
    font-size: 15px;
    line-height: 1.4;
    color: #2a3148;
  }
  .concept-box .cb-sub { margin-top: 3px; }
  .concept-box .cb-go {
    min-height: 38px;
    padding: 0 16px;
    margin: 0 !important;
  }
}

</style>
