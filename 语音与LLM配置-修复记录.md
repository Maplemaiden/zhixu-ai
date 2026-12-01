# 语音与 LLM 配置 · 修复记录

> 反馈：移动端知知没有声音、本地解答似乎无效
> 时间：2026-12-01

---

## 一、LLM 配置在哪

**位置**：项目根目录的 `.env`

```
E:\Gemini\知知\.env
```

**要填的那一行**：

```ini
DEEPSEEK_API_KEY=sk-你的密钥
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-chat
```

**模板**在同目录 `.env.example`，复制改名即可。

> `.env` 已在 `.gitignore` 中，不会被提交。
> 密钥只在后端读取，前端代码不接触。

### 改完必须重启后端

```bash
cd "E:\Gemini\知知\backend"
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8001
```

`pydantic-settings` 只在进程启动时读一次 `.env`，热改无效。

### 怎么确认生效

访问 `http://127.0.0.1:8001/health`，看 `llm_configured`：

```json
{"ok":true, "llm_configured": true, ...}
```

`false` = 没读到 key。

---

## 二、为什么之前「本地解答无效」

`.env` 里其实**一直有 key**（末尾 `a7f6`），但之前启动后端时用了
`DEEPSEEK_API_KEY=` **显式置空**环境变量，把 `.env` 的值覆盖了 —— 所以进程里
`llm_configured` 一直是 `false`，答疑走的是「【本地降级】未配置 DEEPSEEK_API_KEY」的兜底文案。

**已修复**：不带空值重启后端，现在

| 检查 | 结果 |
|---|---|
| `/health` 的 `llm_configured` | **true** |
| 实测提问「期望值准则的前提是什么？」 | HTTP **200**，返回 **603 字** |
| 是否降级文案 | **否** |

返回内容示例（截断）：

> 期望值准则的前提，按课程资料可归纳为两点：
> **1. 属于风险型决策，即自然状态的概率已知** … 并要求同时满足五个条件：目标、多方案、多自然状态、可计算损益值、已知…

---

## 三、移动端没有声音：找到一个真问题并修复

### 根因

`composables/useSpeech.js` 的 `speakLines()` 里有这样一段：

```js
startTimer = setTimeout(() => { ... playFrom(0); }, 80);
```

延迟 80ms 是为了避开 Chrome「同一句读两遍」的问题。
但**移动端浏览器（尤其 iOS Safari）要求首次 `speechSynthesis.speak()` 必须发生在用户点击的同步调用栈里**，
`setTimeout` 一延迟就脱离了手势上下文，播放被静默阻止 —— 状态看起来在播，实际没有声音。

### 修复

在点击的同步栈内先播一个**静音 utterance** 解锁，再走原来的延迟逻辑：

```js
let gestureUnlocked = false;
function unlockWithGesture() {
  if (!supported || gestureUnlocked) return;
  const u = new SpeechSynthesisUtterance(" ");
  u.volume = 0;
  window.speechSynthesis.speak(u);   // 手势内同步触发
  window.speechSynthesis.cancel();
  gestureUnlocked = true;
}

function speakLines(lines, { autoStart = true } = {}) {
  unlockWithGesture();   // ← 必须在点击的同步栈里
  stop();
  ...
}
```

顺带两处加固：

- **voices 预热**：监听 `voiceschanged` 再取一次，避免首句挑不到中文发音
- **选音兜底**：优先 `zh-CN`，其次任意 `zh`；取不到时靠 `u.lang = "zh-CN"` 由系统兜底

### 复测（移动端模拟，真实触摸点击）

| 视口 | 点「听讲」后 | 可用语音 | 中文语音 | 报错 |
|---|---|---|---|---|
| 390×844 | `speaking: true` | 7 个 | **3 个** | 0 |
| 360×800 | `speaking: true` | 7 个 | **3 个** | 0 |

---

## 四、如果真机仍然没声音

代码层的时序问题已修，真机若仍无声，按顺序排查：

