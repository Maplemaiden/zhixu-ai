import { ref } from "vue";
import { api } from "../api";
import { CLASSROOM_CH1_MAP } from "../data/classroomCh1Tts";
import { CLASSROOM_CH2_9_MAP } from "../data/classroomCh2to9Tts";
import { CLASSROOM_PAGE1_BY_CHAPTER, CLASSROOM_PAGE1_MAP } from "../data/classroomPage1Tts";
import { plainForTts } from "../utils/speakPlain";

let unlockAudioEl = null;
let unlockAudioCtx = null;

/** 用户手势里调用，避免答疑云 TTS 被浏览器自动播放拦截后掉到系统音 */
export function unlockMediaPlayback() {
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

function cacheKey(text) {
  return plainForTts(text) || String(text || "").trim();
}

/** 百炼直链原样用；本地 /tts/file 在开发态走 /api 代理。打包进 public 的开场句不走 /api。 */
function resolveAudioUrl(url) {
  const u = String(url || "");
  if (!u) return "";
  if (/^https?:\/\//i.test(u) || u.startsWith("blob:") || u.startsWith("data:")) return u;
  if (u.startsWith("/avatar/") || u.startsWith("/lectures/")) return u;
  const base = import.meta.env.DEV ? "/api" : "";
  return `${base}${u.startsWith("/") ? u : `/${u}`}`;
}

/**
 * 课件各讲第 1 页口播：静态 wav 随前端打包，进课件立刻播，不打云端。
 * 重建：scripts/pregen_tts_classroom_page1.py
 */
export const CLASSROOM_SHARED_OPENINGS = CLASSROOM_PAGE1_MAP;

/** 第一讲全页口播（录屏用）；重建：scripts/pregen_tts_classroom_ch1.py */
export const CLASSROOM_CH1_STATIC = CLASSROOM_CH1_MAP;

/** 第 2～10 讲全页口播；重建：scripts/pregen_tts_classroom_ch2_9.py */
export const CLASSROOM_CH2_9_STATIC = CLASSROOM_CH2_9_MAP;

/** @type {Map<string, string[]>} */
const readyUrls = new Map();
/** @type {Map<string, { promise: Promise<string[] | null>, abort: () => void, kind: "play" | "prefetch" }>} */
const inflightFetches = new Map();
/** @type {Map<string, HTMLAudioElement>} */
const warmAudio = new Map();

function isAbortError(err) {
  const name = err?.name || "";
  const msg = String(err?.message || err || "");
  return name === "AbortError" || /abort|cancel|superseded|tts-cancelled/i.test(msg);
}

/**
 * 取消正在跑的 TTS 合成。keepKeys 里的句子（通常是当前页首句）继续。
 * 课件快速切页时把旧页/预取让出来，先加载当前页。
 */
export function abortBackgroundTts(keepKeys = []) {
  const keep = new Set(
    (Array.isArray(keepKeys) ? keepKeys : [keepKeys]).map((t) => cacheKey(t)).filter(Boolean)
  );
  for (const [key, job] of [...inflightFetches.entries()]) {
    if (keep.has(key)) continue;
    // 先摘掉 map，避免后续 play 复用「已取消 → null」的 promise，导致整页无声
    inflightFetches.delete(key);
    try {
      job.abort();
    } catch {
      /* ignore */
    }
  }
}

let deskMapPromise = null;
let deskMapLoaded = false;

function registerStaticClassroomMap(mapping) {
  for (const [text, src] of Object.entries(mapping || {})) {
    if (!text || !src) continue;
    readyUrls.set(text, [src]);
    // 兼容清洗后的 key，避免静态 wav 对不上后突然改走云端另一条音
    const cleaned = plainForTts(text);
    if (cleaned && cleaned !== text) readyUrls.set(cleaned, [src]);
  }
}

registerStaticClassroomMap(CLASSROOM_SHARED_OPENINGS);
registerStaticClassroomMap(CLASSROOM_CH1_STATIC);
registerStaticClassroomMap(CLASSROOM_CH2_9_STATIC);

function staticClassroomUrl(key, raw = "") {
  if (key && CLASSROOM_PAGE1_MAP[key]) return CLASSROOM_PAGE1_MAP[key];
  if (raw && CLASSROOM_PAGE1_MAP[raw]) return CLASSROOM_PAGE1_MAP[raw];
  if (key && CLASSROOM_CH1_MAP[key]) return CLASSROOM_CH1_MAP[key];
  if (raw && CLASSROOM_CH1_MAP[raw]) return CLASSROOM_CH1_MAP[raw];
  if (key && CLASSROOM_CH2_9_MAP[key]) return CLASSROOM_CH2_9_MAP[key];
  if (raw && CLASSROOM_CH2_9_MAP[raw]) return CLASSROOM_CH2_9_MAP[raw];
  return "";
}

function isStaticClassroomKey(key) {
  if (!key) return false;
  if (staticClassroomUrl(key)) return true;
  const cleaned = plainForTts(key);
  return !!(cleaned && cleaned !== key && staticClassroomUrl(cleaned));
}

function rememberUrls(key, urls) {
  if (!key || !urls?.length) return;
  readyUrls.set(key, urls);
  // 十讲静态口播上千句，只逐出动态句；勿逐出静态课件口播
  if (readyUrls.size > 400) {
    for (const k of readyUrls.keys()) {
      if (isStaticClassroomKey(k)) continue;
      readyUrls.delete(k);
      break;
    }
  }
}

function warmUrl(url) {
  if (!url || warmAudio.has(url)) return warmAudio.get(url) || null;
  try {
    const a = new Audio();
    a.preload = "auto";
    a.src = url;
    warmAudio.set(url, a);
    if (warmAudio.size > 32) {
      const first = warmAudio.keys().next().value;
      warmAudio.delete(first);
    }
    return a;
  } catch {
    return null;
  }
}

function warmUrls(urls) {
  for (const u of urls || []) warmUrl(u);
}

function urlsForLine(text) {
  const raw = String(text || "").trim();
  const key = cacheKey(text);
  if (!key && !raw) return null;
  const local = staticClassroomUrl(key, raw);
  if (local) return [local];
  const hit = readyUrls.get(key) || readyUrls.get(raw);
  return hit?.length ? hit : null;
}

/** 加载学习台 A 范围 plain→/tts/file 映射，播固定稿时跳过逐句 POST */
export function ensureDeskMap() {
  if (deskMapLoaded) return Promise.resolve(true);
  if (deskMapPromise) return deskMapPromise;
  deskMapPromise = api
    .ttsDeskMap()
    .then((data) => {
      const m = data?.map || {};
      let n = 0;
      for (const [text, url] of Object.entries(m)) {
        const key = cacheKey(text);
        const resolved = resolveAudioUrl(url);
        if (!key || !resolved) continue;
        rememberUrls(key, [resolved]);
        n += 1;
      }
      deskMapLoaded = true;
      return n > 0;
    })
    .catch(() => false)
    .finally(() => {
      deskMapPromise = null;
    });
  return deskMapPromise;
}

async function fetchCloudUrls(text, { kind = "prefetch", signal, force = false } = {}) {
  const key = cacheKey(text);
  if (!key) return null;
  const ready = urlsForLine(key);
  if (ready) {
    warmUrls(ready);
    return ready;
  }
  const pending = inflightFetches.get(key);
  // interrupt / force：不复用旧 inflight（可能是已取消的 null）
  if (pending && !force && kind !== "interrupt") {
    return pending.promise;
  }
  if (pending && (force || kind === "interrupt")) {
    inflightFetches.delete(key);
    try {
      pending.abort();
    } catch {
      /* ignore */
    }
  }
  const ac = new AbortController();
  const onOuterAbort = () => {
    try {
      ac.abort();
    } catch {
      /* ignore */
    }
  };
  if (signal) {
    if (signal.aborted) {
      onOuterAbort();
    } else {
      signal.addEventListener("abort", onOuterAbort, { once: true });
    }
  }
  const priority = kind === "interrupt" ? "interrupt" : kind === "play" ? "play" : "prefetch";
  const job = {
    kind,
    abort: onOuterAbort,
    promise: api
      .ttsSpeak(key, { signal: ac.signal, priority })
      .then((res) => {
        const raw = res.audio_urls?.length ? res.audio_urls : res.audio_url ? [res.audio_url] : [];
        const urls = raw.map(resolveAudioUrl).filter(Boolean);
        if (!urls.length) return null;
        rememberUrls(key, urls);
        warmUrls(urls);
        return urls;
      })
      .catch((err) => {
        if (isAbortError(err)) return null;
        return null;
      })
      .finally(() => {
        if (signal) signal.removeEventListener("abort", onOuterAbort);
        if (inflightFetches.get(key) === job) inflightFetches.delete(key);
      }),
  };
  inflightFetches.set(key, job);
  return job.promise;
}

/** 后台预取一句；有静态/内存命中则只预热 Audio */
export function prefetchPlain(text, { allowCloud = true } = {}) {
  const key = cacheKey(text);
  if (!key) return;
  const ready = urlsForLine(key);
  if (ready) {
    warmUrls(ready);
    return;
  }
  if (!allowCloud) return;
  void fetchCloudUrls(key);
}

export function prefetchLines(lines) {
  void ensureDeskMap().then(() => {
    for (const line of lines || []) {
      const t = plainForTts(line) || String(line || "").trim();
      if (t) prefetchPlain(t);
    }
  });
}

/** 下一页按句串行预取；可取消（含正在打的这一句）；不阻塞当前播放 */
export function prefetchLinesSerial(lines, { allowCloud = true } = {}) {
  const list = (lines || []).map((x) => String(x).trim()).filter(Boolean);
  let cancelled = false;
  const ac = new AbortController();
  void (async () => {
    if (allowCloud) await ensureDeskMap();
    for (const line of list) {
      if (cancelled) return;
      if (urlsForLine(line)) {
        warmUrls(urlsForLine(line));
        continue;
      }
      if (!allowCloud) continue;
      await fetchCloudUrls(line, { kind: "prefetch", signal: ac.signal });
    }
  })();
  return () => {
    cancelled = true;
    try {
      ac.abort();
    } catch {
      /* ignore */
    }
  };
}

export function warmClassroomOpenings(chapterId) {
  const lines = (chapterId && CLASSROOM_PAGE1_BY_CHAPTER[chapterId]) || Object.keys(CLASSROOM_PAGE1_MAP);
  for (const line of lines) {
    const src = CLASSROOM_PAGE1_MAP[line];
    if (src) warmUrl(src);
  }
}

/** 口播：desk_map / 内存命中立刻播；播当前句时预热后几句，消句间停顿 */
export function useSpeech() {
  const speaking = ref(false);
  const paused = ref(false);
  const currentLine = ref("");
  const queue = ref([]);
  const index = ref(-1);
  const engine = ref("auto");
  const supported = typeof window !== "undefined" && "speechSynthesis" in window;
  let token = 0;
  /** @type {HTMLAudioElement | null} */
  let audioEl = null;
  /** @type {null | (() => void)} */
  let onDoneCb = null;
  /** 答疑等场景：云 TTS 失败时不要掉到浏览器系统音 */
  let preferCloudOnly = false;
  /** 课件口播：只播静态 wav，缺句跳过，不打百炼 */
  let staticOnly = false;
  /** 本轮 speakLines 的第一句用 interrupt，后续句用 play（不 bump） */
  let needInterrupt = false;
  let localRate = 1;

  function applyRateToAudio(el) {
    if (!el) return;
    try {
      el.playbackRate = localRate;
      el.defaultPlaybackRate = localRate;
    } catch {
      /* ignore */
    }
  }

  function setPlaybackRate(rate) {
    const n = Number(rate);
    localRate = Number.isFinite(n) && n > 0 ? Math.min(2, Math.max(0.5, n)) : 1;
    applyRateToAudio(audioEl);
  }

  function stopAudio() {
    if (!audioEl) return;
    try {
      audioEl.onended = null;
      audioEl.onerror = null;
      audioEl.pause();
      // 预热池里的节点不要 unload，只脱离当前指针
      if (![...warmAudio.values()].includes(audioEl)) {
        audioEl.removeAttribute("src");
        audioEl.load();
      }
    } catch {
      /* ignore */
    }
    audioEl = null;
  }

  function stop(opts = {}) {
    token += 1;
    stopAudio();
    if (supported) window.speechSynthesis.cancel();
    speaking.value = false;
    paused.value = false;
    queue.value = [];
    index.value = -1;
    onDoneCb = null;
    preferCloudOnly = false;
    staticOnly = false;
    needInterrupt = false;
    if (opts.abortTts !== false) abortBackgroundTts(opts.keepTtsKeys || []);
  }

  function pause() {
    if (!speaking.value) return;
    if (audioEl && !audioEl.paused) {
      audioEl.pause();
      paused.value = true;
      return;
    }
    if (supported) {
      window.speechSynthesis.pause();
      paused.value = true;
    }
  }

  function resume() {
    if (audioEl && audioEl.paused) {
      audioEl.play().catch(() => {});
      paused.value = false;
      return;
    }
    if (supported) {
      window.speechSynthesis.resume();
      paused.value = false;
    }
  }

  function prefetchAhead(fromIndex) {
    const list = queue.value;
    // 答疑动态稿：只预取「下一句」，避免和首句抢同一路 TTS
    const depth = preferCloudOnly ? 1 : 4;
    for (let j = fromIndex; j < Math.min(list.length, fromIndex + depth); j += 1) {
      prefetchPlain(list[j], { allowCloud: !staticOnly });
    }
  }

  function speakLines(lines, { autoStart = true, startAt = 0, onDone = null, preferCloud = false, staticOnly: so = false } = {}) {
    // 统一再洗一遍：答疑/解释等入口即使未先清洗，也不念页码备注和 Markdown 表
    const list = (lines || [])
      .map((x) => plainForTts(x) || String(x || "").trim())
      .filter(Boolean);
    const start = Math.max(0, Math.min(Number(startAt) || 0, list.length - 1));
    // 切页后必须全新拉首句，勿 keep 旧 inflight
    stop({ keepTtsKeys: [] });
    unlockMediaPlayback();
    queue.value = list;
    preferCloudOnly = !!preferCloud;
    staticOnly = !!so;
    needInterrupt = true;
    onDoneCb = typeof onDone === "function" ? onDone : null;
    if (!list.length || !autoStart) return;
    const kick = () => {
      playFrom(start);
    };
    // 第 1 页静态命中 / 答疑动态稿：立刻播，不等整表 desk_map
    if (urlsForLine(list[start]) || preferCloudOnly) {
      kick();
      void ensureDeskMap();
      return;
    }
    void ensureDeskMap().then(kick);
  }

  function finishAll() {
    speaking.value = false;
    paused.value = false;
    if (queue.value.length) {
      currentLine.value = queue.value[queue.value.length - 1];
    }
    index.value = -1;
    const cb = onDoneCb;
    onDoneCb = null;
    try {
      cb?.();
    } catch {
      /* ignore */
    }
  }

  function playFrom(i) {
    const my = token;
    if (my !== token) return;
    if (!queue.value.length || i >= queue.value.length) {
      finishAll();
      return;
    }
    index.value = i;
    currentLine.value = queue.value[i];
    speaking.value = true;
    paused.value = false;

    const plain = cacheKey(currentLine.value) || currentLine.value;
    void playOne(plain, i, my);
  }

  async function playOne(plain, i, my) {
    if (my !== token) return;
    const immediate = urlsForLine(plain);
    if (immediate?.length) {
      needInterrupt = false;
      engine.value = "cloud";
      warmUrls(immediate);
      if (my === token) prefetchAhead(i + 1);
      await playUrlQueue(immediate, i, my);
      return;
    }
    if (staticOnly) {
      needInterrupt = false;
      playFrom(i + 1);
      return;
    }
    const kind = needInterrupt ? "interrupt" : "play";
    needInterrupt = false;
    try {
      let urls = await fetchCloudUrls(plain, { kind, force: kind === "interrupt" });
      if (my !== token) return;
      // 被取消/409 时强制再打一次当前句，避免整页静音
      if (!urls?.length && kind === "interrupt") {
        urls = await fetchCloudUrls(plain, { kind: "interrupt", force: true });
        if (my !== token) return;
      }
      if (!urls?.length) throw new Error("无音频地址");
      engine.value = "cloud";
      prefetchAhead(i + 1);
      await playUrlQueue(urls, i, my);
    } catch {
      if (my !== token) return;
      if (preferCloudOnly) {
        // 坚持知知音色：跳过本句，不改用浏览器音
        playFrom(i + 1);
        return;
      }
      engine.value = "browser";
      playBrowser(plain, i, my);
    }
  }

  function playUrlQueue(urls, lineIndex, my) {
    return new Promise((resolve) => {
      let u = 0;
      const next = () => {
        if (my !== token) {
          resolve();
          return;
        }
        if (u >= urls.length) {
          playFrom(lineIndex + 1);
          resolve();
          return;
        }
        stopAudio();
        // 开播云音频前清掉系统朗读，避免两路叠音听起来「像加了什么」
        if (supported) window.speechSynthesis.cancel();
        const src = urls[u];
        const warmed = warmAudio.get(src);
        const el = warmed || new Audio(src);
        audioEl = el;
        el.onended = () => {
          u += 1;
          next();
        };
        const fallbackBrowser = () => {
          if (my !== token) {
            resolve();
            return;
          }
          if (preferCloudOnly) {
            u += 1;
            next();
            return;
          }
          engine.value = "browser";
          playBrowser(cacheKey(currentLine.value) || currentLine.value, lineIndex, my);
          resolve();
        };
        el.onerror = fallbackBrowser;
        // 预热节点可能已播到末尾，重听前复位
        try {
          if (el.ended || el.currentTime > 0.05) el.currentTime = 0;
        } catch {
          /* ignore */
        }
        applyRateToAudio(el);
        const playP = el.play();
        if (playP?.catch) playP.catch(fallbackBrowser);
      };
      next();
    });
  }

  function playBrowser(plain, i, my) {
    if (my !== token) return;
    if (!supported) {
      window.setTimeout(() => {
        if (my === token) playFrom(i + 1);
      }, 1600);
      return;
    }
    const u = new SpeechSynthesisUtterance(plain);
    u.lang = "zh-CN";
    u.rate = localRate;
    const voice = window.speechSynthesis
      .getVoices()
      .find((v) => v.lang === "zh-CN" || v.lang?.toLowerCase().startsWith("zh"));
    if (voice) u.voice = voice;
    u.onend = () => {
      if (my !== token || paused.value) return;
      playFrom(i + 1);
    };
    u.onerror = (e) => {
      if (my !== token) return;
      const reason = e?.error || "";
      if (reason === "interrupted" || reason === "canceled" || reason === "cancelled") return;
      playFrom(i + 1);
    };
    window.speechSynthesis.speak(u);
  }

  function speakText(text, opts = {}) {
    speakLines([text], opts);
  }

  return {
    speaking,
    paused,
    currentLine,
    queue,
    index,
    engine,
    supported,
    stop,
    pause,
    resume,
    speakLines,
    speakText,
    prefetchLines,
    unlockMediaPlayback,
    setPlaybackRate,
  };
}
