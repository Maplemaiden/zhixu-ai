<script setup>
import { computed, nextTick, onDeactivated, onMounted, onUnmounted, ref, watch } from "vue";
import { api } from "../api";
import { chapters, collectRelatedLectures, readyTopics } from "../data/catalog";
import { useSpeech } from "../composables/useSpeech";
import { renderRichText } from "../utils/renderRichText";

const props = defineProps({
  backendOk: { type: Boolean, default: true },
  seedQuestion: { type: String, default: "" },
});

const emit = defineEmits(["back", "open-topic", "seed-consumed", "speech"]);

const { speaking, paused, currentLine, stop, speakText, pause, resume } = useSpeech();

const input = ref("");
const loading = ref(false);
const error = ref("");
const messages = ref([]);
const logEl = ref(null);
const inputEl = ref(null);
let askAbort = null;
let askReqId = 0;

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

function clearChat() {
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
  messages.value = [];
  error.value = "";
  stopSpeech();
}

async function send() {
  const q = input.value.trim();
  if (!q || loading.value || !props.backendOk) return;
  const myId = ++askReqId;
  const ctrl = typeof AbortController !== "undefined" ? new AbortController() : null;
  askAbort = ctrl;
  const history = messages.value
    .filter((m) => (m.role === "user" || m.role === "assistant") && m.topic !== "系统")
    .slice(-6)
    .map((m) => ({ role: m.role, text: m.text }));
  loading.value = true;
  error.value = "";
  messages.value.push({ role: "user", text: q });
  input.value = "";
  await scrollBottom();
  let followReply = true;
  try {
    const res = await api.ask(q, "course", {
      section: null,
      sectionLabel: "全课答疑",
      history,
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
      question: q,
    });
    speakText(String(answer).replace(/[#*`$]/g, " ").replace(/\s+/g, " ").slice(0, 360));
  } catch (e) {
    if (myId !== askReqId || e?.name === "AbortError") return;
    followReply = isNearBottom();
    error.value = e.message || String(e);
    messages.value.push({
      role: "assistant",
      text: `抱歉，这次没有答上：${error.value}`,
      topic: "系统",
    });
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
  speakText(String(m.text || "").replace(/\s+/g, " ").slice(0, 360));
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
  () => props.seedQuestion,
  async (q) => {
    const text = String(q || "").trim();
    if (!text) return;
    input.value = text;
    emit("seed-consumed");
    await nextTick();
    await send();
  },
  { immediate: true }
);

watch([speaking, paused, currentLine], () => {
  emitSpeech();
});

onMounted(() => {
  rollTimer = setInterval(() => {
    if (!rollPaused.value && !messages.value.length) nextSuggestionPage();
  }, 10000);
});
onDeactivated(() => {
  stopSpeech();
});
onUnmounted(() => {
  if (rollTimer) clearInterval(rollTimer);
  if (askAbort) {
    try {
      askAbort.abort();
    } catch {
      /* ignore */
    }
  }
  stopSpeech();
});

defineExpose({ clearChat, stopSpeech });
</script>

<template>
  <section class="ask-space" aria-label="答疑空间">
    <div class="ask-layout">
      <div class="ask-chat">
        <header class="ask-chat-head">
          <div class="head-main">
            <h1>答疑空间</h1>
            <p>《决策理论与方法》全课答疑<span class="ask-desktop-hint"> · 右侧会列出本次相关讲次</span></p>
          </div>
          <div class="ask-chat-links">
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
          <div v-if="messages.length" class="suggest-row compact">
            <button
              v-for="s in visibleSuggestions.slice(0, 3)"
              :key="s"
              class="chip"
              type="button"
              @click="useSuggestion(s)"
            >
              {{ s }}
            </button>
          </div>
          <div class="composer-box">
            <textarea
              ref="inputEl"
              v-model="input"
              rows="2"
              placeholder="输入问题，Enter 发送…"
              @keydown="onKeydown"
            />
            <button
              class="send-btn"
              type="button"
              :disabled="loading || !backendOk || !input.trim()"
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
  grid-template-columns: minmax(0, 1.55fr) minmax(260px, 0.72fr);
  gap: 16px;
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
.composer-box {
  display: grid;
  grid-template-columns: 1fr auto;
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
  .ask-layout {
    grid-template-columns: 1fr;
    grid-template-rows: minmax(0, 1fr) minmax(180px, 32vh);
  }
  .ask-aside {
    order: 1;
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
  .composer .suggest-row.compact { display: none; }
  .bubble-row { gap: 6px; }
  .bubble { min-width: 0; max-width: calc(100% - 42px); padding: 10px; }
  .bubble-text :deep(.md-table-wrap), .bubble-text :deep(.katex-display) { max-width: 100%; overflow-x: auto; }
  .composer { padding: 6px 8px; }
  .composer-box { grid-template-columns: minmax(0, 1fr) auto; gap: 6px; padding: 6px; }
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
