/**
 * 口播纯文本清洗（须与 backend/app/services/tts.py 的 _plain_text /
 * reading_*_for_speak 保持一致，否则 desk_map / 内容哈希对不上）。
 */

// 注意：不要写 /\bP.?\d+/i —— 会误删口播里的 p10、p20 等概率符号，导致缓存 miss 并突然换音色
const PAGE_REF_RE =
  /[（(]\s*PPT\b[^）)]*[）)]|PPT\s*第\s*[\d\-–—~\s到至、,，]+页|教材(?:实例)?见第\s*\d+\s*页|见\s*PPT\s*第\s*[\d\-–—~\s到至、,，]+页|教材第\s*\d+\s*页|见第\s*\d+\s*页|对应教材页码[：:]\s*[PＰ\d、,，\s]+|页码\s*[·•]?\s*\d+[·•]?(?:\s*[–\-—至到]\s*[·•]?\s*\d+[·•]?)?|(?<![A-Za-z0-9])P\.?\d{3,4}(?!\d)/g;

const OUTLINE_NUM_RE = /^\s*\d+(?:\.\d+)+\s+/;
const HR_RE = /^\s*-{3,}\s*$/;
const TABLE_SEP_RE = /^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$/;

function looksLikeTableRow(line) {
  const s = String(line || "");
  if (!s.includes("|")) return false;
  if (TABLE_SEP_RE.test(s)) return true;
  const cells = s.split("|").filter((c) => c.trim().length);
  return cells.length >= 2;
}

function replaceMarkdownTables(text) {
  const lines = String(text || "").split(/\r?\n/);
  const out = [];
  let i = 0;
  let tableCount = 0;
  while (i < lines.length) {
    if (looksLikeTableRow(lines[i])) {
      while (
        i < lines.length &&
        (looksLikeTableRow(lines[i]) || TABLE_SEP_RE.test(lines[i]) || !String(lines[i]).trim())
      ) {
        if (!String(lines[i]).trim() && i + 1 < lines.length && !looksLikeTableRow(lines[i + 1])) break;
        i += 1;
      }
      tableCount += 1;
      out.push(tableCount === 1 ? "表格内容见屏幕，这里不逐格朗读。" : "下一张表同样请看屏幕。");
      continue;
    }
    out.push(lines[i]);
    i += 1;
  }
  return out.join("\n");
}

function stripPageRefs(text) {
  return String(text || "").replace(PAGE_REF_RE, " ");
}