1. **iPhone 侧边静音开关** —— iOS 的「静音」会静音 TTS，需拨到响铃档
2. **媒体音量** —— 音量键调的是媒体音量，不是铃声音量
3. **首次必须点一下** —— 浏览器策略要求用户手势；直接刷新后自动播会被拦
4. **iOS Safari 的 TTS 限制** —— 部分 iOS 版本对连续长文本会中断，可点「暂停」再「继续」
5. **检查是否显示「仅字幕模式」** —— 说明浏览器不支持 `speechSynthesis`（极少见）

---

## 五、改动文件

| 文件 | 改动 |
|---|---|
| `frontend/src/composables/useSpeech.js` | 手势解锁、voices 预热、中文选音兜底 |
| `E:\Gemini\知知\.env` | **未改**（key 本来就在，只是启动时被覆盖） |

前端已重新构建；后端已用真实 `.env` 重启。

---

## 六、第二轮修复：首次播放改为同步（关键）

### 第一版修复为什么不够

第一版在 `speakLines()` 里先 `speak(静音)` 解锁，然后**立刻 `cancel()`**，
接着 `stop()` 又 `cancel()` 一次 —— 等于**刚解开就把锁重新关上**，
而且真正的第一句仍然走 `setTimeout(80ms)`，依旧在手势之外。

### 现在的做法

```js
function speakLines(lines, { autoStart = true } = {}) {
  const firstGesture = !gestureUnlocked;   // 是不是用户第一次点
  unlockWithGesture();                     // 手势内播一条静音（不再 cancel）
  stop();
  ...
  if (firstGesture) {
    playFrom(0);                           // ← 首次直接同步播真实内容
    return;
  }
  startTimer = setTimeout(() => { ... }, 80);  // 后续才用延迟防双读
}
```

要点：
1. **首次走同步**，确保 `speak()` 落在用户点击的调用栈里
2. 解锁用的静音 utterance **不 cancel**，让它自己结束
3. 后续播放仍保留 80ms 延迟（避开 Chrome 重复朗读）

### 界面加了自查入口

手机端知知面板现在多一行：

```
语音可用 · 3 个中文发音            [试听]
```

三种状态：
- `语音可用 · N 个中文发音` —— 正常
- `语音可用，但未发现中文发音（共 N 个）` —— 有 TTS 但缺中文音色
- `此浏览器不支持语音朗读，只能看字幕` —— 浏览器不支持

点「试听」会播「语音正常，可以开始听讲了。」并显示结果：
`正在播放…` / `已播完` / `播放失败：xxx`

**这样不用猜**：没声音时先点试听，就能分清是
「浏览器不支持」「缺中文音色」还是「播放被静音/音量挡住」。

### 复测（390×844，真实触摸）

| 动作 | 结果 |
|---|---|
| 打开知知面板 | 显示「语音可用 · 3 个中文发音」+ 试听按钮 |
| 点「试听」 | `speechSynthesis.speaking = true`，提示「正在播放…」 |
| 点「听讲」 | `speaking: true`，`paused: false` |
| pageerror | 0 |

---

## 七、第三轮：暂停 / 停止没反应

### 根因

`useSpeech.js` 原来的实现直接调用浏览器的 `speechSynthesis.pause()`：

```js
function pause() {
  if (!supported || !speaking.value) return;
  window.speechSynthesis.pause();   // ← 移动端经常不生效
  paused.value = true;
}
```

问题在于：**移动端（Android Chrome、iOS Safari）的 `speechSynthesis.pause()` 长期不可靠**。
按下后界面把 `paused` 置为 true、按钮变成「继续听讲」，但**声音仍在播** ——
用户看到的就是"按钮点了没反应"。

### 修复：用 cancel 实现暂停

```js
function pause() {
  if (!supported || !speaking.value) return;
  pauseAt = index.value;            // 记住停在第几句
  paused.value = true;
  window.speechSynthesis.cancel();  // 直接掐断，移动端最可靠
}

function resume() {
  const at = pauseAt >= 0 ? pauseAt : 0;
  pauseAt = -1;
  paused.value = false;
  playFrom(at);                     // 从这一句重播
}
```

