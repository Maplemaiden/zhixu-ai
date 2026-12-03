import { computed, ref, watch } from "vue";

const BASE_KEY = "zhixu_ask_sessions_v1";
const MAX_SESSIONS = 40;

function storageKey(uid) {
  return uid ? `${BASE_KEY}:${uid}` : `${BASE_KEY}:guest`;
}

function makeId() {
  return `ask_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 8)}`;
}

function titleFromMessages(messages) {
  const firstUser = (messages || []).find(
    (m) => m.role === "user" && (String(m.text || "").trim() || m.image || m.hadImage)
  );
  if (!firstUser) return "新对话";
  const raw = String(firstUser?.text || "").replace(/\s+/g, " ").trim();
  if (!raw) return firstUser.image || firstUser.hadImage ? "图片提问" : "新对话";
  const prefix = firstUser.image || firstUser.hadImage ? "图·" : "";
  const body = raw.length > 26 ? `${raw.slice(0, 26)}…` : raw;
  return `${prefix}${body}`;
}

function loadRaw(uid) {
  try {
    const parsed = JSON.parse(localStorage.getItem(storageKey(uid)) || "[]");
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function saveRaw(uid, sessions) {
  try {
    localStorage.setItem(storageKey(uid), JSON.stringify(sessions.slice(0, MAX_SESSIONS)));
  } catch {
    /* ignore quota */
  }
}

/** 答疑空间会话列表：按登录用户隔离，落在 localStorage */
export function useAskSessions(userIdRef) {
  const sessions = ref([]);
  const activeId = ref("");
  const historyOpen = ref(false);

  function hydrate() {
    const uid = userIdRef?.value || "";
    const list = loadRaw(uid)
      .filter((s) => s && s.id && Array.isArray(s.messages))
      .map((s) => ({
        id: String(s.id),
        title: String(s.title || "对话"),
        updatedAt: Number(s.updatedAt) || 0,
        messages: s.messages,
      }))
      .sort((a, b) => b.updatedAt - a.updatedAt);
    sessions.value = list;
    if (!activeId.value && list.length) activeId.value = list[0].id;
  }

  function persist() {
    saveRaw(userIdRef?.value || "", sessions.value);
  }

  watch(
    () => userIdRef?.value,
    () => {
      activeId.value = "";
      hydrate();
    },
    { immediate: true }
  );

  const orderedSessions = computed(() =>
    [...sessions.value].sort((a, b) => b.updatedAt - a.updatedAt)
  );

  function ensureActive() {
    if (activeId.value) return activeId.value;
    const id = makeId();
    sessions.value = [
      { id, title: "新对话", updatedAt: Date.now(), messages: [] },
      ...sessions.value,
    ];
    activeId.value = id;
    persist();
    return id;
  }

  function getActiveMessages() {
    const id = activeId.value;
    const hit = sessions.value.find((s) => s.id === id);
    return hit ? hit.messages : [];
  }

  function upsertActive(messages) {
    const id = ensureActive();
    const nextMessages = Array.isArray(messages) ? messages : [];
    const title = titleFromMessages(nextMessages);
    const updatedAt = Date.now();
    const idx = sessions.value.findIndex((s) => s.id === id);
    const row = { id, title, updatedAt, messages: nextMessages };
    if (idx >= 0) {
      const copy = sessions.value.slice();
      copy[idx] = row;
      sessions.value = copy;
    } else {
      sessions.value = [row, ...sessions.value];
    }
    // 空会话不占历史名额（仍可作为当前草稿）
    if (!nextMessages.length) {
      sessions.value = sessions.value.filter((s) => s.id === id || s.messages.length);
    }
    sessions.value = sessions.value
      .sort((a, b) => b.updatedAt - a.updatedAt)
      .slice(0, MAX_SESSIONS);
    persist();
  }

  function startNew() {
    const id = makeId();
    sessions.value = [
      { id, title: "新对话", updatedAt: Date.now(), messages: [] },
      ...sessions.value.filter((s) => s.messages.length),
    ].slice(0, MAX_SESSIONS);
    activeId.value = id;
    persist();
    return id;
  }

  function openSession(id) {
    const hit = sessions.value.find((s) => s.id === id);
    if (!hit) return null;
    activeId.value = id;
    return hit.messages.slice();
  }

  function removeSession(id) {
    sessions.value = sessions.value.filter((s) => s.id !== id);
    if (activeId.value === id) {
      activeId.value = sessions.value[0]?.id || "";
      if (!activeId.value) startNew();
    }
    persist();
    return getActiveMessages().slice();
  }

  function clearAll() {
    sessions.value = [];
    activeId.value = "";
    persist();
    return startNew();
  }

  return {
    sessions: orderedSessions,
    activeId,
    historyOpen,
    hydrate,
    ensureActive,
    getActiveMessages,
    upsertActive,
    startNew,
    openSession,
    removeSession,
    clearAll,
  };
}
