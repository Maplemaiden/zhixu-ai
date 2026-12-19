<script setup>
import { computed, nextTick, onDeactivated, onMounted, onUnmounted, ref, toRef, watch } from "vue";
import { api } from "../api";
import { chapters, collectRelatedLectures, readyTopics } from "../data/catalog";
import { useAskSessions } from "../composables/useAskSessions";
import { useSpeech } from "../composables/useSpeech";
import { renderRichText } from "../utils/renderRichText";
import { answerToSpeakLines, stripAskSourceCitations } from "../utils/speakPlain";
import { fileToAskImage, isAskImageFile, sanitizeMessagesForPersist } from "../utils/imageAsk";

const props = defineProps({
  backendOk: { type: Boolean, default: true },
  seedQuestion: { type: String, default: "" },
  seedImage: { type: String, default: "" },
  userId: { type: [String, Number], default: "" },
});

const emit = defineEmits(["back", "open-topic", "seed-consumed", "speech"]);

const { speaking, paused, currentLine, stop, speakLines, pause, resume, unlockMediaPlayback } = useSpeech();

const RELATED_FOLLOWUPS = {
  lecture_ch1: ["六要素怎么对应到一个具体例子？", "广义决策和狭义决策差在哪？"],
  lecture_ch2: ["期望值准则怎么选最优方案？", "决策树剪枝是在做什么？"],
  lecture_ch3: ["五准则分别适合什么决策态度？", "后悔值是怎么从收益表算出来的？"],
  lecture_ch4: ["效用并合在解决什么问题？", "目标准则体系怎么分层？"],
  lecture_ch5: ["DEA 的相对有效性怎么理解？", "什么叫决策单元 DMU？"],
  lecture_ch6: ["偏差变量 d⁺ / d⁻ 分别表示什么？", "加权目标规划和优先目标规划差在哪？"],
  lecture_ch7: ["判断矩阵一致性 CR 怎么用？", "AHP 层次怎么搭？"],
  lecture_ch8: ["无后效性是什么意思？", "怎么用转移矩阵做占有率预测？"],
  lecture_ch9: ["加权和和 TOPSIS 怎么选？", "多属性决策为什么要先预处理？"],
  lecture_ch10: ["离散事件仿真适合什么问题？", "九大部件里仿真时钟干什么？"],
};

function speakAnswer(text) {
  unlockMediaPlayback();
  const lines = answerToSpeakLines(text);
  if (!lines.length) return;
  speakLines(lines, { preferCloud: true });
}
const userIdRef = toRef(props, "userId");
const {
  sessions,
  activeId,
  historyOpen,
  upsertActive,
  startNew,
  openSession,
  removeSession,
} = useAskSessions(userIdRef);

const ASIDE_KEY = "zhixu_ask_aside_collapsed";
const asideCollapsed = ref(
  typeof localStorage !== "undefined" && localStorage.getItem(ASIDE_KEY) === "1"
);

const input = ref("");
const pendingImage = ref("");
const imageError = ref("");
const loading = ref(false);
const error = ref("");
const messages = ref([]);
const logEl = ref(null);
const inputEl = ref(null);
const fileEl = ref(null);
let askAbort = null;
let askReqId = 0;
let persistTimer = 0;
let seedBusy = false;

function schedulePersist() {
  if (persistTimer) clearTimeout(persistTimer);
  persistTimer = setTimeout(() => {
    persistTimer = 0;
    upsertActive(sanitizeMessagesForPersist(messages.value));
  }, 180);
}

const canSend = computed(
  () => props.backendOk && !loading.value && (!!input.value.trim() || !!pendingImage.value)
);

async function onPickImage(e) {
  const file = e?.target?.files?.[0];
  if (e?.target) e.target.value = "";
  if (!file) return;
  imageError.value = "";
  if (!isAskImageFile(file)) {
    imageError.value = "请选择 JPG / PNG / WebP / GIF";
    return;
  }
  try {
    const { dataUrl } = await fileToAskImage(file);
    pendingImage.value = dataUrl;
  } catch (err) {
    imageError.value = err?.message || "图片处理失败";
  }
}

function clearPendingImage() {
  pendingImage.value = "";
  imageError.value = "";
}

function openFilePicker() {
  fileEl.value?.click?.();
}

function formatSessionTime(ts) {
  const n = Number(ts) || 0;
  if (!n) return "";
  const d = new Date(n);
  const now = new Date();
  const pad = (x) => String(x).padStart(2, "0");
  const hm = `${pad(d.getHours())}:${pad(d.getMinutes())}`;
  if (d.toDateString() === now.toDateString()) return hm;
  const yesterday = new Date(now);
  yesterday.setDate(now.getDate() - 1);
  if (d.toDateString() === yesterday.toDateString()) return `昨天 ${hm}`;
  return `${d.getMonth() + 1}/${d.getDate()} ${hm}`;
}

const catalogGroups = computed(() =>
  chapters
    .map((ch) => ({
      id: ch.id,
      title: ch.title,
      topics: (ch.topics || []).filter((t) => t.status === "ready"),
    }))
    .filter((g) => g.topics.length)
);
const readyCount = computed(() => readyTopics().length);
const relatedTopics = computed(() => {
  const msgs = messages.value;
  for (let i = msgs.length - 1; i >= 0; i -= 1) {
    const m = msgs[i];
    if (m.role !== "assistant") continue;
    const q = m.question || (msgs[i - 1]?.role === "user" ? msgs[i - 1].text : "");
    const list = collectRelatedLectures(m.sources, q);
    if (list.length) return list;
  }
  return [];
});
const hasAssistant = computed(() => messages.value.some((m) => m.role === "assistant"));

