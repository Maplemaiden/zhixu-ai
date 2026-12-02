/**
 * 数字人短片口播（v4）· Q 版成片
 * 成片：frontend/public/avatar/{id}.webm
 * 清单：docs/数字人短视频-v4-Q版成片清单.md
 */

/** @typedef {{ id: string, scene: string, text: string, video: string }} AvatarClip */

export function clipVideoUrl(id) {
  return `/avatar/${encodeURIComponent(id)}.webm`;
}

function clip(id, scene, text) {
  return { id, scene, text, video: clipVideoUrl(id) };
}

/** @type {Record<string, AvatarClip>} */
export const AVATAR_CLIPS = {
  G01a: clip("G01a", "首页问候·早", "早上好，我是知知。让我们一起学习决策理论这门课程吧。"),
  G01b: clip("G01b", "首页问候·晚", "晚上好，我是知知。让我们一起学习决策理论这门课程吧。"),
  G03: clip("G03", "答疑空间开场", "这里是答疑空间。可以解答你对于这门课的所有问题；左边能翻到以前的对话。"),
  G04: clip("G04", "进入做题答疑", "来做一道小测吧。卡住了可以直接问我"),
  G05: clip("G05", "选完方案·确认", "好，就选这个。"),
  G06: clip("G06", "选对·与计算一致", "按计算结果，也是这个方案。下面把过程拆开看。"),
  G07: clip("G07", "选错·与计算不一致", "按计算结果，最优是另一个。"),
  G09: clip("G09", "打平·无唯一最优", "这一次差不多打平，没有唯一最优。"),
  G10: clip("G10", "小测答对", "答对啦，我们继续吧。"),
  G11: clip("G11", "小测答错", "答错了，再接再厉。"),
  G12: clip("G12", "加载/稍等", "稍等片刻，马上就好。"),
  G13: clip("G13", "进入案例·统一", "一起来看看教材里面是怎么说的。"),
  L1A: clip("L1A", "进讲解·第1讲", "我们来学习第一讲：决策理论与方法概述。"),
  L1C1: clip("L1C1", "决策现场·带伞", "你是一个即将出门的南方人。不确定下雨的情况下，要不要带伞呢？"),
  L2A: clip("L2A", "进讲解·第2讲", "我们来学习第二讲：风险型决策。"),
  L2C1: clip("L2C1", "决策现场·化工厂扩建", "你是化工厂的厂长，要定扩建规模。选大型、中型，还是小型？"),
  L2C2: clip("L2C2", "决策现场·生产线改造", "你要改造一条生产线。全部改造，还是部分改造？"),
  L3A: clip("L3A", "进讲解·第3讲", "我们来学习第三讲：不确定型决策分析。"),
  L3C1: clip("L3C1", "决策现场·乐观准则", "你是厂长，要定生产线怎么建。只盯最好结果，选哪个规模？"),
  L3C2: clip("L3C2", "决策现场·悲观准则", "还是这条生产线。只盯最坏结果，你选新建两条、新建一条，还是扩建？"),
  L3C3: clip("L3C3", "决策现场·折中准则", "还是这条生产线。按折中看法，好坏都看一点，你选哪个规模？"),
  L3C4: clip("L3C4", "决策现场·后悔值准则", "还是这条生产线。想少留后悔，你选新建两条、新建一条，还是扩建？"),
  L3C5: clip("L3C5", "决策现场·等概率准则", "还是这条生产线。三种需求都当一样可能，你选哪个规模？"),
  L4A: clip("L4A", "进讲解·第4讲", "我们来学习第四讲：多维效用并合模型。"),
  L4C1: clip("L4C1", "决策现场·效用并合", "你要把两个目标合成一个满意度。一个零点八、一个零点五，谁更像短板？"),
  L5A: clip("L5A", "进讲解·第5讲", "我们来学习第五讲：数据包络分析。"),
  L5C1: clip("L5C1", "决策现场·三工厂效率", "你在评三个工厂谁更有效。单位投入产出摆在这，你觉得谁最高？"),
  L6A: clip("L6A", "进讲解·第6讲", "我们来学习第六讲：多目标线性规划。"),
  L6C1: clip("L6C1", "决策现场·目标偏差", "你盯着利润和员工两个目标。利润刚好、员工过头，谁在拖后腿？"),
  L7A: clip("L7A", "进讲解·第7讲", "我们来学习第七讲：层次分析法。"),
  L7C1: clip("L7C1", "决策现场·因素权重", "三个因素已经两两比过了。你觉得权重会排第一的是哪一个？"),
  L8A: clip("L8A", "进讲解·第8讲", "我们来学习第八讲：马尔可夫决策。"),
  L8C1: clip("L8C1", "决策现场·销路两步", "本月还是畅销。走两步之后，你猜更可能畅销，还是滞销？"),
  L9A: clip("L9A", "进讲解·第9讲", "我们来学习第九讲：多属性决策。"),
  L9C1: clip("L9C1", "决策现场·研究生院", "你要评五所研究生院。四项属性摆在这，你现在会选哪一所？"),
  L9C2: clip("L9C2", "决策现场·选笔记本", "你要买一台笔记本。性能、续航、价格摆在这，你选哪一台？"),
  L10A: clip("L10A", "进讲解·第10讲", "我们来学习第十讲：离散事件系统与仿真。"),
  L10C1: clip("L10C1", "决策现场·报童订货", "你是报童，开卖前就得定订货量。订五件、六件，还是七件？"),
};

