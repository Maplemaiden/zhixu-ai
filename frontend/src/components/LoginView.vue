<script setup>
import { nextTick, onMounted, ref, watch } from "vue";
import { api } from "../api";
import { course } from "../data/catalog.js";

const props = defineProps({
  doLogin: { type: Function, required: true },
  doRegister: { type: Function, required: true },
});

/** 返回宣传页 */
const emit = defineEmits(["back"]);

const mode = ref("login");
const username = ref("");
const password = ref("");
const displayName = ref("");
const loading = ref(false);
const error = ref("");
const demoNotice = ref("");
const selectedDemo = ref("");
const showPassword = ref(false);
const usernameEl = ref(null);
const passwordEl = ref(null);
const submitBtnEl = ref(null);
const FALLBACK_DEMOS = [
  { username: "demo", password: "demo123", display_name: "演示学生" },
  { username: "student", password: "student123", display_name: "体验学生" },
];
const demos = ref(FALLBACK_DEMOS);

onMounted(async () => {
  try {
    const data = await api.demoAccounts();
    if (data.accounts?.length) demos.value = data.accounts;
  } catch {
    demos.value = FALLBACK_DEMOS;
  }
});

function fillDemo(acc) {
  username.value = acc.username;
  password.value = acc.password;
  mode.value = "login";
  error.value = "";
  selectedDemo.value = acc.username;
  demoNotice.value = `已填入「${acc.display_name || acc.username}」，点击下方按钮即可登录`;
  nextTick(() => {
    submitBtnEl.value?.focus?.();
  });
}

/** 把后端 Pydantic / JSON 报错翻成可读中文 */
function friendlyError(e, fallback) {
  const raw = String(e?.message || "");
  if (raw.trim().startsWith("[")) {
    try {
      const arr = JSON.parse(raw);
      const map = {
        string_too_short: (f) => (f.includes("username") ? "账号至少 2 个字符" : "密码太短，请至少 6 位"),
        string_too_long: () => "输入内容过长",
        value_error: () => "输入格式不正确",
        missing: () => "请填写必填项",
      };
      const msgs = arr.map((it) => {
        const f = (it.loc || []).join(".");
        const label = f.includes("username") ? "账号" : f.includes("password") ? "密码" : f || "输入项";
        const fn = map[it.type];
        return fn ? fn(f) : `${label}：${it.msg || "格式不正确"}`;
      });
      if (msgs.length) return [...new Set(msgs)].join("；");
    } catch {
      /* 落到下面 */
    }
    return fallback;
  }
  if (/[\u4e00-\u9fa5]/.test(raw)) return raw;
  if (/Invalid|incorrect/i.test(raw)) return "账号或密码不正确";
  return raw || fallback;
}

watch(mode, (nextMode) => {
  error.value = "";
  demoNotice.value = "";
  selectedDemo.value = "";
  if (nextMode === "register") {
    const isDemo = demos.value.some((d) => d.username === username.value.trim());
    if (isDemo) {
      username.value = "";
      password.value = "";
      displayName.value = "";
    }
  }
});

async function submit() {
  error.value = "";
  const u = username.value.trim();
  const p = password.value;
  if (mode.value === "register") {
    if (!u) {
      error.value = "请填写账号";
      usernameEl.value?.focus?.();
      return;
    }
    if (u.length < 2) {
      error.value = "账号至少 2 个字符";
      usernameEl.value?.focus?.();
      return;
    }
    if (!p) {
      error.value = "请填写密码";
      passwordEl.value?.focus?.();
      return;
    }
    if (p.length < 6) {
      error.value = "密码太短，请至少 6 位";
      passwordEl.value?.focus?.();
      return;
    }
  } else {
    if (!u) {
      error.value = "请填写账号";
      usernameEl.value?.focus?.();
      return;
    }
    if (!p) {
      error.value = "请填写密码";
      passwordEl.value?.focus?.();
      return;
    }
  }
  loading.value = true;
  try {
    if (mode.value === "login") {
      await props.doLogin(username.value.trim(), password.value);
    } else {
      await props.doRegister(username.value.trim(), password.value, displayName.value.trim());
    }
  } catch (e) {
    error.value = friendlyError(e, mode.value === "login" ? "登录失败" : "注册失败");
  } finally {
    loading.value = false;
  }
}
</script>