同时给 `stop()` 加了一层兜底：先 `resume()` 再 `cancel()`，
因为部分移动浏览器在 paused 状态下 `cancel()` 会失效。

### 语义变化（需要知情）

**暂停后再继续，会从当前这一句的开头重播**，不保留句内进度。
这是移动端换取「按了真的会停」的代价；桌面上原来那种句内续播在手机上本来就不可靠。

### 复测（390×844，真实触摸）

| 操作 | `speechSynthesis.speaking` | 面板按钮 |
|---|---|---|
| 初始 | `false` | 听讲 |
| 点「听讲」 | **`true`** | 暂停听讲、停止 |
| 点「暂停听讲」 | **`false`**（真的停了） | 继续听讲、停止 |
| 点「继续听讲」 | **`true`** | 暂停听讲、停止 |
| 点「停止」 | **`false`** | 只剩「听讲」 |

`pageerror = 0`。

> 注意：暂停后 `speaking` 为 `false` 是预期行为 —— 因为暂停是靠 cancel 实现的，
> 是否"已暂停"由组件自己的 `paused` 状态表达，界面据此显示「继续听讲」。

---

## 八、第四轮：播放后停不下来 + 声音很慢

### 症状

- 播放后点「暂停 / 停止」没反应
- 语速**很慢很慢**

### 判断：这是浏览器 TTS 的队列问题

两个症状同时出现，指向同一件事：**队列里堆了太多句，`cancel()` 清不干净**。

1. 每点一次「听讲」，`speakLines()` 会把整段拆成多句依次 `speak()` 排队
2. iOS Safari / 部分 Android 的 `cancel()` **只取消当前句**，后面的仍在队列里
3. 结果：点了停止，声音还在继续（"停不下来"）；多句叠着排队（"很慢"）
4. 部分机型的 `u.rate = 1` 本身就偏慢

**所以：是的，和浏览器关系很大。** 各家 TTS 实现差异明显，尤其 iOS。

### 三处修复

**1. 强力清空队列 `hardCancel()`**

```js
function hardCancel() {
  const synth = window.speechSynthesis;
  synth.resume?.();     // paused 状态下 cancel 会失效，先 resume
  synth.cancel();
  setTimeout(() => { try { synth.cancel(); } catch {} }, 60);  // 隔一帧再清一次
}
```

`stop()` 和 `pause()` 都改用它。

**2. 语速可调，默认调快到 1.15**

- 默认 `rate = 1.15`（浏览器 1 在手机上偏慢）
- 面板里给 **0.9x / 1.15x / 1.4x / 1.7x** 四档，点一下立即按新语速重播当前句
- 选择存 `localStorage`（键 `zhixu_speech_rate_v1`），下次进来保持

**3. 顺手修了一个漏传**

`App.vue` 里 `useSpeech()` 的解构漏了 `rate, setRate`，
导致语速按钮点了没反应、也不写 localStorage —— 已补上。

### 面板现在长这样

```
语音可用 · 3 个中文发音            [试听]
语速  [0.9x] [1.15x] [1.4x] [1.7x]
▸ 语音诊断（没声音时打开看这里）
    环境: iOS Safari
    speechSynthesis: 支持
    发音总数: 7，其中中文: 3
    上次试听: 已播完
    speaking: false，pending: false，paused: false
```

### 复测（390×844）

| 项 | 结果 |
|---|---|
| 语速默认 | 1.15x 高亮 |
| 点 1.7x | 高亮切到 1.7x，`localStorage = "1.7"` |
| 诊断文本 | 环境 / 支持 / 发音数 / 试听结果 / 实时状态 全部正常输出 |
| 暂停后 1.2s | `speechSynthesis.speaking = false`（真的停住） |
| 停止后 1.2s | `speaking = false` |
| pageerror | 0 |

### 如果手机上调到 1.7x 还是很慢

说明该机型的语音引擎不支持 `rate` 加速（少数安卓 ROM 会忽略这个参数）。
这种情况只能换语音引擎（系统设置 → 无障碍 → 文字转语音 → 换一个 TTS 引擎），
或改用「看字幕」——面板里的字幕区是完整同步的。
