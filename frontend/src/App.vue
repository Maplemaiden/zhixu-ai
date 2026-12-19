<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from "vue";
import { api } from "./api";
import { useAuth } from "./composables/useAuth";
import { prefetchLines, useSpeech, warmClassroomOpenings } from "./composables/useSpeech";
import {
  addFavorite,
  addWrong,
  isFavorite,
  isWrong,
  recordQuizAnswer,
  removeFavorite,
  removeWrong,
  saveProgress,
  store,
  switchStoreUser,
  toggleFavorite,
  toggleWrong,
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
import NoteSnapImg from "./components/NoteSnapImg.vue";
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
import { chapterIdForMethod, deckForChapter, hasLectureDeck } from "./data/lectureSlides";
import { narrativeFor } from "./data/topicNarratives";
import { renderRichText } from "./utils/renderRichText";
import { clipForSpeak, readingBodyForSpeak, readingTitleForSpeak, stripAskSourceCitations } from "./utils/speakPlain";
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
const classroomStartPage = ref(0);
/** 全屏课件返回去处：lesson | catalog | review */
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
  const lectureTitle = hit?.chapter?.title || hit?.topic?.title || "第二讲 · 风险型决策";
  return {
    topicId: id,
    chapterId: hit?.chapter?.id || "ch2",
    /** 大标题用课程名，勿再堆两个「第N讲」 */
    courseName: course.name || "决策理论与方法",
    lectureTitle,
    eyebrow: "今天，从这里开始",
    greetLine: "你好，今天我们学",
    continueFrom: lectureTitle,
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
function openClassroom(chapterId, from = "catalog", startPage = null) {
  if (!hasLectureDeck(chapterId)) return;
  const already = view.value === "classroom" && classroomChapterId.value === chapterId;
  const page =
    startPage == null
      ? already
        ? classroomStartPage.value
        : 0
      : Math.max(0, Math.floor(Number(startPage) || 0));
  classroomStartPage.value = page;
  classroomReturn.value =
    from === "lesson" ? "lesson" : from === "review" ? "review" : already ? classroomReturn.value : "catalog";
  if (already) {
    pptRef.value?.goToPage?.(page, { silent: from === "review" });
    return;
  }
  hardStopAllSpeech();
  // 必须在点击手势里解锁音频，否则挂载后再 Audio.play 会被浏览器拦住
  unlockMediaPlayback();
  warmClassroomOpenings(chapterId);
  classroomChapterId.value = chapterId;
  askOpen.value = false;
  view.value = "classroom";
}

function leaveClassroom() {
  classroomStartPage.value = 0;
  if (classroomReturn.value === "lesson") go("lesson");
  else if (classroomReturn.value === "review") {
    reviewTab.value = "notes";
    go("review");
  } else go("catalog");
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

function isPptNote(note) {
  return note?.source === "ppt";
}

function openNoteTarget(note) {
  if (isPptNote(note)) {
    const chId = chapterIdForMethod(note.method_id);
    if (chId && hasLectureDeck(chId)) {
      openClassroom(chId, "review", note.section_index ?? 0);
      return;
    }
  }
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

async function onPptSnapshot(payload) {
  const page = payload?.pageIndex ?? 0;
  const loc = activeDeck.value?.chapterTitle || String(payload?.title || "").trim() || "课件";
  const mid = activeDeck.value?.methodId || methodId.value;
  try {
    const data = await api.createNote({
      method_id: mid,
      quote: `第${page + 1}页 · ${loc}`.slice(0, 2000),
      section_index: page,
      color: "rose",
      tag: "课件",
      remark: "",
      source: "ppt",
      image_base64: payload?.dataUrl || "",
    });
    const item = data.item;
    allNotes.value = [item, ...allNotes.value.filter((n) => n.id !== item.id)];
    if (item.method_id === methodId.value) {
      topicNotes.value = [item, ...topicNotes.value.filter((n) => n.id !== item.id)];
    }
    pptRef.value?.onSnapDone?.(true, "已记入我的标注");
  } catch (e) {
    pptRef.value?.onSnapDone?.(false, e?.message || "截图未保存");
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
  quizLines.push("不会的题目可以直接追问；答错会进入错题记录；蒙对或想回头再练，可点「加入错题库」。");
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
    const answer = stripAskSourceCitations(res.answer);
    askResult.value = { ...res, answer };
    pushTopicChat(topicAtAsk, {
      role: "assistant",
      text: answer,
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
  if (askResult.value?.answer) speakText(clipForSpeak(stripAskSourceCitations(askResult.value.answer), 280));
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
const currentQuizInWrong = computed(() => {
  const q = currentQuiz.value;
  if (!q) return false;
  return isWrong(activeTopicId.value, q.id, q.question);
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

function currentQuizWrongPayload() {
  const item = currentQuiz.value;
  if (!item || item.type !== "choice") return null;
  const rightKey = quizFeedback.value?.answer ?? item.answer;
  const chosenKey = quizChoice.value;
  return {
    topic: activeTopicId.value,
    questionId: item.id,
    question: item.question,
    chosen:
      chosenKey != null
        ? `${chosenKey}. ${item.options?.[chosenKey] ?? ""}`
        : "手动加入",
    correct: rightKey != null ? `${rightKey}. ${item.options?.[rightKey] ?? ""}` : "",
    reason: quizFeedback.value?.reason || item.reason || "手动加入错题库，回头再练。",
    options: item.options || null,
    manual: true,
  };
}

function toggleCurrentWrong() {
  const payload = currentQuizWrongPayload();
  if (!payload) return;
  const nowIn = toggleWrong(payload);
  quizHint.value = nowIn ? "已加入错题库，可在「复习与记录」里重做。" : "已从错题库移除。";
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
    :user-id="user?.id || ''"
    :start-page="classroomStartPage"
    @back="leaveClassroom"
    @open-topic="(id) => openTopic(id)"
    @speech="onClassroomSpeech"
    @snapshot="onPptSnapshot"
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
        <svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M3 10 12 3l9 7v10a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1Z" /></svg>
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
        <svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 6Q8 3 2 5v14q6-2 10 1 4-3 10-1V5q-6-2-10 1Zm0 0v14" /></svg>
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
        <svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3a9 9 0 0 0-7.8 13.5L3 21l4.5-1.2A9 9 0 1 0 12 3Z" />
          <path d="M9.6 9.8C9.6 8.47 10.66 7.55 12 7.55c1.33 0 2.4.95 2.4 2.25 0 1.1-.73 1.69-1.56 2.25-.49.33-.84.71-.84 1.4" />
          <circle cx="12" cy="16.35" r=".82" fill="currentColor" stroke="none" /></svg>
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
        <svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 17v4l5-4h9a3 3 0 0 0 3-3V7a3 3 0 0 0-3-3H6a3 3 0 0 0-3 3v7q0 2 1 3Zm4-6h8m-4-4v8" /></svg>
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
        <svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 4a1 1 0 0 1 1-1h12a1 1 0 0 1 1 1v17l-7-4-7 4Zm4 4h6m-6 4h4" /></svg>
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

    <main class="main" :class="{ 'wide-workspace': ['home', 'catalog', 'qa', 'review'].includes(view) }">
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
                <p class="hero-eyebrow desktop-only">{{ homeContinue.eyebrow }}</p>
                <p class="hero-eyebrow mobile-only">按自己的节奏学</p>
                <h1 class="desktop-only">
                  <span class="hero-greet">{{ homeContinue.greetLine }}</span>
                  <span class="hero-topic">{{ homeContinue.courseName }}</span>
                </h1>
                <h1 class="mobile-only">{{ homeContinue.courseName }}</h1>
                <div class="hero-buttons">
                  <span class="hero-continue-from desktop-only">从「{{ homeContinue.continueFrom }}」继续</span>
                  <span class="hero-continue-from mobile-only">{{ store.progress[homeContinue.topicId] ? `上次学到 · ${(topicHasComputeLab(homeContinue.topicId) ? ["讲解", CASE_PART, "决策现场", "做题答疑"] : ["讲解", CASE_PART, "做题答疑"])[clampSection(store.progress[homeContinue.topicId].section, homeContinue.topicId)]}` : "从讲解开始，读完可以做题或提问" }}</span>
                  <button class="btn" type="button" @click="go('catalog')"><span class="desktop-only">开始学习</span><span class="mobile-only">查看全部课程</span></button>
                  <div class="hero-continue">
                    <button
                      class="btn btn-primary"
                      type="button"
                      @click="openTopic(homeContinue.topicId, { resume: true })"
                    >
                      {{ mobileUI && !store.progress[homeContinue.topicId] ? "开始本讲 →" : "继续学习 →" }}
                     </button>
                  </div>
                </div>
              </div>
            </section>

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

            <section class="home-ask" aria-label="向知知提问">
              <div class="home-ask-greet">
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
                    <svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 4h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V6q0-2 2-2ZM3 17l5-5 4 4 4-6 5 6M8 8h.01" /></svg>
                  </button>
                  <button
                    class="home-ask-send"
                    type="submit"
                    :disabled="(!homeAsk.trim() && !homeAskImage) || !backendOk"
                    title="发送并进入答疑空间" aria-label="发送并进入答疑空间"
                  >
                    <svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 20V4m-7 7 7-7 7 7" /></svg>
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
              <svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M18 10a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0Zm-2 6 5 5" /></svg>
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
              <div class="tiny">{{ lec.chapterTitle }}</div>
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
                  <h3>本讲练习已完成</h3>
                  <p class="tiny">共 {{ choiceQuizzes.length }} 题。可以重做一遍，或回到讲解继续看。</p>
                  <div style="display: flex; gap: 8px; flex-wrap: wrap; margin-top: 12px">
                    <button class="btn btn-primary" type="button" @click="restartQuiz">再做一遍</button>
                    <button class="btn" type="button" @click="gotoSection(0)">返回讲解</button>
                  </div>
                </div>
                <div class="quiz" v-else-if="currentQuiz?.type === 'choice'">
                  <div class="quiz-head">
                    <h3>{{ currentQuiz.question }}</h3>
                    <div class="quiz-head-actions">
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
                    <button
                      class="btn btn-small quiz-wrong-btn"
                      type="button"
                      :class="{ active: currentQuizInWrong }"
                      :aria-pressed="currentQuizInWrong"
                      :title="currentQuizInWrong ? '从错题库移除' : '加入错题库，蒙对也可回头再练'"
                      @click="toggleCurrentWrong"
                    >
                      {{ currentQuizInWrong ? "已在错题库" : "加入错题库" }}
                    </button>
                    </div>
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
                          v-html="renderRichText(m.role === 'assistant' ? stripAskSourceCitations(m.text) : m.text, { math: m.role !== 'user' })"
                        />
                        <div class="msg-meta">{{ m.role === "user" ? "学生" : m.topic || "课程回答" }}</div>
                      </div>
                    </div>
                  </div>
                  <div class="composer-box">
                    <textarea
                      ref="askInputEl"
                      aria-label="课中追问"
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
                  <NoteSnapImg v-if="n.image_name" :note-id="n.id" :alt="n.quote" />
                  <blockquote>「{{ n.quote }}」</blockquote>
                  <p v-if="n.remark" class="note-remark">{{ n.remark }}</p>
                  <div class="note-actions">
                    <button class="btn btn-small btn-soft" type="button" @click="openNoteTarget(n)">
                      {{ isPptNote(n) ? "回到课件" : "回到原文" }}
                    </button>
                    <button class="btn btn-small" type="button" @click="removeNote(n.id)">删除</button>
                  </div>
                </div>
              </div>
            </div>
            <aside class="card review-detail">
              <h3>学习数据</h3>
              <p class="compact"><span>账号：</span><span>{{ user?.username }}</span></p>
              <p class="compact"><span>错题数：</span><span>{{ store.wrong.length }}</span></p>
              <p class="compact"><span>星标数：</span><span>{{ store.favorites.length }}</span></p>
              <p class="compact"><span>标注数：</span><span>{{ noteCount }}</span></p>
            </aside>
          </div>
        </template>
      </div>
    </main>

    <nav class="m-bottom-nav mobile-only" aria-label="手机底部导航">
      <button type="button" class="m-bottom-item" :aria-current="view === 'home' ? 'page' : undefined" :class="{ active: view === 'home' }" @click="go('home')">
        <svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M3 10 12 3l9 7v10a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1Z" /></svg>
        <span>首页</span>
      </button>
      <button
        type="button"
        class="m-bottom-item"
        :aria-current="view === 'catalog' || view === 'lesson' ? 'page' : undefined"
        :class="{ active: view === 'catalog' || view === 'lesson' }"
        @click="go('catalog')"
      >
        <svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 6Q8 3 2 5v14q6-2 10 1 4-3 10-1V5q-6-2-10 1Zm0 0v14" /></svg>
        <span>课程</span>
      </button>
      <button type="button" class="m-bottom-item" :aria-current="view === 'qa' ? 'page' : undefined" :class="{ active: view === 'qa' }" @click="openQaSpace()">
        <svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3a9 9 0 0 0-7.8 13.5L3 21l4.5-1.2A9 9 0 1 0 12 3Z" />
          <path d="M9.6 9.8C9.6 8.47 10.66 7.55 12 7.55c1.33 0 2.4.95 2.4 2.25 0 1.1-.73 1.69-1.56 2.25-.49.33-.84.71-.84 1.4" />
          <circle cx="12" cy="16.35" r=".82" fill="currentColor" stroke="none" /></svg>
        <span>答疑</span>
      </button>
      <button
        type="button"
        class="m-bottom-item"
        :class="{ active: view === 'review' }"
        :aria-current="view === 'review' ? 'page' : undefined"
        @click="go('review')"
      >
        <svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 4a1 1 0 0 1 1-1h12a1 1 0 0 1 1 1v17l-7-4-7 4Zm4 4h6m-6 4h4" /></svg>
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
/* 平展的目录与正文轴。侧栏仍在原位折叠。 */
.boot-screen { min-height: 100dvh; display: grid; place-items: center; color: var(--muted); }
.shell { display: flex; min-height: 100dvh; --gutter: clamp(24px, 3.5vw, 48px); --inset: 16px; }
.sidebar {
  position: sticky;
  top: 0;
  display: flex;
  flex: none;
  flex-direction: column;
  gap: 4px;
  width: 192px;
  padding: 24px 12px 18px;
  height: 100dvh;
  overflow-y: auto;
  scrollbar-width: thin;
  border-right: 1px solid var(--border);
  background: var(--bg);
  color: var(--nav-text);
  transition: width .18s;
}
.sidebar > * { flex: none; }
.brand, .user-mini, .nav-item { display: flex; align-items: center; gap: 12px; }
.brand { padding: 0 0 24px 12px; color: var(--ink); gap: 6px; }
.brand-mark, .user-icon { display: none; }
.brand-copy { min-width: 0; }
.brand-text { font-size: 1.25rem; font-weight: 700; }
.brand-sub { font-size: .8125rem; color: var(--muted); margin-top: 4px; }
.sidebar button { background: transparent; border: 0; border-radius: var(--radius); }
.sidebar-toggle { min-width: var(--tool); min-height: var(--tool); margin-left: auto; padding: 0; font-size: 1.625rem; line-height: 1; color: var(--nav-text); }
.nav-item { padding: 8px 12px; min-height: 48px; font-size: 1rem; font-weight: 500; text-align: left; }
.nav-item .ui-icon { width: 20px; height: 20px; stroke-width: 1.65; }
.nav-item.active { background: var(--nav-active); font-weight: 700; color: var(--ink); }
.nav-short { display: none; }
.sidebar-bottom { margin-top: auto; border-top: 1px solid var(--border); padding-top: 14px; }
.user-mini { padding-inline: 12px; align-items: flex-start; }
.user-meta { min-width: 0; overflow-wrap: anywhere; color: var(--ink); font-size: .9375rem; font-weight: 600; }
.user-meta small { display: block; color: var(--muted); font-size: .8125rem; font-weight: 400; }
.logout-link, .collapsed-logout { color: var(--primary); min-height: var(--tool); min-width: 44px; font-size: .875rem; padding-inline: 4px; }
.sidebar.collapsed { width: 76px; padding-inline: 10px; }
.collapsed .brand { flex-direction: column; padding: 0 0 8px; }
.collapsed .sidebar-toggle { margin-left: 0; }
.collapsed .brand-mark, .collapsed .user-icon { display: block; color: var(--ink); font-size: 1.125rem; font-weight: 700; }
.collapsed .brand-copy, .collapsed .user-meta, .collapsed .nav-label { display: none; }
.collapsed .nav-item, .collapsed .user-mini { justify-content: center; padding-inline: 0; }
.collapsed .nav-item { flex-direction: column; gap: 2px; }
.collapsed .nav-short { display: block; font-size: .75rem; }
.collapsed .sidebar-bottom { display: grid; justify-items: center; gap: 6px; }
.main { flex: 1; min-width: 0; background: var(--surface); }
.topbar { position: sticky; top: 0; z-index: 10; display: flex; align-items: center; min-height: 52px; background: var(--surface); }
.breadcrumb, .content { margin-inline: auto; width: min(var(--paper), 100% - 2 * var(--gutter)); }
.breadcrumb { font-size: .875rem; line-height: 1.5; padding-block: 18px 12px; border-bottom: 1px solid var(--border); color: var(--muted); overflow-wrap: anywhere; }
.content { padding-block: 32px 56px; }
.content.qa-mode { padding-block: 16px; height: calc(100dvh - 52px); min-height: 390px; }
.content:has(> .workspace-main, > .review-grid) { padding-bottom: 224px; }
.mobile-only { display: none; }
@media (min-width: 721px) and (max-width: 1199px) {
  .shell { --gutter: clamp(18px, 2.6vw, 30px); --inset: 12px; }
  .sidebar:not(.collapsed) { width: clamp(168px, 18vw, 188px); padding-inline: 8px; }
  .brand { padding-left: 6px; }
  .brand-sub { font-size: .75rem; }
  .nav-item { padding-inline: 8px; gap: 8px; }
  .user-mini { padding-inline: 6px; }
}

/* 控件与正文使用同一张纸，不再把每一节装进卡片。 */
.card, .hero, .home-ask-box { min-width: 0; }
.h1, .h2, .lesson-body h2, .home-ask h2, .review-detail h3 { margin: 0; font-weight: 700; line-height: 1.45; }
.h1, .hero-topic, .hero h1.mobile-only {
  font: 700 var(--title-size) / var(--title-leading) var(--heading);
  color: var(--ink);
  overflow-wrap: anywhere;
}
.content > .h1 { font-family: var(--sans); }
.h2, .lesson-body h2, .home-ask h2 { font-size: 1.375rem; }
.tiny, .compact { font-size: .875rem; color: var(--muted); line-height: 1.65; }
.btn, .chip, .home-ask-send, .home-ask-attach-btn, .home-ask-attach-clear, .mobile-spirit-toggle, .m-user-chip {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: var(--hit);
  padding: 8px 16px;
  border: 1px solid var(--control-line);
  border-radius: var(--radius);
  color: var(--text);
  background: var(--surface);
  font-weight: 600;
  font-size: .9375rem;
  line-height: 1.45;
}
.btn.mobile-only { display: none; }
.btn-small { padding: 6px 16px; font-size: .9375rem; }
.btn-soft { color: var(--primary); }
.mobile-spirit-toggle[aria-pressed="true"] { background: var(--primary-soft); border-color: var(--primary); }
.btn-primary, .home-ask-send { background: var(--primary); border-color: transparent; color: #fff; }
.chip {
  justify-content: space-between;
  gap: 12px;
  text-align: left;
  border: 0;
  border-bottom: 1px solid var(--border);
  border-radius: 0;
  padding: 10px 4px;
  min-height: 48px;
  font-weight: 500;
  font-size: 1rem;
  color: var(--primary);
}
.chip::after { content: "›"; font-size: 1.125rem; }
.btn:disabled, .home-ask-send:disabled, .home-ask-attach-btn:disabled { color: var(--muted); background: var(--disabled); border-color: transparent; }
.pill { font-size: .875rem; font-weight: 500; line-height: 1.55; color: var(--muted); }
.empty, .empty-search { color: var(--muted); text-align: center; padding: 32px 16px; overflow-wrap: anywhere; }
.err, .home-ask-image-err { color: var(--bad); margin: 8px 0; font-size: .875rem; }

/* 按侧栏以外的可用宽度排版。右侧跨行，但不拉伸首页知知的可见性观察区。 */
.content.home-mode { container: page / inline-size; }
.home-screen {
  display: grid;
  grid-template-columns: minmax(0, 1fr) min(37%, 414px);
  grid-template-rows: max-content 1fr;
  align-items: start;
  gap: 24px 3cqi;
}
.hero { padding-block: 8px 24px; border-bottom: 1px solid var(--border); overflow-wrap: anywhere; }
.hero-glow { display: none; }
.hero-copy { min-width: 0; align-self: center; }
.hero-eyebrow, .eyebrow { color: var(--muted); font-size: .875rem; font-weight: 550; line-height: 1.57; margin: 0 0 8px; }
.hero h1 { margin: 0; text-wrap: pretty; }
.hero h1.desktop-only { font: 500 1.0625rem / 1.75 var(--sans); color: var(--text); }
.hero-greet { display: block; }
.hero-topic { display: block; margin-top: 10px; color: var(--ink); }
.hero-buttons { display: grid; grid-template-columns: auto auto; justify-content: start; gap: 24px 12px; margin-top: 16px; }
.hero-buttons .btn { width: 100%; min-height: 46px; padding-inline: 20px; font-size: 1rem; }
.hero-continue-from { grid-column: 1 / -1; font-size: .9375rem; line-height: 1.65; color: var(--muted); }
.hero-art { min-width: 0; grid-area: 1 / 2 / 3; margin-top: 8px; }
.hero-art > .avatar-panel { padding: 0; }
.home-ask { min-width: 0; width: min(100%, var(--measure)); overflow-wrap: anywhere; }
.home-ask-greet { margin-bottom: 16px; }
.home-ask-box {
  padding: 12px 14px 8px;
  border: 1px solid #888f84;
  border-radius: 20px;
  background: #fff;
  box-shadow: 0 2px 10px #2228200a;
}
.home-ask-box textarea, .composer-box textarea {
  width: 100%;
  min-width: 0;
  display: block;
  background: transparent;
  border: none;
  padding: 4px;
  font-size: 1rem;
  line-height: 1.6;
  min-height: 52px;
  resize: vertical;
}
.home-ask-bar, .composer-footer { display: flex; justify-content: flex-end; align-items: center; gap: 8px; }
.home-ask-bar { flex-wrap: wrap; }
.home-ask-tag { margin-right: auto; font-size: .875rem; color: var(--muted); }
.home-ask-send, .home-ask-attach-btn, .home-ask-attach-clear { width: 44px; height: 44px; padding: 0; border-radius: 12px; }
.home-ask-attach-btn:enabled { background: var(--bg); border-color: transparent; }
.home-ask-attach { display: flex; align-items: center; gap: 8px; margin-bottom: 8px; }
.home-ask-attach img { width: 72px; height: 64px; border-radius: var(--radius); object-fit: contain; }
.home-ask-attach-clear { font-size: 1.375rem; color: var(--bad); border: 0; }
.home-ask-presets, .ask-suggest-row { display: grid; grid-template-columns: minmax(0, 1fr); margin-top: 16px; }
/* 高桌面：把可用高度分给提问区和知知。以 900px 为上限，内容仍可自然增高。 */
@media (min-width: 1320px) and (min-height: 800px) and (pointer: fine) {
  @container page (min-width: 1000px) {
    .home-screen {
      --home-rise: clamp(0px, (100dvh - 760px) / 7, 20px);
      padding-top: calc(.6 * var(--home-rise));
      row-gap: calc(24px + .8 * var(--home-rise));
    }
    .hero { padding-bottom: calc(24px + .2 * var(--home-rise)); }
    .home-ask-greet { margin-bottom: calc(16px + .2 * var(--home-rise)); }
    /* 放大现有学习入口，收紧上方空段以保持提问区原位。 */
    .hero-buttons { row-gap: 16px; }
    .hero-buttons .btn { min-block-size: 54px; font-size: 1.0625rem; font-weight: 650; }
    .hero-buttons > .btn { min-inline-size: 168px; background: var(--primary-soft); color: var(--primary); }
    .hero-continue .btn { min-inline-size: 176px; }
    /* 至少三行正文和上下内边距，避免在临界高度出现半行。 */
    .home-ask-box textarea { min-height: max(3lh + 8px, 52px + 3.6 * var(--home-rise)); }
    .home-ask-presets { margin-top: calc(16px + .3 * var(--home-rise)); }
    .home-ask-presets > .chip { min-height: calc(48px + .8 * var(--home-rise)); }
  }
}
@container page (width < 940px) {
  .home-screen { grid-template-columns: minmax(0, 1fr) min(36%, 322px); }
}
@container page (width < 748px) {
  .home-screen { grid-template-columns: minmax(0, 1fr); grid-template-rows: auto; gap: 14px; }
  .hero { padding-block: 0; border: 0; }
  .hero-art { grid-area: auto; margin-top: 0; }
  .hero-buttons { row-gap: 14px; margin-top: 10px; }
  .home-ask-greet { margin-bottom: 10px; }
}

/* 目录按讲分节。右侧只放该讲的状态和原有大纲。 */
.catalog-topics-head, .topic-card-top, .topic-card-footer {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
}
.catalog-topics-head { justify-content: space-between; margin: 32px 0 16px; }
.search { width: min(100%, 288px); display: flex; min-height: 44px; border-radius: var(--radius); border: 1px solid var(--control-line); padding-inline: 12px; align-items: center; gap: 8px; color: var(--muted); }
.search input { width: 100%; min-width: 0; min-height: 44px; border: 0; color: var(--ink); background: transparent; }
:is(.search, .home-ask-box, .composer-box):focus-within { outline: 3px solid var(--focus); outline-offset: 2px; }
:is(.search input, .home-ask-box textarea, .composer-box textarea):focus-visible { outline: none; }
.topic-grid { container: index / inline-size; }
.topic-card {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(160px, 25%);
  align-items: start;
  column-gap: clamp(32px, 6cqi, 72px);
  border-top: 1px solid var(--border);
  padding-block: 28px;
  overflow-wrap: anywhere;
}
.topic-card > * { grid-column: 1; min-width: 0; }
.topic-card-top { grid-area: 1 / 2; align-self: center; font-weight: 550; }
.topic-card-top .tiny { color: var(--ok); font-weight: 650; }
.topic-card > .tiny { margin: 0; color: var(--ink); font-size: 1.25rem; font-weight: 700; line-height: 1.5; }
.topic-card h3 { color: var(--muted); font-size: .875rem; font-weight: 500; margin: 4px 0 10px; }
.topic-card p { margin: 0; color: var(--text); line-height: 1.8; max-width: var(--measure); }
.topic-card > .lecture-outline-preview {
  grid-area: 2 / 2 / 6;
  margin: 6px 0 0;
  padding: 0;
  list-style: none;
  font-size: .9375rem;
  color: var(--muted);
  line-height: 1.85;
}
.progress-track { height: 4px; margin: 16px 0 0; background: var(--border); }
.progress-fill { background: var(--ok); height: 100%; }
.topic-card-footer { margin-top: 18px; }
@container index (max-width: 620px) {
  .topic-card { grid-template-columns: minmax(0, 1fr) auto; column-gap: 12px; padding-block: 24px; }
  .topic-card > * { grid-column: 1 / -1; }
  .topic-card-top { grid-area: 1 / 2; gap: 4px; justify-self: end; flex-direction: column; align-items: end; align-self: start; }
  .topic-card > .tiny { grid-area: 1 / 1; font-size: 1.125rem; }
  .topic-card > .lecture-outline-preview { grid-area: auto / 1 / auto / -1; display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); column-gap: 12px; margin-top: 10px; font-size: .875rem; }
}

/* 章节目录占一整行。标题与正文齐头，正文限行长，表格与算例按需展开。 */
.workspace-header {
  container: workspace / inline-size;
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 18px 16px;
  margin-bottom: 32px;
}
.workspace-header > div, .workspace-main, .lesson-body { min-width: 0; }
.workspace-header .h1 { position: relative; }
.workspace-actions { display: contents; }
.workspace-actions > .btn { grid-area: 1 / 2; align-self: start; }
.step-dots, .tabs {
  display: flex;
  align-items: stretch;
  gap: clamp(18px, 3cqi, 40px);
  border-bottom: 1px solid var(--border);
}
.step-dots { min-width: 0; grid-area: 2 / 1 / auto / -1; }
.step-dot, .tab {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 48px;
  gap: 8px;
  min-width: 0;
  padding: 8px 4px;
  border: 0;
  border-block: 2px solid transparent;
  background: transparent;
  color: var(--muted);
  font-size: 1rem;
  font-weight: 500;
  line-height: 1.5;
}
.num { flex: none; font-size: .9375rem; font-weight: 500; }
.step-dot.active, .tab.active { color: var(--primary); border-bottom-color: currentColor; font-weight: 700; }
.step-dot.active .num { font-weight: inherit; }
@container workspace (max-width: 548px) {
  .step-dots { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 4px; }
  .step-dot { padding-inline: 2px; gap: 5px; font-size: .875rem; }
}
@container workspace (max-width: 410px) {
  .step-dots { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .step-dot { min-height: 44px; gap: 8px; }
}
@container workspace (max-width: 548px) {
  .step-dots:has(> :last-child:nth-child(3)) { grid-template-columns: repeat(3, minmax(0, 1fr)); }
}
.lesson-body:not(:has(.case-lab)) { width: min(var(--measure), 100%); }
.lesson-card { padding-right: max(0px, 136px - var(--gutter)); }
.lesson-body h2, .teach-h3, .lesson-ppt-copy b { font-weight: 700; }
.lesson-body h2 { margin-bottom: 16px; }
.intro-plain { color: var(--text); line-height: 1.8; font-size: 1.0625rem; margin: 12px 0; max-inline-size: 42em; }
.outline-fold { border-block: 1px solid var(--border); padding-block: 6px; margin-block: 24px 32px; color: var(--text); line-height: 1.8; }
.outline-fold summary { min-height: var(--hit); line-height: var(--hit); font-weight: 650; color: var(--primary); }
.outline-fold :is(ol, ul) { margin: 8px 0 16px; padding-left: 1.5em; }
.outline-fold li { margin: 4px 0; }
.outline-block { margin-block: 12px; }
.symbol-row { display: flex; gap: 24px; flex-wrap: wrap; }
.symbol-chip { font-size: .9375rem; color: var(--text); }
.formula { max-width: 100%; overflow-x: auto; padding: 12px 16px; background: var(--bg); color: var(--ink); margin-bottom: 10px; white-space: pre; line-height: 1.75; }
.formula small { display: block; font-size: .875rem; color: var(--muted); margin-bottom: 4px; }
.teach-h3 { margin: 24px 0 8px; font-size: 1.125rem; }
.topic-notes-mini { margin-top: 16px; }
.lesson-ppt-entry { display: flex; flex-wrap: wrap; gap: 12px; align-items: center; justify-content: space-between; padding-top: 20px; border-top: 1px solid var(--border); margin-top: 32px; }
.lesson-ppt-copy { display: grid; gap: 4px; }
.coach-bar { padding-top: 20px; margin-top: 24px; border-top: 1px solid var(--border); }
.coach-actions, .quiz-actions, .note-actions { display: flex; gap: 8px; flex-wrap: wrap; }

/* 做题与课中追问 */
.quiz { min-width: 0; }
.quiz-head { display: flex; align-items: flex-start; gap: 16px; margin-bottom: 16px; }
.quiz-head h3, .quiz-done h3 { min-width: 0; font-size: 1.125rem; line-height: 1.75; margin: 0; }
.quiz-head h3 { flex: 1; }
.quiz-head-actions { display: flex; flex-wrap: wrap; gap: 8px; flex: none; justify-content: flex-end; }
.quiz-fav-btn, .quiz-wrong-btn { flex: none; }
.quiz-fav-btn::before { content: "☆"; margin-right: 6px; font-size: 1.125rem; }
.quiz-fav-btn.active { border-color: var(--warn); background: var(--warn-bg); color: var(--warn); }
.quiz-fav-btn.active::before { content: "★"; }
.quiz-wrong-btn.active { border-color: var(--primary); background: var(--primary-soft); color: var(--primary); }
.option {
  display: grid;
  align-items: start;
  grid-template-columns: auto auto minmax(0, 1fr) auto;
  gap: 10px;
  margin-block: 8px;
  min-height: 48px;
  border: 1px solid var(--control-line);
  border-radius: var(--radius);
  padding: 12px 16px;
  line-height: 1.65;
  color: var(--text);
  cursor: pointer;
}
.option input { margin: 4px 0 0; width: 18px; height: 18px; }
.option.selected { border-color: var(--primary); color: var(--primary-down); background: var(--primary-soft); }
.option.correct, .feedback.good { color: var(--ok); background: var(--ok-bg); border-color: var(--ok); }
.option.incorrect, .feedback.bad { color: var(--bad); background: var(--bad-bg); border-color: var(--bad); }
.option.correct::after { content: "✓"; font-weight: 700; }
.option.incorrect::after { content: "✕"; font-weight: 700; }
.option:has(input:disabled) { cursor: default; }
.quiz-after-options { display: flex; flex-direction: column; gap: 12px; margin-top: 16px; }
.feedback, .quiz-hint { margin: 0; padding: 12px 16px; line-height: 1.75; border-radius: var(--radius); }
.quiz-hint { color: var(--warn); background: var(--warn-bg); }
.ask-only, .mobile-ask-dialog:not([open]) { display: none; }
.ask-log { max-height: min(50dvh, 460px); overflow-y: auto; margin-block: 16px; }
.message { display: flex; gap: 14px; align-items: baseline; padding: 16px 0; }
.message + .message { border-top: 1px solid var(--border); }
.message.mine { flex-direction: row-reverse; background: var(--bg); padding-inline: 12px; }
.msg-icon { flex: none; color: var(--muted); font-weight: 650; }
.message > div:last-child { min-width: 0; overflow-wrap: anywhere; }
.msg-content { font-size: 1rem; color: var(--text); line-height: 1.8; }
.mine .msg-content { font-weight: 650; }
.msg-meta, .msg-sources { font-size: .8125rem; line-height: 1.5; color: var(--muted); margin-top: 4px; }
.mine .msg-meta { text-align: right; }
.composer-box { padding: 10px; border-radius: var(--radius); border: 1px solid var(--control-line); background: var(--surface); }
.composer-footer { margin-top: 4px; }

/* 图形保留可视宽度，学习数据作为同一纸面的边注。 */
.content:has(> .review-grid) { container: review / inline-size; }
.review-grid { display: grid; grid-template-columns: minmax(0, 1fr) 226px; align-items: start; gap: 32px; margin-top: 24px; }
.review-main { container: notebook / inline-size; }
.review-detail { overflow-wrap: anywhere; border-left: 1px solid var(--border); padding-left: 24px; }
.review-detail h3 { font-size: 1.125rem; margin-bottom: 10px; }
.review-detail .compact { margin: 0; padding-block: 10px; color: var(--text); font-size: .9375rem; }
.review-detail .compact + .compact { border-top: 1px solid var(--border); }
.tabs { margin-bottom: 20px; gap: clamp(8px, 3cqi, 28px); }
.tab { font-size: .9375rem; overflow-wrap: anywhere; word-break: keep-all; }
.wrong-item, .note-item { padding-block: 16px; overflow-wrap: anywhere; }
.wrong-item + .wrong-item, .note-item + .note-item { border-top: 1px solid var(--border); }
.wrong-item h4 { font-size: 1.0625rem; line-height: 1.6; margin: 8px 0; }
.wrong-item p, .note-remark { margin: 4px 0; line-height: 1.75; color: var(--text); }
.wrong-item p:nth-of-type(1) { color: var(--bad); }
.wrong-item p:nth-of-type(2) { color: var(--ok); }
.note-actions { margin-top: 16px; }
.note-actions .btn:last-child { margin-left: auto; border-color: var(--control-line); color: var(--bad); }
.note-head { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; }
.note-swatch { display: block; width: 14px; height: 14px; border: 1px solid var(--muted); border-radius: 2px; }
.note-swatch.amber { background: #f6d56a; }
.note-swatch.mint { background: #7ddec0; }
.note-swatch.rose { background: #f3a6b5; }
.note-swatch.sky { background: #8ec5f5; }
.note-item blockquote { margin: 12px 0; padding: 12px; background: var(--bg); line-height: 1.75; }
@container review (max-width: 919px) {
  .review-grid { grid-template-columns: minmax(0, 1fr); }
  .review-detail { border-left: 0; border-top: 1px solid var(--border); padding: 20px 0 0; }
}
@container notebook (max-width: 575px) {
  .tabs { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 4px; }
  .tab { font-size: .875rem; }
}
@media (hover: hover) and (pointer: fine) {
  .sidebar button:hover { color: var(--primary-down); background: var(--nav-active); }
  :is(.btn, .chip, .step-dot, .tab, .home-ask-attach-btn):enabled:hover { color: var(--primary-hover); border-color: var(--primary); background: var(--primary-soft); }
  :is(.btn-primary, .home-ask-send):enabled:hover { color: #fff; background: var(--primary-hover); }
  .option:has(input:enabled):hover { border-color: var(--primary); }
  .note-actions .btn:last-child:hover, .home-ask-attach-clear:hover { background: var(--bad-bg); color: var(--bad); border-color: var(--bad); }
}
:is(.btn-primary, .home-ask-send):enabled:active { background: var(--primary-down); }

/* 与 narrow / mobileUI 的判断保持一致。只在小窗口切换导航和问答栏。 */
@media (max-width: 720px), (orientation: landscape) and (max-height: 500px) and (max-width: 1000px) and (pointer: coarse) {
  .shell { --gutter: clamp(14px, 4.1vw, 16px); --inset: 16px; --nav: calc(62px + env(safe-area-inset-bottom)); flex-direction: column; }
  .mobile-only, .btn.mobile-only { display: flex; }
  .desktop-only { display: none !important; }
  .m-app-header { height: 56px; align-items: center; justify-content: space-between; gap: 8px; padding: 6px var(--gutter); position: sticky; top: 0; z-index: 20; background: var(--surface); border-bottom: 1px solid var(--border); }
  .m-brand, .mobile-header-actions { display: flex; align-items: center; gap: 8px; }
  .m-brand, .m-brand-text { min-width: 0; }
  .m-brand-text strong { font-size: 1rem; }
  .m-brand-text small { display: block; font-size: .75rem; color: var(--muted); white-space: nowrap; text-overflow: ellipsis; overflow: hidden; }
  .m-user-chip { width: 44px; height: 44px; padding: 0; }
  .mobile-spirit-toggle { min-width: 48px; min-height: 44px; padding: 4px 10px; font-size: .875rem; color: var(--primary); }
  .mobile-header-actions, .mobile-spirit-toggle { flex: none; }
  .m-status-bar { background: var(--surface); padding: 6px var(--gutter) 0; font-size: .8125rem; line-height: 1.4; color: var(--muted); }
  .m-status-bar span { white-space: nowrap; text-overflow: ellipsis; overflow: hidden; }
  .m-bottom-nav {
    position: fixed;
    inset: auto 0 0;
    height: var(--nav);
    padding: 5px 8px calc(5px + env(safe-area-inset-bottom));
    z-index: 30;
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 4px;
    border-top: 1px solid var(--border);
    background: var(--surface);
  }
  .m-bottom-item { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 2px; font-size: .8125rem; font-weight: 500; background: transparent; border: 0; border-radius: 0; color: var(--muted); }
  .m-bottom-item.active { color: var(--primary); background: var(--nav-active); font-weight: 700; }
  .m-bottom-item:focus-visible { outline-offset: -3px; }
  .content, .content:has(> .workspace-main, > .review-grid) { padding-block: 12px calc(var(--nav) + 24px); }
  .h2, .lesson-body h2, .home-ask h2 { font-size: 1.1875rem; }
  .hero-buttons { grid-template-columns: repeat(2, minmax(0, 1fr)); justify-content: stretch; gap: 14px 10px; margin-top: 10px; }
  .hero-buttons .btn { padding-inline: 4px; font-size: .9375rem; }
  .home-ask-box { padding-inline: 12px; border-radius: 18px; }
  .catalog-topics-head { margin: 24px 0 14px; }
  .search { width: 100%; }
  .workspace-header { grid-template-columns: minmax(0, 1fr); gap: 12px; margin-bottom: 24px; }
  .mobile-back { justify-self: start; padding-inline: 0 12px; color: var(--primary); background: transparent; border-color: transparent; }
  .step-dots { grid-area: auto / 1; }
  .intro-plain { font-size: 1rem; }
  .lesson-card { padding-right: 0; }
  .formula { padding-inline: 12px; }
  .outline-fold { margin-block: 20px 24px; }
  .quiz-head { gap: 8px; }
  .quiz-head h3 { font-size: 1.0625rem; }
  .quiz-fav-btn, .quiz-wrong-btn { padding-inline: 8px; }
  .quiz-head-actions { justify-content: flex-start; }
  .option { gap: 8px; padding: 10px; }
  .quiz-actions { order: -1; display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .quiz-actions .btn { padding-inline: 4px; font-size: .875rem; }
  .quiz-actions .btn-primary { grid-row: 1; grid-column: 1; }
  .mobile-ask-dialog { width: min(100% - 20px, 520px); max-width: none; max-height: calc(var(--mobile-visible-height, 100dvh) - 20px); margin: auto; padding: 12px; border: 1px solid var(--border); border-radius: var(--radius); color: var(--ink); background: var(--surface); overflow: auto; }
  .mobile-ask-dialog::backdrop { background: #22282080; }
  .mobile-ask-header { display: flex; align-items: start; justify-content: space-between; gap: 8px; margin-bottom: 12px; }
  .mobile-ask-header h2 { margin: 0; font-size: 1.125rem; }
  .mobile-ask-header p { margin: 4px 0; font-size: .8125rem; color: var(--muted); }
  .mobile-ask-header .btn { flex: none; }
  .mobile-ask-dialog .ask-log { max-height: min(32dvh, 240px); }
  .composer-footer .btn { min-width: 64px; }
  .mobile-qa { height: var(--mobile-visible-height, 100dvh); min-height: 0; }
  .mobile-qa .m-app-header, .mobile-qa .m-status-bar { flex: none; }
  .mobile-qa .main { min-height: 0; display: flex; flex-direction: column; }
  .mobile-qa .content.qa-mode { width: 100%; flex: 1; min-height: 0; padding: 8px var(--gutter) calc(var(--nav) + 8px); }
  /* 触碰附件/历史时输入框会先 blur，等一次点按结束才恢复栏位，防止目标滑出指下。 */
  .mobile-qa .m-status-bar { height: 24px; }
  .mobile-qa :is(.m-bottom-nav, .m-app-header, .m-status-bar, .content.qa-mode) {
    transition-property: height, padding, border-width, visibility;
    transition-duration: 0s;
    transition-delay: .16s;
  }
  .mobile-qa:has(.composer textarea:focus) :is(.m-bottom-nav, .m-app-header, .m-status-bar) {
    height: 0;
    visibility: hidden;
    border-width: 0;
    padding-block: 0;
    transition-delay: 0s;
  }
  .mobile-qa:has(.composer textarea:focus) .content.qa-mode { padding-bottom: 4px; transition-delay: 0s; }
}
/* 极窄屏用紧凑间距，让 Tab 到达输入区时文字不被底栏压住。 */
@container page (max-width: 320px) {
  .hero-eyebrow { margin-bottom: 4px; }
  .hero-buttons { margin-top: 6px; row-gap: 10px; }
  .home-ask-greet { margin-bottom: 8px; }
  .home-ask-box textarea { min-height: 48px; }
}
@media (max-width: 720px) and (max-height: 500px), (orientation: landscape) and (max-height: 500px) and (max-width: 1000px) and (pointer: coarse) {
  .m-app-header { height: 48px; padding-block: 2px; }
  .hero-art { margin-top: 0; }
  .mobile-qa .m-status-bar { height: 18px; }
  .m-status-bar { padding-top: 0; }
  .mobile-qa .content.qa-mode { padding-block: 4px calc(var(--nav) + 4px); }
  .m-bottom-nav { padding-block: 3px calc(3px + env(safe-area-inset-bottom)); }
}

/* 只扩展四个登录后的工作台，门户、讲解和课件保留原行宽。 */
@media (min-width: 1441px) and (pointer: fine) {
  .wide-workspace {
    --workspace-paper: max(var(--paper), calc(1120px + (100vw - 1440px) * 1.35));
  }
  .wide-workspace > .content, .wide-workspace > .topbar > .breadcrumb {
    width: min(var(--workspace-paper), 100% - 2 * var(--gutter));
  }
  .wide-workspace > .content:has(> .catalog-head) { container: catalog / inline-size; }

  @container page (min-width: 1200px) {
    .home-ask { width: 100%; }
  }
  @media (min-height: 800px) {
    @container page (min-width: 1360px) {
      .home-screen { grid-template-columns: minmax(0, 53fr) minmax(0, 47fr); column-gap: 32px; }
      .hero-copy { max-inline-size: 44ic; }
      .hero-buttons { row-gap: 14px; }
      .hero-buttons .btn { min-block-size: 56px; font-size: 1.125rem; }
      .hero-buttons > .btn { min-inline-size: 198px; }
      .hero-continue .btn { min-inline-size: 192px; }
      .home-ask-box textarea {
        min-height: max(3lh + 8px, 52px + 3.6 * var(--home-rise) + clamp(0px, (100dvh - 900px) * .4, 2lh));
      }
    }
  }

  @container catalog (min-width: 1360px) {
    .catalog-topics-head { margin-block: 24px 12px; }
    .catalog-topics-head .search { width: clamp(288px, 18cqi, 340px); }
    .topic-card {
      grid-template-columns: minmax(0, 48fr) minmax(0, 32fr) minmax(0, 20fr);
      grid-template-rows: repeat(3, max-content) auto;
      column-gap: clamp(20px, 1.6cqi, 32px);
      padding-block: 20px;
    }
    .topic-card > .tiny { grid-area: 1 / 1; }
    .topic-card h3 { grid-area: 2 / 1; margin: 2px 0 6px; }
    .topic-card p { grid-area: 3 / 1; max-inline-size: 42ic; }
    .topic-card > .progress-track { grid-area: 4 / 1; max-inline-size: 42ic; margin-top: 10px; }
    .topic-card > .lecture-outline-preview {
      grid-area: 1 / 2 / -1;
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      align-content: start;
      gap: 2px 16px;
      margin: 0;
      padding-top: 3px;
    }
    .topic-card-top { grid-area: 1 / 3; justify-content: flex-end; align-self: start; }
    .topic-card-footer { grid-area: 2 / 3 / 5; justify-content: flex-end; align-self: start; margin-top: 6px; }
  }

  @container review (min-width: 1360px) {
    .review-grid { grid-template-columns: minmax(0, 1fr) clamp(280px, 17.5cqi, 328px); gap: clamp(24px, 1.6cqi, 32px); margin-top: 20px; }
    .review-main .tabs { margin-bottom: 16px; }
    .review-detail .compact { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 48%); gap: 12px; }
    .review-detail .compact > :last-child { text-align: end; font-weight: 650; }
    .review-main :is(.wrong-item, .note-item) :is(p, blockquote) { max-inline-size: 44ic; }
  }
}
@media (min-width: 1664px) and (pointer: fine) {
  .wide-workspace > .content:has(> .review-grid) { padding-bottom: 64px; }
}
</style>