<template>
  <div class="auth">
    <a class="skip" href="#auth-main">跳至主要内容</a>

    <header class="auth-header shell">
      <span class="brand" aria-label="知知">
        <span class="brand-mark" aria-hidden="true"><i /><i /></span>
        <span>知知<small> ZHI ZHI</small></span>
      </span>
      <button class="back" type="button" @click="emit('back')">
        <span aria-hidden="true">←</span> 返回宣传页
      </button>
    </header>

    <main id="auth-main" class="auth-main shell">
      <div class="auth-card">
        <div class="auth-heading">
          <p class="section-kicker">ZHI ZHI / 学习空间</p>
          <h1 id="auth-title">{{ mode === "login" ? "欢迎回来" : "创建账号" }}</h1>
          <p>{{ mode === "login" ? "登录后，从上次学到的地方继续。" : "注册后即可保存进度、错题与星标。" }}</p>
        </div>

        <div class="tabs" role="tablist" aria-label="登录或注册">
          <button
            type="button"
            role="tab"
            :class="{ active: mode === 'login' }"
            :aria-selected="mode === 'login'"
            @click="mode = 'login'"
          >
            登录
          </button>
          <button
            type="button"
            role="tab"
            :class="{ active: mode === 'register' }"
            :aria-selected="mode === 'register'"
            @click="mode = 'register'"
          >
            注册
          </button>
        </div>

        <form id="login-form" aria-labelledby="auth-title" novalidate @submit.prevent="submit">
          <div class="field">
            <label for="username">账号</label>
            <input
              id="username"
              ref="usernameEl"
              v-model="username"
              autocomplete="username"
              autocapitalize="none"
              spellcheck="false"
              placeholder="请输入账号"
              @input="error = ''; demoNotice = ''; selectedDemo = ''"
            />
          </div>

          <div v-if="mode === 'register'" class="field">
            <label for="displayName">显示名<span class="optional">可选</span></label>
            <input id="displayName" v-model="displayName" placeholder="如：王同学" @input="error = ''" />
          </div>

          <div class="field">
            <label for="password">密码</label>
            <div class="password-wrap">
              <input
                id="password"
                ref="passwordEl"
                v-model="password"
                :type="showPassword ? 'text' : 'password'"
                :autocomplete="mode === 'login' ? 'current-password' : 'new-password'"
                placeholder="请输入密码"
                @input="error = ''; demoNotice = ''"
              />
              <button
                type="button"
                :aria-label="showPassword ? '隐藏密码' : '显示密码'"
                @click="showPassword = !showPassword"
              >
                {{ showPassword ? "隐藏" : "显示" }}
              </button>
            </div>
          </div>

          <p v-if="error" class="error form-error" role="alert">{{ error }}</p>
          <p v-else-if="demoNotice" class="demo-notice" role="status">{{ demoNotice }}</p>

          <button ref="submitBtnEl" class="submit" type="submit" :disabled="loading">
            {{ loading ? "请稍候…" : mode === "login" ? "登录" : "注册并进入" }}
            <span aria-hidden="true">↗</span>
          </button>
        </form>

        <aside class="demo" aria-label="演示账号">
          <div class="demo-head">
            <strong>试用演示账号</strong>
            <p>点一下即可填入，仅供预览。</p>
          </div>
          <div class="demo-row">
            <button
              v-for="acc in demos"
              :key="acc.username"
              type="button"
              class="demo-chip"
              :class="{ active: selectedDemo === acc.username }"
              @click="fillDemo(acc)"
            >
              <b>{{ acc.display_name || acc.username }}</b>
              <small>{{ acc.username }}</small>
            </button>
          </div>
        </aside>

        <p class="preview-note">演示预览 · 账号数据保存在本地服务</p>
      </div>
    </main>

    <footer class="auth-footer shell">知知 · 决策理论与方法学习空间</footer>
  </div>
