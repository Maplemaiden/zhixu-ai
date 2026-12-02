/**
 * 导出学习台 A 范围固定口播句（与 App.vue sectionSpeech / 案例现场对齐的静态稿）。
 * 用法：cd frontend && node ../scripts/dump_desk_speak_lines.mjs > ../backend/data/tts_pregen_desk_a_lines.json
 */
import { chapters } from "../frontend/src/data/catalog.js";
import { casesFor } from "../frontend/src/data/cases.js";

function push(out, set, text, tag) {
  const t = String(text || "").trim();
  if (!t || set.has(t)) return;
  set.add(t);
  out.push({ text: t, tag });
}

function walkCaseSpeak(c, out, set, tagBase) {
  if (!c) return;
  push(out, set, c.title, `${tagBase}:title`);
  push(out, set, c.intro, `${tagBase}:intro`);
  const play = c.play || {};
  if (Array.isArray(play.speak)) {
    play.speak.forEach((s, i) => push(out, set, s, `${tagBase}:play.speak.${i}`));
  }
  if (play.scene?.setting) push(out, set, play.scene.setting, `${tagBase}:setting`);
  if (play.scene?.lead) push(out, set, play.scene.lead, `${tagBase}:lead`);
  if (Array.isArray(c.speak)) {
    c.speak.forEach((s, i) => push(out, set, s, `${tagBase}:speak.${i}`));
  }
  // 拍板句（固定模板，不含方案名变量的）
  const choices = play.scene?.choices || play.choices || [];
  for (const ch of choices) {
    if (ch?.speak) push(out, set, ch.speak, `${tagBase}:choice.speak`);
  }
}

const out = [];
const set = new Set();

// sectionSpeech 共用壳
const SHELL = [
  "下面按课程讲义讲解。",
  "本讲提纲如下。",
  "讲解结束后，可以先看案例说明，再进决策现场自己选一次，然后去做小测答疑。",
  "讲解结束后，可以进入案例对照教材规则，再去做小测答疑。",
  "本段只做案例说明，不改参数。",
  "看完说明后，可以去决策现场自己做一次决策。",
  "本讲暂无案例，可以回到讲解或去做小测。",
  "先看清眼前的情景，再选一个方案。",
  "先凭直觉选一个；下一屏的数字以计算结果为准。",
  "这里分两屏：先看清情景和数字再选，再看怎么算。",
  "先选一个方案，再看计算结果。有的现场还可以拖概率，看最优会不会变。",
  "你可以改属性权重，或在加权和、加权积、TOPSIS 之间切换，看排序会不会变。数字以计算结果为准。",
  "你可以改概率或收益，点计算看最优方案会不会变。数字以计算结果为准。",
  "本讲暂无决策现场，可以回到案例或去做小测。",
  "不会的题目可以直接追问；答错会进入错题记录。",
  "对照教材规则巩固。",
];
SHELL.forEach((s) => push(out, set, s, "shell"));

for (const ch of chapters) {
  for (const t of ch.topics || []) {
    push(out, set, t.desc, `topic:${t.id}:desc`);
    push(out, set, `欢迎学习${t.title}。`, `topic:${t.id}:welcome`);
    push(out, set, `现在进入案例，对照教材规则巩固「${t.title}」。`, `topic:${t.id}:case_open`);
    push(out, set, `对照教材规则，巩固「${t.title}」。`, `topic:${t.id}:case_open2`);
    push(
      out,
      set,
      `现在进入决策现场。先看清眼前的情景，再选一个方案。正在学「${t.title}」。`,
      `topic:${t.id}:lab_open`
    );
    push(
      out,
      set,
      `现在进入做题答疑：做一道练习，检验你是否掌握${t.title}。`,
      `topic:${t.id}:quiz_open`
    );
    push(out, set, `做一道练习，检验你是否掌握${t.title}。`, `topic:${t.id}:quiz_open2`);

    const casesId = t.casesId || t.methodId;
    const list = casesFor(casesId) || [];
    list.forEach((c, i) => walkCaseSpeak(c, out, set, `case:${casesId}:${c.id || i}`));
  }
}

process.stdout.write(JSON.stringify({ ok: true, count: out.length, lines: out }, null, 2));
process.stdout.write("\n");