/** 决策现场 case.id → 短片编号（与 lab 顺序对齐） */
export const LAB_CLIP_BY_CASE_ID = {
  umbrella_ev: "L1C1",
  ex31: "L2C1",
  ex36: "L2C2",
  line_opt: "L3C1",
  line_pess: "L3C2",
  line_hurwicz: "L3C3",
  line_regret: "L3C4",
  line_laplace: "L3C5",
  uc_lab: "L4C1",
  dea_lab: "L5C1",
  gp_lab: "L6C1",
  ahp_lab: "L7C1",
  markov_lab: "L8C1",
  grad_school: "L9C1",
  notebooks: "L9C2",
  newsboy_lab: "L10C1",
};

export function getClip(id) {
  return AVATAR_CLIPS[id] || null;
}

export function lectureNoFromTopicId(topicId) {
  const m = String(topicId || "").match(/lecture_ch(\d+)/i);
  return m ? Number(m[1]) : null;
}

export function clipForLectureEnter(topicId) {
  const n = lectureNoFromTopicId(topicId);
  return n ? getClip(`L${n}A`) : null;
}

export function clipForLabCase(caseId) {
  const id = LAB_CLIP_BY_CASE_ID[caseId];
  return id ? getClip(id) : null;
}

/**
 * 学习台当前段对应的开场短片（无则 null）
 * section: 0 讲解 / 1 案例 / 2 决策现场 / 3 做题
 */
export function clipForLessonSection({
  section,
  topicId,
  caseId = "",
  caseSection = 1,
  labSection = 2,
  quizSection = 3,
}) {
  if (section === 0) return clipForLectureEnter(topicId);
  if (section === caseSection) return getClip("G13");
  if (labSection >= 0 && section === labSection) return clipForLabCase(caseId);
  if (section === quizSection) return getClip("G04");
  return null;
}

/** 成片未到时的占位时长：按字数估，约 3～8 秒 */
export function estimateClipMs(text) {
  const n = Array.from(String(text || "")).length;
  return Math.min(8000, Math.max(2800, Math.round(n * 210)));
}

/** 早/晚问候 */
export function greetingClipId(date = new Date()) {
  const h = date.getHours();
  return h >= 18 || h < 5 ? "G01b" : "G01a";
}
