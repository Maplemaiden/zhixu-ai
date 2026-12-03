<script setup>
import { computed, nextTick, onDeactivated, onMounted, onUnmounted, ref, toRef, watch } from "vue";
import { api } from "../api";
import { chapters, collectRelatedLectures, readyTopics } from "../data/catalog";
import { useAskSessions } from "../composables/useAskSessions";
import { useSpeech } from "../composables/useSpeech";
import { renderRichText } from "../utils/renderRichText";
import { answerToSpeakLines } from "../utils/speakPlain";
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

function formatSourceItem(s) {
  const cleanTitle = String(s?.title || "").replace(/^#+\s*/, "").trim();
  return `${s?.source || ""}${cleanTitle ? " · " + cleanTitle : ""}`;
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
    const answer = res.answer || "暂时没有生成回答，请换个问法再试。";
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
  speakAnswer(m.text);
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
    <div class="ask-layout" :class="{ 'history-open': historyOpen }">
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
              <span class="ask-desktop-hint"> · 右侧会列出本次相关讲次</span>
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
                v-html="renderRichText(m.text, { math: m.role !== 'user' })"
              />
              <div class="bubble-meta">{{ m.role === "user" ? "学生" : m.topic || "知知" }}</div>
              <div v-if="m.sources?.length" class="bubble-sources">
                教材来源：
                <span v-for="(s, si) in m.sources" :key="si">
                  {{ formatSourceItem(s) }}{{ si < m.sources.length - 1 ? "；" : "" }}
                </span>
              </div>
            </div>
          </div>

          <div v-if="loading" class="thinking">知知思考中…</div>
        </div>

        <footer class="composer">
          <div v-if="followSuggestions.length" class="suggest-row compact related-follow">
            <span class="related-follow-label">结合右侧相关讲次</span>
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
              图
            </button>
            <textarea
              ref="inputEl"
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
              <span class="send-arrow" aria-hidden="true">↑</span>
            </button>
          </div>
          <div class="composer-foot">
            <span class="composer-hint">Shift+Enter 换行</span>
          </div>
          <p v-if="error" class="err">{{ error }}</p>
        </footer>
      </div>

      <aside class="ask-aside">
        <div class="ask-aside-head">
          <h2>相关知识点</h2>
          <p v-if="relatedTopics.length">根据刚才的问答推荐，可跳进对应学习台</p>
          <p v-else-if="!hasAssistant">先在左侧提问，这里会列出对应讲次</p>
          <p v-else>这次没对上具体讲次，可从下方目录进入学习台</p>
        </div>
        <div class="ask-aside-scroll">
          <div v-if="!relatedTopics.length" class="related-empty">
            {{ hasAssistant ? "也可以从下面选一讲继续学。" : "问完后，相关讲次会出现在这里。" }}
          </div>
          <article v-for="r in relatedTopics" :key="r.topicId" class="related-card">
            <small>{{ r.chapterTitle }}</small>
            <h3>{{ r.title }}</h3>
            <ul v-if="r.sections.length" class="related-sections">
              <li v-for="sec in r.sections.slice(0, 3)" :key="sec">{{ sec }}</li>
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
        <div class="ask-aside-foot">
          <p class="ask-aside-tip">{{ relatedTopics.length ? `本次相关 ${relatedTopics.length} 讲` : `共 ${readyCount} 个可学讲次` }}</p>
          <div class="ask-aside-status" :class="{ live: speaking && !paused }">
            <span class="dot" />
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
.ask-space {
  height: 100%;
  min-height: 0;
  color: var(--ink);
  display: flex;
  flex-direction: column;
}
.ask-layout {
  flex: 1;
  min-height: 0;
  display: grid;
  grid-template-columns: 44px minmax(0, 1.55fr) minmax(260px, 0.72fr);
  gap: 12px;
  transition: grid-template-columns 0.2s ease;
}
.ask-layout.history-open {
  grid-template-columns: minmax(220px, 260px) minmax(0, 1.55fr) minmax(240px, 0.72fr);
}
.ask-history {
  min-width: 0;
  min-height: 0;
  display: flex;
  border-radius: 18px;
  border: 1px solid var(--border);
  background: #fff;
  box-shadow: var(--shadow);
  overflow: hidden;
}
.history-toggle {
  width: 44px;
  flex: none;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: flex-start;
  gap: 10px;
  padding: 14px 0;
  border: 0;
  background: #f7f8fc;
  color: #5b6280;
  cursor: pointer;
  font: inherit;
}
.history-toggle:hover {
  background: #f0edff;
  color: #3f35a6;
}
.history-toggle-icon {
  width: 22px;
  height: 22px;
  border-radius: 50%;
  border: 1px solid #d5d9e8;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 14px;
  font-weight: 800;
  background: #fff;
}
.history-toggle-label {
  writing-mode: vertical-rl;
  letter-spacing: 0.18em;
  font-size: 12px;
  font-weight: 800;
}
.history-panel {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  border-left: 1px solid #eceef5;
  background: #fff;
}
.history-panel-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 12px 12px 10px;
  border-bottom: 1px solid #eceef5;
  flex-shrink: 0;
}
.history-panel-head strong {
  font-size: 13px;
  font-weight: 850;
  color: var(--ink);
}
.btn-new {
  border: 0;
  border-radius: 999px;
  padding: 5px 10px;
  background: #f0edff;
  color: #3f35a6;
  font: inherit;
  font-size: 12px;
  font-weight: 750;
  cursor: pointer;
}
.btn-new:hover:not(:disabled) {
  background: #e6e0ff;
}
.btn-new:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}
.history-list {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 8px;
  scrollbar-width: thin;
}
.history-empty {
  margin: 18px 8px;
  font-size: 12px;
  color: var(--muted);
  line-height: 1.6;
}
.history-item {
  width: 100%;
  display: flex;
  align-items: flex-start;
  gap: 6px;
  text-align: left;
  border: 1px solid transparent;
  background: transparent;
  border-radius: 12px;
  padding: 9px 8px;
  cursor: pointer;
  color: var(--ink);
  font: inherit;
}
.history-item:hover {
  background: #f6f4ff;
  border-color: #e4dff8;
}
.history-item.active {
  background: #f0edff;
  border-color: #d8cffd;
}
.history-item-main {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 3px;
}
.history-title {
  font-size: 12.5px;
  font-weight: 750;
  line-height: 1.4;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.history-time {
  font-size: 11px;
  color: var(--muted);
  font-weight: 650;
}
.history-del {
  flex: none;
  width: 22px;
  height: 22px;
  border-radius: 8px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  color: #9aa1b5;
  font-size: 16px;
  line-height: 1;
}
.history-del:hover {
  background: #fff1f0;
  color: #c95b45;
}
.history-tip {
  margin: 0;
  padding: 8px 12px 12px;
  font-size: 11px;
  color: #a5aab9;
  line-height: 1.5;
  border-top: 1px solid #f0f1f6;
  flex-shrink: 0;
}
.ask-chat {
  min-width: 0;
  min-height: 0;
  display: flex;
  flex-direction: column;
  border-radius: 22px;
  border: 1px solid var(--border);
  background: #fff;
  box-shadow: var(--shadow);
  overflow: hidden;
}
.ask-chat-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
  padding: 16px 18px 12px;
  border-bottom: 1px solid #eceef5;
  flex-shrink: 0;
  background: #fbfbff;
}
.ask-chat-head h1 {
  margin: 0;
  font-size: 20px;
  font-weight: 900;
  letter-spacing: -0.02em;
  color: var(--ink);
}
.ask-chat-head p {
  margin: 5px 0 0;
  font-size: 12px;
  color: var(--muted);
  font-weight: 650;
}
.ask-chat-links {
  display: flex;
  gap: 14px;
  flex-wrap: wrap;
  padding-top: 4px;
}
.chat-stage {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 16px 18px;
  scrollbar-width: thin;
  background: #fff;
}
.welcome {
  margin: 6vh auto 0;
  max-width: 560px;
  text-align: center;
}
.welcome-lead {
  margin: 0 0 18px;
  font-size: 15px;
  line-height: 1.7;
  color: var(--text);
}
.suggest-viewport {
  overflow: hidden;
  min-height: 108px;
}
.suggest-row {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  justify-content: center;
}
.suggest-roll-enter-active,
.suggest-roll-leave-active {
  transition: transform 0.45s ease, opacity 0.45s ease;
}
.suggest-roll-enter-from {
  transform: translateY(22px);
  opacity: 0;
}
.suggest-roll-leave-to {
  transform: translateY(-22px);
  opacity: 0;
}
.suggest-row.compact {
  justify-content: flex-start;
  margin-bottom: 12px;
}
.related-follow {
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.related-follow-label {
  flex: 0 0 auto;
  font-size: 11px;
  font-weight: 700;
  color: #8a90a8;
  padding: 0 2px;
}
.chip {
  border: 1px solid #e6e7f2;
  background: #fff;
  color: #5b6280;
  border-radius: 999px;
  padding: 10px 14px;
  font-size: 12px;
  font-weight: 650;
  text-align: left;
  cursor: pointer;
  transition: border-color 0.15s ease, background 0.15s ease, color 0.15s ease;
}
.chip:hover {
  border-color: #cfc8f5;
  background: #f6f4ff;
  color: #4f46a8;
}
.bubble-row {
  display: flex;
  gap: 12px;
  margin-bottom: 16px;
  align-items: flex-start;
}
.bubble-row.mine {
  flex-direction: row-reverse;
}
.bubble-icon {
  width: 36px;
  height: 36px;
  border-radius: 50%;
  background: var(--primary-soft);
  color: var(--primary);
  display: grid;
  place-items: center;
  font-size: 12px;
  font-weight: 800;
  flex: none;
}
.bubble-row.mine .bubble-icon {
  background: #ebe8ff;
  color: #4f46a8;
}
.bubble {
  max-width: min(92%, 680px);
  background: #f7f8fc;
  border: 1px solid #eceef5;
  border-radius: 18px;
  padding: 14px 16px;
  color: var(--text);
}
.bubble-row.mine .bubble {
  background: #ebe8ff;
  border-color: transparent;
  color: var(--ink);
}
.bubble-image {
  display: block;
  max-width: min(100%, 280px);
  max-height: 180px;
  width: auto;
  height: auto;
  object-fit: contain;
  border-radius: 12px;
  margin: 0 0 10px;
  background: #fff;
}
.bubble-image-fallback {
  margin: 0 0 8px;
  font-size: 12px;
  color: #8a84b8;
}
.bubble-text {
  font-size: 15px;
  line-height: 1.75;
  overflow-wrap: anywhere;
}
.bubble-text :deep(.md-p) {
  margin: 0 0 0.55em;
}
.bubble-text :deep(.md-p:last-child),
.bubble-text :deep(.md-h:last-child) {
  margin-bottom: 0;
}
.bubble-text :deep(.md-h) {
  margin: 0.35em 0 0.55em;
}
.bubble-text :deep(.md-ul),
.bubble-text :deep(.md-ol) {
  margin: 0.35em 0 0.65em;
  padding-left: 1.35em;
}
.bubble-text :deep(li) {
  margin: 0.2em 0;
}
.bubble-text :deep(strong) {
  font-weight: 800;
  color: var(--ink);
}
.bubble-text :deep(code) {
  font-size: 0.92em;
  padding: 0.05em 0.35em;
  border-radius: 5px;
  background: rgba(102, 88, 223, 0.08);
}
.bubble-meta {
  margin-top: 8px;
  font-size: 11px;
  color: #a5aab9;
}
.bubble-row.mine .bubble-meta {
  color: #8a84b8;
}
.bubble-sources {
  margin-top: 8px;
  font-size: 12px;
  color: #6b5fad;
  line-height: 1.5;
}
.thinking {
  margin: 8px 0 0 48px;
  font-size: 13px;
  color: var(--primary);
  font-weight: 650;
}
.composer {
  flex-shrink: 0;
  padding: 12px 16px 16px;
  border-top: 1px solid #eceef5;
  background: #fbfbff;
}
.composer-attach {
  position: relative;
  display: inline-flex;
  margin: 0 0 10px;
  padding: 6px;
  border-radius: 12px;
  background: #fff;
  border: 1px solid #e2e4ef;
}
.composer-attach img {
  display: block;
  max-width: 140px;
  max-height: 88px;
  object-fit: contain;
  border-radius: 8px;
}
.attach-clear {
  position: absolute;
  top: 2px;
  right: 2px;
  width: 22px;
  height: 22px;
  border: 0;
  border-radius: 50%;
  background: rgba(24, 28, 48, 0.72);
  color: #fff;
  font-size: 14px;
  line-height: 1;
  cursor: pointer;
}
.composer-image-err {
  margin: 0 0 8px;
  font-size: 12px;
  color: #b42318;
}
.composer-box {
  display: grid;
  grid-template-columns: auto 1fr auto;
  gap: 10px;
  align-items: end;
  padding: 12px;
  border-radius: 16px;
  background: #fff;
  border: 1px solid #e2e4ef;
}
.composer-box:focus-within {
  border-color: #c8c3f2;
  box-shadow: 0 0 0 3px rgba(102, 88, 223, 0.08);
}
.attach-btn {
  width: 44px;
  height: 44px;
  border: 1px solid #e2e4ef;
  border-radius: 14px;
  background: #f5f6fb;
  color: #5b6280;
  font-size: 14px;
  font-weight: 800;
  cursor: pointer;
  flex: none;
}
.attach-btn:hover:not(:disabled) {
  background: #eef0ff;
  color: #4f46a8;
  border-color: #cfc8f5;
}
.attach-btn:disabled {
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
.composer textarea {
  width: 100%;
  border: 0;
  background: transparent;
  padding: 8px 6px;
  resize: none;
  min-height: 52px;
  max-height: 140px;
  font: inherit;
  font-size: 15px;
  line-height: 1.55;
  color: var(--ink);
}
.composer textarea:focus {
  outline: none;
}
.composer textarea::placeholder {
  color: #9aa1b5;
}
.send-btn {
  border: 0;
  border-radius: 14px;
  min-width: 72px;
  height: 44px;
  padding: 0 16px;
  background: var(--primary);
  color: #fff;
  font-size: 14px;
  font-weight: 800;
  cursor: pointer;
}
.send-btn:hover:not(:disabled) {
  background: #5749c9;
}
.send-btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}
.composer-foot {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  margin-top: 10px;
}
.linkish {
  border: 0;
  background: transparent;
  color: var(--muted);
  font-size: 12px;
  font-weight: 650;
  padding: 0;
  cursor: pointer;
}
.linkish:hover:not(:disabled) {
  color: var(--primary);
}
.linkish:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}
.composer-hint {
  font-size: 11px;
  color: #a5aab9;
}
.err {
  margin: 8px 0 0;
  color: var(--bad);
  font-size: 13px;
}
.ask-aside {
  min-width: 0;
  min-height: 0;
  display: flex;
  flex-direction: column;
  border-radius: 22px;
  border: 1px solid var(--border);
  background: #fff;
  box-shadow: var(--shadow);
  overflow: hidden;
}
.ask-aside-head {
  padding: 16px 16px 12px;
  border-bottom: 1px solid #eceef5;
  background: #fbfbff;
  flex-shrink: 0;
}
.ask-aside-head h2 {
  margin: 0;
  font-size: 16px;
  font-weight: 850;
  color: var(--ink);
}
.ask-aside-head p {
  margin: 6px 0 0;
  font-size: 12px;
  color: var(--muted);
  line-height: 1.5;
}
.ask-aside-scroll {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 10px 12px 14px;
  scrollbar-width: thin;
}
.related-empty {
  margin: 8px 4px 16px;
  padding: 14px 12px;
  border-radius: 14px;
  background: #f6f4ff;
  color: #6b7190;
  font-size: 12px;
  line-height: 1.6;
}
.related-card {
  margin-bottom: 12px;
  padding: 12px;
  border: 1px solid #e8e6f4;
  border-radius: 16px;
  background: #fcfbff;
}
.related-card small {
  display: block;
  font-size: 11px;
  font-weight: 800;
  color: #7b6fc0;
  letter-spacing: 0.02em;
}
.related-card h3 {
  margin: 4px 0 8px;
  font-size: 14px;
  font-weight: 850;
  line-height: 1.4;
  color: var(--ink);
}
.related-sections {
  margin: 0 0 10px;
  padding-left: 1.1em;
  color: #5c647c;
  font-size: 12px;
  line-height: 1.55;
}
.related-desc {
  margin: 0 0 10px;
  font-size: 12px;
  line-height: 1.55;
  color: #5c647c;
}
.related-go {
  border: 0;
  border-radius: 10px;
  padding: 7px 12px;
  background: #18263f;
  color: #fff;
  font-size: 12px;
  font-weight: 750;
  cursor: pointer;
}
.related-go:hover {
  background: #24354f;
}
.all-catalog {
  margin-top: 8px;
  border-top: 1px dashed #e6e8f2;
  padding-top: 10px;
}
.all-catalog summary {
  cursor: pointer;
  font-size: 12px;
  font-weight: 800;
  color: #6d738c;
  padding: 6px 4px;
}
.all-catalog[open] summary {
  margin-bottom: 8px;
}
.ask-catalog-group {
  margin-bottom: 14px;
}
.ask-catalog-group h3 {
  margin: 0 0 8px;
  padding: 0 4px;
  font-size: 11px;
  font-weight: 800;
  letter-spacing: 0.04em;
  color: #8a90a5;
}
.ask-topic-link {
  width: 100%;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 2px;
  text-align: left;
  border: 1px solid transparent;
  background: transparent;
  border-radius: 12px;
  padding: 9px 10px;
  cursor: pointer;
  color: var(--ink);
}
.ask-topic-link:hover {
  background: #f6f4ff;
  border-color: #e4dff8;
}
.ask-topic-link span {
  font-size: 13px;
  font-weight: 700;
  line-height: 1.4;
}
.ask-topic-link small {
  font-size: 11px;
  color: var(--muted);
}
.ask-aside-foot {
  flex-shrink: 0;
  padding: 12px 14px 14px;
  border-top: 1px solid #eceef5;
  background: #fbfbff;
}
.ask-aside-tip {
  margin: 0 0 8px;
  font-size: 11px;
  color: #a5aab9;
}
.ask-aside-status {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  font-size: 12px;
  font-weight: 650;
  color: var(--muted);
}
.ask-aside-status .dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #c5cada;
}
.ask-aside-status.live .dot {
  background: #52b996;
  box-shadow: 0 0 0 3px rgba(82, 185, 150, 0.2);
}
.ask-aside-status.live {
  color: #158a65;
}
@media (max-width: 980px) {
  .ask-layout,
  .ask-layout.history-open {
    grid-template-columns: 1fr;
    grid-template-rows: auto minmax(0, 1fr) minmax(180px, 32vh);
  }
  .ask-history {
    order: 0;
    max-height: 42vh;
  }
  .ask-history:not(.open) {
    max-height: 48px;
  }
  .history-toggle {
    width: 100%;
    flex-direction: row;
    justify-content: flex-start;
    gap: 8px;
    padding: 10px 12px;
  }
  .history-toggle-label {
    writing-mode: horizontal-tb;
    letter-spacing: 0.06em;
  }
  .history-panel {
    border-left: 0;
    border-top: 1px solid #eceef5;
  }
  .ask-aside {
    order: 2;
  }
  .welcome {
    margin-top: 3vh;
  }
}
@media (max-width: 720px), (orientation: landscape) and (max-height: 500px) and (max-width: 1000px) and (pointer: coarse) {
  .composer-hint {
    display: none;
  }
  .ask-chat-head h1 {
    font-size: 18px;
  }
}
@media (max-width: 720px), (orientation: landscape) and (max-height: 500px) and (max-width: 1000px) and (pointer: coarse) {
  .ask-space { height: auto; flex: 1; }
  .ask-layout { grid-template-rows: minmax(0,1fr); gap: 0; }
  .ask-aside, .ask-desktop-hint { display: none; }
  .ask-chat { border-radius: 16px; }
  .ask-chat-head { gap: 6px; align-items: center; padding: 6px 10px; }
  .ask-chat-links { flex: none; gap: 6px; align-items: center; }
  .ask-chat-links button, .composer-foot button { min-height: 44px; }
  .chat-stage { padding: 10px; overscroll-behavior: contain; }
  .welcome { margin: 12px auto 0; text-align: left; }
  .welcome-lead { margin-bottom: 10px; }
  .suggest-viewport { min-height: 0; }
  .suggest-row { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); align-items: stretch; gap: 6px; }
  .suggest-row .chip { min-height: 44px; padding: 6px; white-space: normal; }
  .composer .related-follow-label { width: 100%; }
  .composer .related-follow .chip { font-size: 12px; }
  .bubble-row { gap: 6px; }
  .bubble { min-width: 0; max-width: calc(100% - 42px); padding: 10px; }
  .bubble-text :deep(.md-table-wrap), .bubble-text :deep(.katex-display) { max-width: 100%; overflow-x: auto; }
  .composer { padding: 6px 8px; }
  .composer-box { grid-template-columns: auto minmax(0, 1fr) auto; gap: 6px; padding: 6px; }
  .attach-btn { width: 40px; height: 40px; border-radius: 12px; }
  .composer textarea { min-width: 0; min-height: 44px; font-size: 16px; }
  .send-btn { min-width: 56px; min-height: 44px; }
}
.send-arrow { display: none; }
.ask-more { display: none; }
.bubble { position: relative; }
.bubble-speak {
  position: absolute;
  top: 6px;
  right: 6px;
  width: 32px;
  height: 32px;
  padding: 0;
  border: 1px solid #e2e4ef;
  border-radius: 50%;
  background: #fff;
  color: #6b7192;
  font-size: 14px;
  line-height: 1;
  cursor: pointer;
  opacity: 0.85;
}
.bubble-speak:hover {
  color: var(--primary);
  border-color: #cfc8f5;
  opacity: 1;
}
.bubble-row.mine .bubble-speak { display: none; }