function stripInlineMath(expr) {
  return String(expr || "")
    .replace(/\\[a-zA-Z]+/g, " ")
    .replace(/[{}^_\\$]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

/** 通用口播纯文本：去页码备注、表格、块公式、Markdown 噪音 */
export function plainForTts(text) {
  let s = String(text || "");
  if (!s.trim()) return "";

  s = replaceMarkdownTables(s);
  s = s.replace(/\$\$[\s\S]+?\$\$/g, "，公式见屏幕，");
  s = s.replace(/\$([^$\n]+?)\$/g, (_, inner) => {
    const t = stripInlineMath(inner);
    return t ? ` ${t} ` : " ";
  });
  s = stripPageRefs(s);
  s = s
    .split(/\r?\n/)
    .filter((line) => !HR_RE.test(line))
    .map((line) => line.replace(/^\s{0,3}>\s?/, "").replace(/^\s*[-*•]\s+/, ""))
    .join("\n");
  s = s.replace(/!\[[^\]]*\]\([^)]*\)/g, " ");
  s = s.replace(/\[([^\]]+)\]\([^)]*\)/g, "$1");
  s = s.replace(/[*_~`#|>]/g, " ");
  s = s.replace(/[（(]\s*[）)]/g, " ");
  s = s.replace(/(?:，?\s*公式见屏幕\s*，?\s*)+/g, "，公式见屏幕，");
  s = s.replace(
    /(?:表格内容见屏幕，这里不逐格朗读。\s*|下一张表同样请看屏幕。\s*){2,}/g,
    "表格内容见屏幕，这里不逐格朗读。"
  );
  s = s.replace(/\s+/g, " ").trim();
  s = s.replace(/\s+([。；;，,、])/g, "$1");
  s = s.replace(/([。；;])(?:\s*\1)+/g, "$1");
  // 只清首尾空白；保留句末「，。」以免和预合成 / 课件第 1 页静态 wav 对不上
  s = s.replace(/^[.\s]+/, "").replace(/[.\s]+$/, "");
  return s;
}

/** 讲义小节标题：去掉大纲编号与页码括注 */
export function readingTitleForSpeak(title) {
  let t = String(title || "").replace(/^#+\s*/, "").trim();
  t = stripPageRefs(t);
  t = t.replace(/[（(]\s*[）)]/g, " ");
  t = t.replace(OUTLINE_NUM_RE, "");
  t = t.replace(/^\s*[一二三四五六七八九十]+[、.．]\s*/, "");
  return plainForTts(t);
}

/** 讲义正文口播片段：表格/公式改口播提示，截断到 maxLen */
export function readingBodyForSpeak(text, { maxLen = 220, omitTitle = "" } = {}) {
  let s = String(text || "");
  const lines = s.split(/\r?\n/);
  const omit = String(omitTitle || "").trim();
  if (lines.length) {
    const firstAsTitle = readingTitleForSpeak(lines[0]);
    if (omit && firstAsTitle && (firstAsTitle === omit || omit.includes(firstAsTitle) || firstAsTitle.includes(omit))) {
      s = lines.slice(1).join("\n");
    } else {
      s = s.replace(/^\s*\d+(?:\.\d+)+\s+[^\n]{0,40}\n?/, "");
    }
  }
  if (omit) {
    const re = new RegExp(`^\\s*${omit.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\s*[：:\\-—]?\\s*`);
    s = s.replace(re, "");
  }
  s = plainForTts(s);
  if (omit && s.startsWith(omit)) {
    s = s.slice(omit.length).replace(/^[ ：:。；;，,]+/, "");
  }
  if ((s.match(/公式见屏幕/g) || []).length > 1) {
    let first = true;
    s = s
      .replace(/，?\s*公式见屏幕\s*，?/g, () => {
        if (first) {
          first = false;
          return "，公式见屏幕，";
        }
        return "，";
      })
      .replace(/\s+/g, " ")
      .replace(/^[，、；;\s]+|[，、；;\s]+$/g, "");
  }
  if (!s) return "";
  if (s.length <= maxLen) return s;
  const cut = s.slice(0, maxLen);
  const soft = Math.max(cut.lastIndexOf("。"), cut.lastIndexOf("；"), cut.lastIndexOf("，"), cut.lastIndexOf("、"));
  return (soft >= Math.floor(maxLen * 0.45) ? cut.slice(0, soft + 1) : cut).trim();
}

export function clipForSpeak(text, maxLen = 360) {
  const s = plainForTts(text);
  if (!s) return "";
  return s.length <= maxLen ? s : s.slice(0, maxLen).trim();
}

const SOURCE_LABEL_RE =
  /^\s*(?:[-—*_]{3,}\s*)?(?:\*{0,2})(?:引用的?)?(?:来源(?:文件名?)?|参考来源|资料来源)(?:\*{0,2})\s*[：:]\s*.*$/i;
const SOURCE_PAREN_RE = /[（(]\s*(?:引用)?来源[：:]\s*[^）)]*?\.md[^）)]*[）)]/gi;
const MD_ONLY_LINE_RE = /^\s*(?:[-*•]\s*)?[\w./\\\-（）()《》·、\u4e00-\u9fff]+\.md\s*$/i;
const HR_LINE_RE = /^\s*[-—*_]{3,}\s*$/;

/** 去掉答疑文末「引用来源：xxx.md」；不改 plainForTts，以免打乱 desk_map 哈希。 */
export function stripAskSourceCitations(text) {
  const raw = String(text || "");
  SOURCE_PAREN_RE.lastIndex = 0;
  let s = raw.replace(SOURCE_PAREN_RE, "");
  const lines = s.split(/\r?\n/);
  while (lines.length) {
    const last = lines[lines.length - 1].trim();
    if (!last) {
      lines.pop();
      continue;
    }
    if (SOURCE_LABEL_RE.test(last) || MD_ONLY_LINE_RE.test(last) || HR_LINE_RE.test(last)) {
      lines.pop();
      continue;
    }
    break;
  }
  const cleaned = lines.join("\n").replace(/\s+$/, "");
  return cleaned.trim() ? cleaned : raw.trim();
}

/**
 * 答疑长回答 → 多句口播（走百炼知知音色；单句过长会难合成/易掉到浏览器音）。
 */
export function answerToSpeakLines(text, { maxLines = 5, maxChars = 720 } = {}) {
  const plain = plainForTts(stripAskSourceCitations(text));
  if (!plain) return [];
  const parts = plain.match(/[^。！？!?]+[。！？!?]?/g) || [plain];
  const lines = [];
  let total = 0;
  for (const raw of parts) {
    let s = String(raw || "").trim();
    if (!s) continue;
    if (s.length > 280) s = s.slice(0, 280).trim();
    if (total + s.length > maxChars && lines.length) break;
    lines.push(s);
    total += s.length;
    if (lines.length >= maxLines) break;
  }
  return lines.length ? lines : [clipForSpeak(plain, 280)].filter(Boolean);
}