</template>

<style scoped>
.auth {
  --ink: #20243a;
  --light: #f5f6fa;
  --sans-mono: ui-monospace, Consolas, monospace;
  min-height: 100svh;
  display: flex;
  flex-direction: column;
  color: var(--ink);
  background:
    radial-gradient(ellipse at 50% 8%, #f0f2ff, transparent 52%),
    var(--light);
  font-family: system-ui, -apple-system, BlinkMacSystemFont, "Microsoft YaHei", sans-serif;
}
.shell {
  width: min(1180px, calc(100% - 96px));
  margin-inline: auto;
}
.skip {
  position: absolute;
  left: -9999px;
  top: 0;
  padding: 10px 14px;
  background: #6658df;
  color: #fff;
  border-radius: 0 0 8px 0;
  z-index: 10;
}
.skip:focus {
  left: 0;
}
.auth a:focus-visible,
.auth button:focus-visible,
.auth input:focus-visible {
  outline: 3px solid #6658df;
  outline-offset: 2px;
}
.auth-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  min-height: 82px;
  border-bottom: 1px solid #e4e6f2;
}
.brand {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  font-weight: 800;
  letter-spacing: -0.02em;
}
.brand small {
  font-size: 10px;
  font-weight: 650;
  letter-spacing: 0.14em;
  color: #6b7290;
}
.brand-mark {
  display: inline-grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 3px;
  width: 34px;
  height: 34px;
  padding: 7px;
  border-radius: 10px;
  background: #6658df;
}
.brand-mark i {
  display: block;
  border-radius: 2px;
  background: #b9a8ff;
}
.back {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  min-height: 44px;
  padding: 0 16px;
  border: 1px solid #d8d2f5;
  border-radius: 10px;
  background: #f5f3ff;
  color: #5448b8;
  font-size: 14px;
  font-weight: 680;
  cursor: pointer;
}
.back:hover {
  background: #ece7ff;
}
.auth-main {
  display: grid;
  justify-items: center;
  align-content: center;
  flex: 1;
  padding-block: 42px;
}
.auth-card {
  width: min(100%, 460px);
  padding: clamp(22px, 5vw, 40px);
  background: #fff;
  border: 1px solid #e6e7f2;
  border-radius: 22px;
  box-shadow: 0 18px 46px #2a205c10;
}
.auth-heading {
  margin-bottom: 22px;
}
.section-kicker {
  margin: 0;
  font-family: var(--sans-mono);
  font-size: 11px;
  font-weight: 730;
  letter-spacing: 0.13em;
  color: #5b4fc4;
}
.auth h1 {
  margin: 9px 0 6px;
  font-size: clamp(26px, 5vw, 36px);
  letter-spacing: -0.045em;
}
.auth-heading > p:last-child {
  font-size: 14px;
  line-height: 1.7;
  color: #5f6781;
  margin: 0;
}
.tabs {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 4px;
  margin-bottom: 20px;
  padding: 4px;
  border-radius: 12px;
  background: #eceef6;
}
.tabs button {
  min-height: 42px;
  border: 0;
  border-radius: 9px;
  background: transparent;
  color: #565d7a;
  font-size: 14px;
  font-weight: 650;
  cursor: pointer;
}
.tabs button.active {
  background: #fff;
  color: var(--ink);
  box-shadow: 0 1px 4px rgba(24, 39, 31, 0.09);
}
.field {
  margin-bottom: 15px;
}
.field label {
  display: block;
  margin-bottom: 7px;
  font-size: 14px;
  font-weight: 690;
}
.optional {
  margin-left: 6px;
  font-size: 11px;
  font-weight: 600;
  color: #7b8b80;
}
.field input {
  width: 100%;
  min-width: 0;
  min-height: 49px;
  padding: 10px 13px;
  border: 1px solid #dfe1ee;
  border-radius: 9px;
  background: #fbfbff;
  color: var(--ink);
  font-size: 16px;
  font-family: inherit;
}
.field input::placeholder {
  color: #6b7290;
  font-size: 14px;
}
.password-wrap {
  position: relative;
}
.password-wrap input {
  padding-right: 65px;
}
.password-wrap button {
  position: absolute;
  right: 3px;
  top: 50%;
  transform: translateY(-50%);
  min-width: 49px;
  min-height: 44px;
  border: 0;
  border-radius: 7px;
  background: none;
  color: #5448b8;
  font-size: 13px;
  font-weight: 670;
  cursor: pointer;
}
.password-wrap button:hover {
  background: #efeaff;
}
.error {
  margin-top: 6px;
  color: #b3261e;
  font-size: 13px;
  line-height: 1.55;
}
.form-error {
  margin: 0 0 12px;
  padding: 9px 12px;
  border-radius: 8px;
  background: #fdf0ef;
}
.demo-notice {
  margin: 0 0 12px;
  padding: 9px 12px;
  border-radius: 8px;
  background: #eef0ff;
  color: #4a3fb0;
  font-size: 13px;
}
.submit {
  width: 100%;
  min-height: 49px;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  padding: 8px 14px;
  border: 0;
  border-radius: 9px;
  background: #6658df;
  color: #fff;
  font-size: 15px;
  font-weight: 720;
  cursor: pointer;
}
.submit:hover:not(:disabled) {
  background: #5246c4;
}
.submit:disabled {
  opacity: 0.62;
  cursor: not-allowed;
}
.demo {
  margin-top: 22px;
  padding: 12px 13px;
  border: 1px solid #e2ddfa;
  border-radius: 11px;
  background: #f5f3ff;
}
.demo-head strong {
  font-size: 13px;
}
.demo-head p {
  margin: 3px 0 0;
  color: #5f6781;
  font-size: 12px;
  line-height: 1.5;
}
.demo-row {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
  margin-top: 10px;
}
.demo-chip {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 2px;
  min-height: 48px;
  padding: 8px 10px;
  border: 1px solid #d8d2f5;
  border-radius: 8px;
  background: #fff;
  color: var(--ink);
  text-align: left;
  cursor: pointer;
}
.demo-chip b {
  font-size: 13px;
  font-weight: 700;
}
.demo-chip small {
  color: #565d7a;
  font-size: 11px;
}
.demo-chip:hover {
  background: #efeaff;
}
.demo-chip.active {
  border-color: #6658df;
  box-shadow: 0 0 0 2px rgba(55, 116, 90, 0.12);
}
.preview-note,
.auth-footer {
  text-align: center;
  font-size: 12px;
  color: #5f6781;
}
.preview-note {
  margin: 15px 0 0;
}
.auth-footer {
  padding-block: 15px 23px;
  border-top: 1px solid #e4e6f2;
}

@media (max-width: 940px) {
  .shell {
    width: calc(100% - 64px);
  }
}
@media (max-width: 720px) {
  .shell {
    width: calc(100% - 40px);
  }
  .auth-header {
    min-height: 68px;
  }
  .auth-main {
    padding-block: 28px;
  }
  .auth-card {
    border-radius: 17px;
  }
  .auth-footer {
    padding-block: 13px;
  }
}
@media (max-width: 350px) {
  .shell {
    width: calc(100% - 28px);
  }
  .brand small {
    display: none;
  }
  .auth-card {
    padding: 18px;
  }
}
</style>