@media (max-width: 720px), (orientation: landscape) and (max-height: 500px) and (max-width: 1000px) and (pointer: coarse) {
  /* 3.1 标题居中，操作收进「⋯」 */
  .ask-chat-head {
    position: relative;
    flex-direction: column;
    align-items: center;
    text-align: center;
    padding: 14px 44px 10px;
  }
  .ask-chat-head h1 { font-size: 19px; }
  .ask-chat-head p { margin-top: 4px; }
  .ask-chat-links { display: none; }
  .ask-more { display: block; position: absolute; top: 8px; right: 8px; }
  .ask-more summary {
    list-style: none;
    width: 36px;
    height: 36px;
    display: flex;
    align-items: center;
    justify-content: center;
    border-radius: 10px;
    background: #f2f0fb;
    color: #514199;
    font-size: 18px;
    line-height: 1;
    cursor: pointer;
  }
  .ask-more summary::-webkit-details-marker { display: none; }
  /* 显式隐藏：作者写的 display:block 会覆盖 UA 对 details 收起的处理，避免留下不可见的空盒 */
  .ask-more:not([open]) .ask-more-menu { display: none; }
  .ask-more-menu {
    position: absolute;
    right: 0;
    top: 40px;
    z-index: 5;
    min-width: 120px;
    padding: 4px;
    background: #fff;
    border: 1px solid #e6e7f2;
    border-radius: 12px;
    box-shadow: 0 10px 24px rgba(32, 36, 58, 0.12);
  }
  .ask-more-menu button {
    display: block;
    width: 100%;
    min-height: 42px;
    padding: 0 10px;
    border: 0;
    border-radius: 9px;
    background: transparent;
    color: #333a55;
    font: inherit;
    font-size: 14px;
    text-align: left;
    cursor: pointer;
  }
  .ask-more-menu button:disabled { color: #b3b7c8; }

  /* 3.2 预设问题竖排 */
  .welcome .suggest-row {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: 8px;
    justify-items: stretch;
  }
  .welcome .suggest-row .chip {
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
  .welcome .suggest-row .chip::after {
    content: "›";
    color: #9aa0bb;
    font-size: 16px;
    flex: none;
  }

  /* 3.3 发送按钮：44×44 圆形，与输入框底部对齐 */
  .composer-box {
    /* 居中而不是贴底：textarea 两行时按钮上下留白才会相等（原来 26/0） */
    align-items: center;
    padding: 8px 8px 8px 12px;
    gap: 8px;
  }
  .composer-box textarea { min-height: 44px; padding: 10px 4px; }
  .send-btn {
    width: 44px;
    height: 44px;
    min-width: 44px;
    padding: 0;
    border-radius: 50%;
    display: flex;
    align-items: center;
    justify-content: center;
  }
  .send-label { display: none; }
  .send-arrow { display: block; font-size: 18px; line-height: 1; }
  .composer { padding: 8px 10px calc(8px + env(safe-area-inset-bottom)); }
  .composer-foot { display: none; }

  /* 3.4 气泡口播按钮加大到可点 */
  .bubble-speak {
    width: 32px;
    height: 32px;
    top: 4px;
    right: 4px;
    font-size: 14px;
  }
  .bubble { padding-right: 42px; }
}

</style>