const suggestionPages = [
  [
    "风险型和不确定型怎么区分？",
    "期望值准则和决策树有什么关系？",
    "AHP 和 TOPSIS 分别适合什么情况？",
    "用一个小例子讲讲后悔值准则",
  ],
  [
    "效用是在衡量什么？",
    "DEA 适合比较什么样的单位？",
    "目标规划里的偏差变量是什么？",
    "马尔可夫链的无后效性怎么理解？",
  ],
  [
    "贝叶斯决策为什么要修正概率？",
    "乐观准则和悲观准则差在哪？",
    "多属性决策的权重从哪来？",
    "离散事件仿真在解决什么问题？",
  ],
];
const pageIndex = ref(0);
const rollPaused = ref(false);
const visibleSuggestions = computed(() => suggestionPages[pageIndex.value]);
/** 有对话后：按右侧相关讲次推定向追问，不再轮播通用问题 */
const followSuggestions = computed(() => {
  const topics = relatedTopics.value || [];
  if (!topics.length) return [];
  const out = [];
  const seen = new Set();
  const push = (q) => {
    const t = String(q || "").trim();
    if (!t || seen.has(t)) return;
    seen.add(t);
    out.push(t);
  };
  for (const topic of topics) {
    for (const sec of topic.sections || []) {
      const name = String(sec || "").replace(/^#+\s*/, "").trim();
      if (name) push(`能再讲讲「${name}」吗？`);
      if (out.length >= 3) return out;
    }
    for (const item of topic.outline || []) {
      push(`「${item}」这一点能展开说说吗？`);
      if (out.length >= 3) return out;
    }
    for (const q of RELATED_FOLLOWUPS[topic.topicId] || []) {
      push(q);
      if (out.length >= 3) return out;
    }
    if (topic.title) push(`${topic.title}里最容易混的点是什么？`);
    if (out.length >= 3) return out;
  }
  return out.slice(0, 3);
});
let rollTimer = null;

function nextSuggestionPage() {
  pageIndex.value = (pageIndex.value + 1) % suggestionPages.length;
}

function isNearBottom() {
  const el = logEl.value;
  return !el || el.scrollHeight - el.scrollTop - el.clientHeight < 72;
}

async function scrollBottom() {
  await nextTick();
  if (logEl.value) logEl.value.scrollTop = logEl.value.scrollHeight;
}

function useSuggestion(q) {
  input.value = q;
  nextTick(() => {
    const el = inputEl.value;
    if (!el) return;
    el.focus();
    const len = el.value.length;
    el.setSelectionRange(len, len);
  });
}

function abortInFlight() {
  askReqId += 1;
  if (askAbort) {
    try {
      askAbort.abort();
    } catch {
      /* ignore */
    }
    askAbort = null;
  }
  loading.value = false;
}

function clearChat() {
  abortInFlight();
  messages.value = [];
  error.value = "";
  stopSpeech();
  startNew();
  schedulePersist();
}

function toggleHistory() {
  historyOpen.value = !historyOpen.value;
}

function toggleAside() {
  asideCollapsed.value = !asideCollapsed.value;
  try {
    localStorage.setItem(ASIDE_KEY, asideCollapsed.value ? "1" : "0");
  } catch {
    /* ignore */
  }
}

function uniqueSections(list) {
  const seen = new Set();
  const out = [];
  for (const s of list || []) {
    const t = String(s || "").replace(/^#+\s*/, "").trim();
    if (!t || seen.has(t)) continue;
    seen.add(t);
    out.push(t);
  }
  return out.slice(0, 3);
}

function newChat() {
  if (loading.value) return;
  abortInFlight();
  if (messages.value.length) upsertActive(messages.value);
  startNew();
  messages.value = [];
  error.value = "";
  stopSpeech();
  historyOpen.value = true;
  nextTick(() => inputEl.value?.focus());
}

function openHistory(id) {
  if (!id || id === activeId.value) {
    historyOpen.value = true;
    return;
  }
  if (loading.value) return;
  abortInFlight();
  if (messages.value.length) upsertActive(messages.value);
  const loaded = openSession(id);
  messages.value = Array.isArray(loaded) ? loaded : [];
  error.value = "";
  stopSpeech();
  historyOpen.value = true;
  nextTick(() => {
    scrollBottom();
    inputEl.value?.focus();
  });
}

function deleteHistory(id, e) {
  e?.stopPropagation?.();
  if (!id) return;
  const wasActive = id === activeId.value;
  const nextMessages = removeSession(id);
  if (wasActive) {
    abortInFlight();
    messages.value = Array.isArray(nextMessages) ? nextMessages : [];
    error.value = "";
    stopSpeech();
  }
}

async function send() {
  const q = input.value.trim();
  const image = pendingImage.value || "";
  if ((!q && !image) || loading.value || !props.backendOk) return;
  unlockMediaPlayback();
  const myId = ++askReqId;
  const ctrl = typeof AbortController !== "undefined" ? new AbortController() : null;
  askAbort = ctrl;
  const history = messages.value
    .filter((m) => (m.role === "user" || m.role === "assistant") && m.topic !== "系统")
    .slice(-6)
    .map((m) => ({ role: m.role, text: m.text }));
  const displayText = q || "请结合本课解读这张图。";
  loading.value = true;
  error.value = "";
  imageError.value = "";
  messages.value.push({
    role: "user",
    text: displayText,
    image: image || "",
    hadImage: !!image,
  });
  input.value = "";
  pendingImage.value = "";
  schedulePersist();
  await scrollBottom();
  let followReply = true;
  try {
    const res = await api.ask(q || displayText, "course", {
      section: null,
      sectionLabel: "全课答疑",
      history,
      imageBase64: image || null,
      imageMime: image ? "image/jpeg" : null,
      signal: ctrl?.signal,
    });
    if (myId !== askReqId) return;
    followReply = isNearBottom();
    const answer = stripAskSourceCitations(res.answer || "暂时没有生成回答，请换个问法再试。");
    messages.value.push({
      role: "assistant",
      text: answer,
      sources: res.sources || [],
      topic: "知知",
      question: displayText,
    });
    schedulePersist();
    speakAnswer(answer);
  } catch (e) {
    if (myId !== askReqId || e?.name === "AbortError") return;
    followReply = isNearBottom();
    error.value = e.message || String(e);
    messages.value.push({
      role: "assistant",
      text: `抱歉，这次没有答上：${error.value}`,
      topic: "系统",
    });
    schedulePersist();
  } finally {
    if (myId === askReqId) {
      loading.value = false;
      askAbort = null;
      if (followReply) await scrollBottom();
    }
  }
}

function retainComposerFocus(e) {
  if (window.matchMedia("(max-width: 720px), (orientation: landscape) and (max-height: 500px) and (max-width: 1000px) and (pointer: coarse)").matches && document.activeElement === inputEl.value) {
    e.preventDefault();
  }
}

function onKeydown(e) {
  if (e.isComposing || e.keyCode === 229) return;
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    send();
  }
}

/** 口播某一条回答（替代原来底部的「口播上一条」） */
function speakOne(m) {
  if (!m || m.role !== "assistant") return;
  speakAnswer(stripAskSourceCitations(m.text));
}

function openRelated(topicId) {
  stopSpeech();
  emit("open-topic", topicId);
}

function emitSpeech() {
  emit("speech", {
    speaking: speaking.value,
    paused: paused.value,
    line: currentLine.value || "",
  });
}

function stopSpeech() {
  stop();
  emitSpeech();
}

watch(
  () => [props.seedQuestion, props.seedImage],
  async ([q, img]) => {
    const text = String(q || "").trim();
    const image = String(img || "").trim();
    if (!text && !image) return;
    if (seedBusy) return;
    seedBusy = true;
    try {
      if (text) input.value = text;
      if (image) pendingImage.value = image;
      emit("seed-consumed");
      await nextTick();
      await send();
    } finally {
      seedBusy = false;
    }
  },
  { immediate: true }
);

watch([speaking, paused, currentLine], () => {
  emitSpeech();
});

watch(
  () => props.userId,
  (uid, prev) => {
    if (prev === undefined) return; // 首次由 onMounted 恢复，避免清空
    abortInFlight();
    const loaded = activeId.value ? openSession(activeId.value) : null;
    messages.value = Array.isArray(loaded) ? loaded : [];
    error.value = "";
    stopSpeech();
  }
);

onMounted(() => {
  if (!messages.value.length && activeId.value) {
    const loaded = openSession(activeId.value);
    if (Array.isArray(loaded) && loaded.length) messages.value = loaded;
  }
  rollTimer = setInterval(() => {
    if (!rollPaused.value && !messages.value.length) nextSuggestionPage();
  }, 10000);
});
onDeactivated(() => {
  stopSpeech();
  if (messages.value.length) upsertActive(messages.value);
});
onUnmounted(() => {
  if (rollTimer) clearInterval(rollTimer);
  if (persistTimer) clearTimeout(persistTimer);
  if (messages.value.length) upsertActive(messages.value);
  if (askAbort) {
    try {
      askAbort.abort();
    } catch {
      /* ignore */
    }
  }
  stopSpeech();
});

defineExpose({ clearChat, stopSpeech, newChat });
</script>

<template>
  <section class="ask-space" aria-label="答疑空间">
    <div class="ask-layout" :class="{ 'history-open': historyOpen, 'aside-collapsed': asideCollapsed }">
      <aside class="ask-history" :class="{ open: historyOpen }" aria-label="对话历史">
        <button
          class="history-toggle"
          type="button"
          :aria-expanded="historyOpen"
          :title="historyOpen ? '收起历史' : '展开历史'"
          @click="toggleHistory"
        >
          <span class="history-toggle-icon" aria-hidden="true">{{ historyOpen ? "‹" : "›" }}</span>
          <span class="history-toggle-label">历史</span>
        </button>

        <div v-show="historyOpen" class="history-panel">
          <div class="history-panel-head">
            <strong>历史对话</strong>
            <button class="btn-new" type="button" :disabled="loading" @click="newChat">新对话</button>
          </div>
          <div class="history-list" role="list">
            <p v-if="!sessions.length" class="history-empty">还没有保存过的对话</p>
            <button
              v-for="s in sessions"
              :key="s.id"
              type="button"
              class="history-item"
              :class="{ active: s.id === activeId }"
              role="listitem"
              @click="openHistory(s.id)"
            >
              <span class="history-item-main">
                <span class="history-title">{{ s.title || "对话" }}</span>
                <span class="history-time">{{ formatSessionTime(s.updatedAt) }}</span>
              </span>
              <span
                class="history-del"
                aria-label="删除这条对话"
                title="删除"
                role="button"
                tabindex="0"
                @click="deleteHistory(s.id, $event)"
                @keydown.enter.prevent="deleteHistory(s.id, $event)"
              >
                ×
              </span>
            </button>
          </div>
          <p class="history-tip">点一条可回到当时对话，接着问。</p>
        </div>
      </aside>

      <div class="ask-chat">
        <header class="ask-chat-head">
          <div class="head-main">
            <h1>答疑空间</h1>
            <p>
              《决策理论与方法》全课答疑 · 左侧可展开历史
              <span class="ask-desktop-hint">{{ asideCollapsed ? " · 右侧可展开相关讲次" : " · 右侧会列出本次相关讲次" }}</span>
            </p>
          </div>
          <div class="ask-chat-links">
            <button class="linkish" type="button" :disabled="loading" @click="newChat">新对话</button>
            <button class="linkish" type="button" :disabled="!messages.length && !loading" @click="clearChat">清空</button>
            <button class="linkish" type="button" @click="emit('back')">回首页</button>
          </div>
          <details class="ask-more">
            <summary aria-label="更多操作">⋯</summary>
            <div class="ask-more-menu">
              <button type="button" :disabled="!messages.length && !loading" @click="clearChat">清空对话</button>
              <button type="button" @click="emit('back')">回首页</button>
            </div>
          </details>
        </header>

        <div ref="logEl" class="chat-stage">
          <div v-if="!messages.length" class="welcome">
            <p class="welcome-lead">直接问知知。概念、方法分流、解题步骤都可以。</p>
            <div
              class="suggest-viewport"
              @mouseenter="rollPaused = true"
              @mouseleave="rollPaused = false"
            >
              <Transition name="suggest-roll" mode="out-in">
                <div class="suggest-row" :key="pageIndex">
                  <button
                    v-for="s in visibleSuggestions"
                    :key="s"
                    class="chip"
                    type="button"
                    @click="useSuggestion(s)"
                  >
                    {{ s }}
                  </button>
                </div>
              </Transition>
            </div>
          </div>

          <div v-for="(m, i) in messages" :key="i" class="bubble-row" :class="{ mine: m.role === 'user' }">
            <div class="bubble-icon">{{ m.role === "user" ? "我" : "知" }}</div>
            <div class="bubble">
              <button
                v-if="m.role === 'assistant'"
                class="bubble-speak"
                type="button"
                aria-label="口播这条回答"
                title="口播这条回答"
                @click="speakOne(m)"
              >♪</button>
              <img
                v-if="m.image"
                class="bubble-image"
                :src="m.image"
                alt="提问附图"
              />
              <p v-else-if="m.hadImage && m.role === 'user'" class="bubble-image-fallback">（附图）</p>
              <div
                class="bubble-text"
                v-html="renderRichText(m.role === 'assistant' ? stripAskSourceCitations(m.text) : m.text, { math: m.role !== 'user' })"
              />
              <div class="bubble-meta">{{ m.role === "user" ? "学生" : m.topic || "知知" }}</div>
            </div>
          </div>

          <div v-if="loading" class="thinking">知知思考中…</div>
        </div>

        <footer class="composer">
          <div v-if="followSuggestions.length" class="suggest-row compact related-follow">
            <span class="related-follow-label">{{ asideCollapsed ? "结合相关讲次" : "结合右侧相关讲次" }}</span>
            <button
              v-for="s in followSuggestions"
              :key="s"
              class="chip"
              type="button"
              @click="useSuggestion(s)"
            >
              {{ s }}
            </button>
          </div>
          <div v-if="pendingImage" class="composer-attach">
            <img :src="pendingImage" alt="待发送图片" />
            <button class="attach-clear" type="button" aria-label="移除图片" @click="clearPendingImage">×</button>
          </div>
          <p v-if="imageError" class="composer-image-err">{{ imageError }}</p>
          <div class="composer-box">
            <input
              ref="fileEl"
              class="sr-only"
              type="file"
              accept="image/jpeg,image/png,image/webp,image/gif,.jpg,.jpeg,.png,.webp,.gif"
              @change="onPickImage"
            />
            <button
              class="attach-btn"
              type="button"
              title="上传课件截图 / 手写题"
              aria-label="上传图片"
              :disabled="loading || !backendOk"
              @click="openFilePicker"
            >
              <svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 4h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V6q0-2 2-2ZM3 17l5-5 4 4 4-6 5 6M8 8h.01" /></svg>
            </button>
            <textarea
              ref="inputEl"
              aria-label="输入问题"
              v-model="input"
              rows="2"
              placeholder="输入问题，或先贴图再问…"
              @keydown="onKeydown"
            />
            <button
              class="send-btn"
              type="button"
              :disabled="!canSend"
              :aria-label="loading ? '生成中' : '发送'"
              @pointerdown="retainComposerFocus"
              @click="send"
            >
              <span class="send-label">{{ loading ? "…" : "发送" }}</span>
              <span class="send-arrow" aria-hidden="true"><svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 20V4m-7 7 7-7 7 7" /></svg></span>
            </button>
          </div>
          <div class="composer-foot">
            <span class="composer-hint">Shift+Enter 换行</span>
          </div>
          <p v-if="error" class="err">{{ error }}</p>
        </footer>
      </div>

      <aside class="ask-aside" :class="{ collapsed: asideCollapsed }" aria-label="相关讲次">
        <button
          class="aside-toggle"
          type="button"
          :aria-expanded="!asideCollapsed"
          :title="asideCollapsed ? '展开相关讲次' : '收起相关讲次'"
          @click="toggleAside"
        >
          <span class="aside-toggle-icon" aria-hidden="true">{{ asideCollapsed ? "‹" : "›" }}</span>
          <span class="aside-toggle-label">相关讲次</span>
        </button>
        <div v-show="!asideCollapsed" class="ask-aside-head">
          <h2>相关讲次</h2>
          <p v-if="relatedTopics.length">根据刚才的问答推荐，可跳进对应学习台</p>
          <p v-else-if="!hasAssistant">先在左侧提问，这里会列出对应讲次</p>
          <p v-else>这次没对上具体讲次，可从下方目录进入学习台</p>
        </div>
        <div v-show="!asideCollapsed" class="ask-aside-scroll">
          <div v-if="!relatedTopics.length" class="related-empty">
            {{ hasAssistant ? "也可以从下面选一讲继续学。" : "问完后，相关讲次会出现在这里。" }}
          </div>
          <article v-for="r in relatedTopics" :key="r.topicId" class="related-card">
            <small>{{ r.chapterTitle }}</small>
            <h3>{{ r.title }}</h3>
            <ul v-if="uniqueSections(r.sections).length" class="related-sections">
              <li v-for="sec in uniqueSections(r.sections)" :key="sec">{{ sec }}</li>
            </ul>
            <p v-else class="related-desc">{{ r.desc }}</p>
            <button class="related-go" type="button" @click="openRelated(r.topicId)">进入学习台 →</button>
          </article>

          <details class="all-catalog">
            <summary>全部课程（{{ readyCount }} 讲）</summary>
            <section v-for="g in catalogGroups" :key="g.id" class="ask-catalog-group">
              <h3>{{ g.title }}</h3>
              <button
                v-for="t in g.topics"
                :key="t.id"
                class="ask-topic-link"
                type="button"
                @click="openRelated(t.id)"
              >
                <span>{{ t.title }}</span>
                <small>{{ t.type }}</small>
              </button>
            </section>
          </details>
        </div>
        <div v-show="!asideCollapsed" class="ask-aside-foot">
          <p class="ask-aside-tip">{{ relatedTopics.length ? `本次相关 ${relatedTopics.length} 讲` : `共 ${readyCount} 个可学讲次` }}</p>
          <div class="ask-aside-status" :class="{ live: speaking && !paused }">
            {{ speaking ? (paused ? "口播已暂停" : "知知口播中") : "待命" }}
            <button v-if="speaking" class="linkish" type="button" @click="paused ? resume() : pause()">
              {{ paused ? "继续" : "暂停" }}
            </button>
            <button v-if="speaking || currentLine" class="linkish" type="button" @click="stopSpeech">停止</button>
          </div>
        </div>
      </aside>
    </div>
  </section>
</template>

<style scoped>
/* 可用高度来自外壳（手机还需要减去软键盘与导航）。多个栏只在宽度足够时并排。 */
.ask-space { width: 100%; height: 100%; min-height: 0; min-width: 0; container: qa / size; }
.ask-layout {
  --gap: 12px;
  --history: 48px;
  --aside: clamp(216px, 22cqi, 236px);
  display: grid;
  grid-template-columns: var(--history) minmax(0, 1fr) var(--aside);
  grid-template-rows: minmax(0, 1fr);
  gap: var(--gap);
  height: 100%;
}
.ask-layout.history-open { --history: clamp(216px, 22cqi, 226px); }
.ask-layout.aside-collapsed { --aside: 48px; }
.ask-history, .ask-chat, .ask-aside {
  min-width: 0;
  min-height: 0;
}
.ask-history { border-right: 1px solid var(--border); }
.ask-aside { border-left: 1px solid var(--border); }
.ask-history, .history-panel, .ask-aside, .ask-chat { display: flex; flex-direction: column; }
button { min-height: var(--tool); border: 0; padding: 6px 10px; background: transparent; color: var(--primary); font-size: .875rem; font-weight: 600; border-radius: var(--radius); line-height: 1.45; }
button:disabled { color: var(--muted); background: var(--bg); }
h1, h2, p { margin: 0; }
.history-toggle, .aside-toggle {
  flex: none;
  display: flex;
  align-items: center;
  justify-content: flex-start;
  gap: 8px;
  padding: 12px;
  min-height: 44px;
  color: var(--text);
  font-size: .9375rem;
  border-radius: var(--radius);
}
.aside-toggle { justify-content: flex-end; }
.history-toggle-icon, .aside-toggle-icon { font-size: 1.5rem; line-height: 1; }
.history-panel { flex: 1; min-width: 0; min-height: 0; border-top: 1px solid var(--border); padding: 8px; gap: 8px; }
.history-panel-head, .ask-aside-status { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.history-panel-head { justify-content: space-between; padding-left: 6px; }
.history-panel-head strong { font-weight: 650; }
.btn-new { border: 1px solid var(--control-line); }
.history-toggle:focus-visible, .aside-toggle:focus-visible, .history-del:focus-visible { outline-offset: -3px; }
.history-list { flex: 1; min-height: 0; min-width: 0; overflow-y: auto; overscroll-behavior: contain; padding: 5px; }
.history-empty, .history-tip, .history-time, .bubble-meta, .bubble-sources, .composer-foot, .ask-aside-tip, .ask-chat-head p, .ask-aside-head p {
  font-size: .8125rem;
  line-height: 1.6;
  color: var(--muted);
}
.history-tip { padding: 8px; }
.history-item { display: flex; align-items: center; justify-content: space-between; width: 100%; text-align: left; padding: 8px 4px 8px 10px; color: var(--text); }
.history-item + .history-item { margin-top: 6px; }
.history-item.active { color: var(--ink); background: var(--nav-active); font-weight: 700; }
.history-item-main { min-width: 0; }
.history-title { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.history-time { font-weight: 400; }
.history-del { flex: none; display: grid; place-items: center; width: var(--tool); height: var(--tool); border-radius: var(--radius); color: var(--bad); font-size: 1.25rem; }
@container qa (min-width: 900px) {
  .ask-history:not(.open) .history-toggle { flex-direction: column; flex: 1; padding: 16px 0; }
  .ask-history:not(.open) .history-toggle-label { writing-mode: vertical-rl; letter-spacing: .16em; }
  .ask-aside.collapsed .aside-toggle { flex-direction: column; flex: 1; padding: 16px 0; justify-content: flex-start; }
  .ask-aside.collapsed .aside-toggle-label { writing-mode: vertical-rl; letter-spacing: .16em; }
}

/* 正文单独滚动；建议、附件和错误信息不能抢走输入框的空间 */
.ask-chat { container: chat / inline-size; }
.ask-chat-head { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 4px; padding: 8px 10px 16px; border-bottom: 1px solid var(--border); }
.ask-chat-head h1 { font-size: 1.5rem; line-height: 1.4; }
.ask-chat-head p, .ask-aside-head p { margin-top: 4px; }
.ask-chat-links { display: flex; flex-wrap: wrap; gap: 4px; }
.linkish { padding-inline: 8px; }
.ask-more, .send-arrow { display: none; }
.chat-stage {
  flex: 1;
  min-height: 0;
  min-width: 0;
  overflow-y: auto;
  overscroll-behavior: contain;
  padding: 10px;
  scroll-padding: 8px;
}
.welcome { max-width: var(--measure); margin: clamp(8px, 2.6cqh, 30px) auto 0; }
.welcome-lead { font-size: 1.125rem; line-height: 1.65; font-weight: 600; margin: 0 0 18px; text-wrap: pretty; }
.suggest-row { display: grid; grid-template-columns: minmax(0, 1fr); }
.chip {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  min-height: 48px;
  padding: 10px 4px;
  border: 0;
  border-radius: 0;
  border-bottom: 1px solid var(--border);
  text-align: left;
  color: var(--primary);
  font-size: .9375rem;
  font-weight: 500;
  line-height: 1.6;
  overflow-wrap: anywhere;
}
.chip::after { content: "›"; font-size: 1.125rem; flex: none; }
.bubble-row { padding-block: 16px; margin: auto; max-width: var(--measure); }
.bubble-row + .bubble-row { border-top: 1px solid var(--border); }
.bubble-row.mine { text-align: right; padding-inline: 12px; background: var(--bg); }
.bubble-icon { display: none; }
.bubble { min-width: 0; color: var(--text); overflow-wrap: anywhere; }
.bubble-speak { float: right; margin: 0 0 4px 10px; width: var(--tool); padding: 0; border: 1px solid var(--control-line); font-size: 1.125rem; }
.bubble-image { display: block; max-width: 100%; max-height: 240px; margin: 0 0 8px auto; object-fit: contain; }
.bubble-image-fallback { font-size: .875rem; color: var(--muted); }
.bubble-text { line-height: 1.8; font-size: 1rem; }
.mine .bubble-text { font-weight: 650; }
.bubble-meta, .bubble-sources { margin-top: 6px; }
.thinking { color: var(--primary); font-size: .9375rem; }
.composer { min-width: 0; padding: 8px 10px 12px; }
.related-follow { display: flex; gap: 0 12px; flex-wrap: wrap; max-height: 104px; overflow-y: auto; padding: 5px; margin-bottom: 4px; align-items: center; }
.related-follow-label { color: var(--muted); font-size: .8125rem; }
.related-follow .chip { flex: 0 1 auto; min-width: 0; max-width: 100%; padding: 5px 4px; min-height: var(--tool); font-size: .875rem; }
.composer-attach { display: flex; gap: 8px; align-items: center; margin-bottom: 6px; }
.composer-attach img { max-width: 84px; height: 60px; border-radius: var(--radius); object-fit: contain; }
.attach-clear { width: 44px; font-size: 1.25rem; color: var(--bad); }
.composer-image-err, .err { color: var(--bad); font-size: .875rem; max-height: 3.2em; overflow-y: auto; overflow-wrap: anywhere; line-height: 1.6; }
.composer-box {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  align-items: center;
  gap: 8px;
  border: 1px solid var(--control-line);
  padding: 8px;
  border-radius: var(--radius);
}
.composer-box:focus-within { outline: 3px solid var(--focus); outline-offset: 2px; }
.attach-btn, .send-btn { min-width: 44px; min-height: 44px; display: grid; place-items: center; }
.attach-btn { color: var(--text); }
.send-btn { color: #fff; background: var(--primary); padding-inline: 16px; font-size: .9375rem; }
.send-btn:disabled { background: var(--disabled); }
.composer textarea { display: block; padding: 4px; min-width: 0; width: 100%; height: 56px; resize: none; line-height: 1.5; font-size: 1rem; border: 0; background: transparent; }
.composer textarea:focus-visible { outline: 0; }
.composer-foot { padding-top: 6px; }
@container chat (max-width: 560px) {
  .ask-chat-head { padding: 12px; }
  .ask-chat-head h1 { font-size: 1.25rem; }
  .chat-stage { padding: 12px; }
  .welcome { margin-top: 12px; }
  .suggest-row:not(.compact) { grid-template-columns: minmax(0, 1fr); }
  .composer { padding: 8px 12px; }
}

/* 相关讲次和语音状态。留出右下角 108 × 192 浮窗所在的安全区。 */
.ask-aside-head { padding: 16px 16px 12px; }
.ask-aside-head h2 { font-size: 1.125rem; }
.ask-aside-scroll { overflow-y: auto; flex: 1; min-height: 0; padding: 0 16px 12px; }
.related-empty, .related-desc, .related-sections { color: var(--text); font-size: .875rem; line-height: 1.6; }
.related-empty { padding-block: 8px; }
.related-card { padding-block: 12px; border-top: 1px solid var(--border); }
.related-card small { color: var(--muted); font-size: .8125rem; }
.related-card h3 { font-size: 1rem; margin: 4px 0; }
.related-sections { margin: 6px 0; padding-left: 20px; }
.related-go { border: 1px solid var(--control-line); margin-top: 8px; }
.all-catalog { margin-top: 12px; }
.all-catalog summary { min-height: var(--hit); line-height: var(--hit); font-size: .9375rem; color: var(--primary); font-weight: 650; }
.ask-catalog-group h3 { font-size: .9375rem; margin: 12px 0 4px; }
.ask-topic-link { width: 100%; text-align: left; display: flex; align-items: center; justify-content: space-between; gap: 6px; font-weight: 500; padding-inline: 4px; }
.ask-topic-link small { font-size: .75rem; color: var(--muted); flex: none; }
.ask-aside-foot { margin-right: 96px; padding: 10px 4px 10px 14px; border-top: 1px solid var(--border); }
.ask-aside-status { font-size: .8125rem; color: var(--muted); margin-top: 6px; }
.ask-aside-status.live { color: var(--ok); }
@container qa (min-width: 900px) {
  .ask-aside-scroll { padding-bottom: 160px; scroll-padding-bottom: 160px; }
}

/* 平板与小桌面：历史从窄列切换为横条，相关讲次仍然可达 */
@container qa (max-width: 899.99px) {
  .ask-layout, .ask-layout.history-open {
    --gap: 10px;
    grid-template-columns: minmax(0, 1fr);
    grid-template-rows: var(--history) minmax(0, 1fr) clamp(180px, 24cqh, 236px);
  }
  .ask-layout.aside-collapsed, .ask-layout.history-open.aside-collapsed {
    grid-template-rows: var(--history) minmax(0, 1fr) 48px;
  }
  .ask-layout.history-open { --history: clamp(132px, 23cqh, 210px); }
  .ask-history { border-right: 0; border-bottom: 1px solid var(--border); }
  .history-toggle { height: 46px; padding: 0 6px; }
  .history-panel { flex-direction: row; gap: 12px; padding: 4px 12px; }
  .history-list { align-self: stretch; }
  .history-panel-head { flex-direction: column; justify-content: center; gap: 4px; }
  .history-tip { flex: 0 1 9em; align-self: center; }
  .ask-aside { border-left: 0; border-top: 1px solid var(--border); margin-right: 116px; display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.25fr); grid-template-rows: auto minmax(0, 1fr) auto; }
  .ask-aside .aside-toggle { grid-column: 1 / -1; height: 46px; padding: 0 12px; justify-content: flex-start; }
  .ask-aside.collapsed { display: flex; margin-right: 116px; }
  .ask-aside-head { padding: 12px; overflow-y: auto; }
  .ask-aside-foot { margin-right: 0; padding: 8px 12px; overflow-y: auto; max-height: 76px; }
  .ask-aside-scroll { grid-row: 2 / -1; grid-column: 2; padding: 12px; }
}
@container qa (max-width: 899.99px) and (max-height: 550px) {
  .ask-layout, .ask-layout.history-open {
    --gap: 8px;
    grid-template-rows: var(--history) max(280px, 100cqh - var(--history) - 8px) 196px;
  }
  .ask-layout.history-open { --history: 124px; }
  .ask-chat { margin-right: 116px; }
  .ask-chat-head { padding: 8px 12px; }
  .composer { padding-block: 4px; }
  .composer-foot { padding-top: 0; }
  .welcome { margin-block: 0; }
}
@media (hover: hover) and (pointer: fine) {
  button:not(.send-btn):enabled:hover { background: var(--primary-soft); color: var(--primary-hover); }
  .history-del:hover, .attach-clear:hover { color: var(--bad); background: var(--bad-bg); }
  .chip:hover { border-color: var(--primary); }
  .send-btn:enabled:hover { background: var(--primary-hover); }
}
.send-btn:enabled:active { background: var(--primary-down); }

/* 手机版只有历史和聊天两行。窄屏纵向排列，矮屏把历史标题与列表并排。 */
@media (max-width: 720px), (orientation: landscape) and (max-height: 500px) and (max-width: 1000px) and (pointer: coarse) {
  .ask-layout, .ask-layout.history-open {
    --gap: 8px;
    --history: 46px;
    grid-template-columns: minmax(0, 1fr);
    grid-template-rows: var(--history) minmax(0, 1fr);
    min-height: 0;
  }
  .ask-chat { margin-right: 0; }
  .ask-layout.history-open { --history: clamp(184px, 29cqh, 228px); }
  .ask-aside, .ask-desktop-hint, .ask-chat-links, .composer-foot, .send-label { display: none; }
  .ask-history:not(.open) .history-toggle, .history-toggle { flex: none; height: 44px; padding: 0 6px; flex-direction: row; }
  .ask-history:not(.open) .history-toggle-label { writing-mode: horizontal-tb; }
  .history-panel { flex-direction: column; padding: 0 0 6px; gap: 0; }
  .history-panel-head { flex-direction: row; justify-content: space-between; padding: 4px 0 0 6px; }
  .history-item { padding-block: 4px; }
  .history-tip { flex: none; padding: 2px 6px; align-self: flex-start; }
  .ask-chat-head { position: relative; padding: 8px 50px 12px 4px; justify-content: start; text-align: left; }
  .ask-chat-head h1 { font-size: 1.1875rem; }
  .ask-more { display: block; position: absolute; right: 6px; top: 4px; z-index: 5; }
  .ask-more summary {
    display: grid;
    place-items: center;
    width: 44px;
    height: 44px;
    list-style: none;
    border-radius: var(--radius);
    font-size: 1.25rem;
    color: var(--primary);
    background: transparent;
  }
  .ask-more summary::-webkit-details-marker { display: none; }
  .ask-more:not([open]) .ask-more-menu { display: none; }
  .ask-more-menu {
    position: absolute;
    top: 48px;
    right: 0;
    width: 130px;
    padding: 6px;
    border-radius: var(--radius);
    border: 1px solid var(--border);
    background: var(--surface);
    box-shadow: var(--shadow-float);
  }
  .ask-more-menu button { display: block; width: 100%; text-align: left; }
  .chat-stage { padding: 6px; }
  .welcome { margin: 8px 0; }
  .welcome-lead { font-size: 1rem; margin-bottom: 12px; }
  .welcome .suggest-row { gap: 0; }
  .welcome .chip { display: flex; gap: 12px; justify-content: space-between; align-items: center; }
  .bubble-row { padding-block: 10px; }
  .bubble-speak { margin: -4px -4px 4px 6px; }
  .composer { padding: 6px; }
  .related-follow { max-height: 80px; }
  .related-follow-label { flex-basis: 100%; }
  .composer-box { gap: 6px; padding: 4px; }
  .composer textarea { height: 52px; padding: 2px; }
  .send-arrow { display: block; }
  .send-btn { width: 44px; padding: 0; }
  @container qa (max-height: 420px) {
    .ask-layout, .ask-layout.history-open { --gap: 4px; }
    .ask-layout.history-open { --history: 104px; }
    .history-panel { flex-direction: row; align-items: center; gap: 8px; padding: 0 8px; overflow-y: auto; }
    .history-panel-head { flex: none; padding: 0; gap: 6px; }
    .history-panel-head strong { font-size: .875rem; }
    .history-list { flex: 1 1 auto; min-width: 130px; padding: 2px; }
    .history-tip { align-self: center; }
    .history-empty { line-height: 48px; }
    .ask-chat-head { min-height: 46px; padding-block: 0; }
    .ask-more { top: 0; }
    .ask-chat-head p { display: none; }
    .composer { padding: 2px 6px 4px; }
    .composer-box { padding: 2px; }
    .composer textarea { height: 44px; }
    .composer-attach, .related-follow { margin: 0; }
    .composer-attach img { height: 44px; }
    .related-follow { padding: 0; }
  }
  @container qa (max-height: 365px) {
    /* 保留聊天正文的最低可视高度；极矮窗口/附件展开时由本区滚动。 */
    .ask-layout { overflow-y: auto; grid-template-rows: var(--history) minmax(145px, 1fr); }
    .ask-layout.history-open { grid-template-rows: var(--history) minmax(145px, 1fr); }
  }
  @container qa (min-width: 600px) and (max-height: 420px) {
    .ask-chat { margin-right: 0; }
    .composer { display: flex; align-items: center; gap: 8px; }
    .composer-box { flex: 1 0 42%; min-width: 0; }
    .related-follow { flex: 1 1 35%; min-width: 0; max-height: 48px; }
    .related-follow-label { flex-basis: auto; font-size: .8125rem; }
    .related-follow .chip { width: 100%; }
    .err, .composer-image-err { max-width: 22%; }
  }
  @container qa (max-width: 599.99px) and (max-height: 420px) {
    .ask-chat { margin-right: 0; }
    .history-panel { flex-wrap: wrap; }
    .history-panel-head { gap: 4px; }
    .history-panel-head strong { font-size: .8125rem; }
    .history-list { flex-basis: 136px; }
    .history-tip { flex: 1 0 9em; }
    .related-follow { max-height: 44px; }
    .ask-layout:has(.related-follow, .composer-attach, .err, .composer-image-err) { grid-template-rows: var(--history) minmax(212px, 1fr); }
  }
}

@media (min-width: 1441px) and (pointer: fine) {
  @container qa (min-width: 1360px) {
    .ask-layout {
      --gap: clamp(16px, 1.35cqi, 26px);
      --history: 52px;
      --aside: clamp(334px, 25cqi, 488px);
      grid-template-columns: var(--history) minmax(0, 1fr) var(--aside);
    }
    .ask-layout.aside-collapsed { --aside: 48px; }
    .ask-layout.history-open { --history: clamp(226px, 13.5cqi, 254px); }
    /* 无论是否已有消息，输出区独立滚动，输入区接在下方。 */
    .chat-stage { flex: 1 1 0; }
    .composer { flex: 0 0 auto; }
    @media (min-height: 800px) {
      .composer textarea { height: clamp(108px, 13.4dvh, 148px); }
      .composer-box :is(.attach-btn, .send-btn) { align-self: end; }
    }
    .welcome { max-width: none; margin: 16px 0 0; }
    .welcome .suggest-row { grid-template-columns: repeat(2, minmax(0, 1fr)); column-gap: 24px; }
    .bubble-row { margin-inline: 0; max-width: none; }
    .bubble-text :deep(:is(.md-p, .md-ul, .md-ol, .md-quote)) { max-inline-size: 42ic; }
    .mine .bubble-text :deep(.md-p) { margin-inline-start: auto; }
    /* 整面目录在默认浮窗之上结束，内部上下滚动。浮窗拖动的坐标逻辑不变。 */
    .ask-aside { max-height: max(222px, 100cqh - 200px); }
    .ask-aside-scroll { padding-bottom: 12px; scroll-padding-block: 10px; }
    .ask-aside-foot { margin-right: 0; padding-inline: 16px; }
    .ask-topic-link { min-height: var(--hit); }
    .ask-topic-link span { min-width: 0; overflow-wrap: anywhere; }
    .ask-catalog-group { overflow-wrap: anywhere; }
  }
}
</style>
