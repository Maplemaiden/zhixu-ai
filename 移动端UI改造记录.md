# 移动端 UI 改造记录

> 项目：知知（决策理论数字人助教）
> workspace：`E:\Gemini\知知`
> 起始：2026-12-01
> 范围：12 项，其中 2 项同时影响电脑端（1.2 / 1.3），其余为 ≤720px 手机专属

## 进度总览

| # | 页面 | 改动 | 范围 | 状态 |
|---|---|---|---|---|
| 1.1 | 登录 | 深色营销区保持原样 | — | 不动 |
| 1.2 | 登录 | 01/02/03 数字居中 | 两端 | ✅ 完成 |
| 1.3 | 登录 | 登录内容改独立白卡 | 两端 | ✅ 完成 |
| 1.4 | 登录 | 演示账号横排两列 | 手机 | ✅ 完成 |
| 2.1 | 首页 | 两按钮整行居中 | 手机 | ✅ 完成 |
| 2.2 | 首页 | 预设问题竖排 | 手机 | ✅ 完成 |
| 3.1 | 答疑 | 标题居中、操作收进菜单 | 手机 | ✅ 完成 |
| 3.2 | 答疑 | 预设问题竖排 | 手机 | ✅ 完成 |
| 3.3 | 答疑 | 发送按钮对齐 | 手机 | ✅ 完成 |
| 3.4 | 答疑 | 口播入口进气泡（方案 A） | 两端 | ✅ 完成 |
| 4.1 | 记录 | 三个标签等分不滚动 | 手机 | ✅ 完成 |
| 4.2 | 记录 | 讲次卡改列表行 | 手机 | ✅ 完成 |

---

## 第 1 批 · 登录页（已完成）

### 1.2 数字居中

**问题**：`01/02/03` 贴在 32×32 方块左上角。

**根因**：`.pt-icon` 用的 `display:grid; place-items:center` 被**特异性更高**的
`.story-points span { display:block; font-size:12px; }` 覆盖（0,1,1 > 0,1,0），
所以退回块级布局、字号也被改大，文字自然贴在左上。

**修复**：
```css
.story-points .pt-icon {      /* 提高特异性压过 .story-points span */
  display: flex;
  align-items: center;
  justify-content: center;
  line-height: 1;
  margin-top: 0;              /* 抵消 .story-points span 的 margin-top: 3px */
}
```

**实测（1440 与 390 一致）**：文字到方块四边距离
`左 10 / 右 10`、`上 8.5 / 下 8.5` —— 完全居中。

### 1.3 登录内容改独立白卡

**问题**：`.login-card` 只有 `width: min(400px, 100%)`，没有背景/圆角/内边距，
白色表单直接铺在页面背景上，与左侧深色区黏连。

**修复**：
```css
.login-card {
  background: #fff;
  border: 1px solid #e9eaf4;
  border-radius: 20px;
  box-shadow: 0 12px 34px rgba(32, 36, 58, 0.07);
  padding: 26px 24px 22px;
}
```
手机端：`padding: 20px 18px 16px`、`border-radius: 18px`、面板左右留 16px。

**实测**：1440 下卡片 `400×534`，白色 `rgb(255,255,255)`、圆角 20px、阴影生效；
390 下 `358×514`、圆角 18px，左右各距边 16px。

### 1.4 演示账号横排

**修复**：`@media (max-width: 520px)` 里把 `.demo-row` 由单列改回两列，
并把卡片内边距收到 8px 10px。

**实测**：390 下两张卡同一行（Y 均为 958），各宽 157px。

### 验证

| 项 | 1440×900 | 390×844 |
|---|---|---|
| 数字四边偏差 | 10/10、8.5/8.5 | 同左 |
| 登录卡片 | 400×534，白卡+圆角+阴影 | 358×514，圆角 18px |
| 演示账号同一行 | True（各 171px） | True（各 157px） |
| 横向溢出 | 0 | 0 |
| pageerror | 0 | 0 |

截图：`login-fix-1440.png`、`login-fix-390.png`

---

## 第 2 批 · 首页（已完成）

### 2.1 两个按钮整行居中

**问题**：390px 下两个按钮都只有 **165px** 宽，左对齐、宽窄不一。

**根因**：`.hero-copy` 是 `flex + align-items: flex-start`，
`.hero-buttons` 作为 flex item 被收缩到内容宽度；另外早前补丁把
`.hero-buttons` 的 `display:grid` 覆盖成了 `flex`。

**修复**：
```css
.hero.hero-compact .hero-copy { align-items: stretch; }
.hero-buttons, .hero.hero-compact .hero-buttons {
  display: flex; flex-direction: column; align-items: stretch;
  width: 100%; gap: 10px;
}
.hero-buttons > .btn, .hero-continue, .hero-continue .btn { width: 100%; }
.hero-continue { order: -1; }              /* 「继续学习」在上 */
.hero-continue-from { order: 1; text-align: center; }  /* 小字移到按钮下方居中 */
```

**实测**：390 下两个按钮各 **328px**、高 44px、宽度差 **0**；
「继续学习」y=179 在上，「查看全部课程」y=256 在下；
360 下各 298px，同样等宽。

### 2.2 预设问题竖排

**问题**：芯片 flex 换行，2-3 个一行，最后一行只剩一个居中，下方留大片空白。

**修复**：
```css
.home-ask-presets { display: grid; grid-template-columns: minmax(0,1fr); gap: 8px; width: 100%; }
.home-ask-presets .chip {
  width: 100%; min-height: 44px; display: flex;
  align-items: center; justify-content: space-between;
  border-radius: 12px; padding: 10px 14px; text-align: left; font-size: 14px;
}
.home-ask-presets .chip::after { content: "›"; color: #9aa0bb; }
```

**实测**：390 下 3 个 chip 各 **362×44**，垂直排列 y=497/549/601，宽度差 **0**；
360 下各 332×44。右侧带 `›` 箭头。

### 桌面未受影响

1440×900 实测：按钮仍为 74px / 88px 横排（`display:flex`、容器 `flex`），
chip 仍为 182/134/136 横排 —— 媒体查询未触及桌面。

| 项 | 390 | 360 | 1440 |
|---|---|---|---|
| 按钮宽 | 328 / 328 | 298 / 298 | 74 / 88（原样） |
| 按钮等高 | 44 | 44 | 34 |
| chip 每行一个 | 是 | 是 | 否（原样横排） |
| 横向溢出 | 0 | 0 | 0 |
| pageerror | 0 | 0 | 0 |

截图：`home-fix-390.png`、`home-fix-360.png`、`home-fix-1440.png`

---

## 第 3 批 · 记录页（已完成）

### 4.1 三个标签等分不滚动

**问题**：`.tabs` 是 flex + 手机端 `overflow-x:auto`，「我的标注 (0)」的「0」被切掉。

**修复**：
```css
.review-main .tabs { display: grid; grid-template-columns: repeat(3, minmax(0,1fr)); overflow: visible; }
.review-main .tab { flex: none; min-width: 0; padding: 10px 4px; font-size: 12px;
                    text-align: center; white-space: normal; word-break: keep-all; }
```

**实测**：390 下三标签各 **99px**，`scrollWidth 308 = clientWidth 308`（无滚动），
三个都在视口内；360 下各 89px。

### 4.2 讲次卡改列表行

**问题**：`.concept-box` 高约 180px，只有标题 + 下方「进入」，一屏只能看两三讲。

**修复**：模板加 `.cb-main`（标题 + 副信息）与 `.cb-go`（按钮），手机端改 flex 行。
副信息由新函数 `reviewSubLabel(topicId)` 生成：`上次学到 · 环节 · 进度%`，
无记录时显示「还没开始 · 从讲解进入」。

**实测**：390 下每行高 **67px**（原约 180px），左侧标题 x=59/w=117、
右侧「进入」x=276/w=58，**同一行**；390 视口可显示 7-8 讲。
副信息实测「还没开始 · 从讲解进入」。

### 桌面保持原样

1440 下 tabs 仍为 flex（宽 110/119/119），讲次行高 123px、按钮仍在标题下方 —— 未被影响。

| 项 | 390 | 360 | 1440 |
|---|---|---|---|
| tabs 布局 | grid 三等分 99px | grid 89px | flex（原样） |
| tabs 滚动 | 无 | 无 | 无 |
| 讲次行高 | 67px | 67px | 123px（原样） |
| 横向溢出 | 0 | 0 | 0 |

截图：`review-fix-390.png`、`review-fix-360.png`、`review-fix-1440.png`

---

## 第 4 批 · 答疑页（已完成）

### 3.1 标题居中 + 「⋯」菜单

**修复**：手机端 `.ask-chat-head` 改 `flex-direction: column; align-items: center`，
原「清空 / 回首页」两个链接隐藏（`.ask-chat-links { display:none }`），
新增 `<details class="ask-more">`，摘要为「⋯」，展开后是「清空对话 / 回首页」。
桌面继续用原来的两个链接，`details` 隐藏。

**实测**：390/360 标题中心偏差 **0px**；`⋯` 显示、桌面 links 隐藏；
1440 下 `⋯` 隐藏、原 links 仍为 `flex`。

### 3.2 预设问题竖排

同首页：`.welcome .suggest-row` 改单列 grid，chip 占满宽度、44px 高、右侧 `›`。
**实测**：390 下 4 个 chip 各 **330×44**，共 **4 行**（原为 2 行横排）。

### 3.3 发送按钮改圆形并对齐

**修复**：手机端 `.send-btn` 改 **44×44** 圆形（`border-radius:50%`），
隐藏「发送」文字、显示 `↑` 箭头；`.composer-box` 由 `align-items:end` 改 **`center`**。

**关键**：第一次改完实测上下间距仍是 **26 / 0**（按钮贴底、上方空 26px）；
改 `align-items:center` 后为 **13 / 13**，才真正对称。

**实测**：390 下按钮 44×44、圆角 50%、与 textarea（70px 高）上下各留 **13px**。

### 3.4 口播入口进气泡（方案 A）

**修复**：删除底部「口播上一条」，在每个 assistant 气泡右上角加 32×32 圆形 `♪` 按钮
（`aria-label="口播这条回答"`），点击调用新增的 `speakOne(m)`；
用户自己的气泡不显示。手机端 `composer-foot` 整体隐藏。

**实测（真实提问）**：`/teach/ask` 返回 **200**，产生 2 个气泡；
`.bubble-speak` 数量 **1**（仅回答）、`.bubble-row.mine .bubble-speak` 数量 **0**；
按钮 32×32、位置 x=332、文字 `♪`、aria「口播这条回答」。

### 桌面保持原样

1440 下：标题左对齐（原样）、两个链接仍显示、chips 仍 wrap 横排（186/210/225px 两行）、
发送按钮 72×44 圆角 14px 带「发送」文字、composer-foot 仍显示。

| 项 | 390 | 360 | 1440 |
|---|---|---|---|
| 标题居中偏差 | 0 | 0 | -224（左对齐，原样） |
| ⋯ 菜单 | 显示 | 显示 | 隐藏 |
| chip 排列 | 4 行竖排 330×44 | 4 行 318×44 | 2 行横排（原样） |
| 发送按钮 | 44×44 圆形 ↑ | 同左 | 72×44 圆角 14px「发送」 |
| 上下间距 | 13 / 13 | — | 19 / 0（原样） |
| 气泡口播 | 有（仅回答） | — | 有（两端） |
| 横向溢出 | 0 | 0 | 0 |

截图：`ask-fix-390.png`、`ask-fix-360.png`、`ask-fix-1440.png`、`ask-fix-390-answered.png`

---

## 全量复核（12 项 × 3 宽度）

| 项 | 390×844 | 360×800 | 1440×900 |
|---|---|---|---|
| 1.2 数字左右偏差 | 10/10、9/9 | 10/10、9/9 | 10/10、9/9 |
| 1.3 登录卡片 | 白底 18px 圆角 | 白底 18px | 白底 20px |
| 1.4 演示卡同行 | 是 | 是 | 是 |
| 2.1 按钮宽 | 328 / 328 | 298 / 298 | 74 / 88（原样横排） |
| 2.2 预设 chip 行数 | 3 | 3 | 1（原样） |
| 3.1 标题居中偏差 | 0（⋯显示） | 0（⋯显示） | -224（左对齐，links 显示） |
| 3.2 答疑 chip 行数 | 4 | 4 | 2（原样） |
| 3.3 发送按钮 | 44×44 圆角 50%，间距 13/13 | 同左 | 44 高圆角 14px，间距 19/0（原样） |
| 3.4 气泡口播 | 回答 1 / 用户 0，foot 隐藏 | 同左 | 回答 1 / 用户 0，foot 显示 |
| 4.1 tabs 滚动量 | 0（99/99/99） | 0（89/89/89） | 0（110/119/119，原样） |
| 4.2 讲次行高 | 67px，标题按钮同行 | 67px，同行 | 123px，不同行（原样） |
| 横向溢出 | 0 | 0 | 0 |
| pageerror | 0 | 0 | 0 |

**结论**：手机端 12 项全部达标；桌面端 2 项同步修复（1.2 / 1.3 / 3.4），其余保持原样。

截图：`final-all-390.png`、`final-all-360.png`、`final-all-1440.png`

---

## 子代理独立审核结果

| 审核员 | 范围 | 结果 |
|---|---|---|
| `verify-mobile-12` | 390 / 360 下逐项实测 12 项 | **12/12 通过，0 问题** |
| `verify-desktop-regress` | 1440 下桌面回归 16 项 | **16/16 通过，0 回归** |

两位审核员均用 Playwright + Edge 独立跑（BrowserSkill 守护进程受 Windows Job Object 阻塞，与本会话主代理一致，非权限问题），
未修改任何源码，均执行了真实点击：发答疑（`/teach/ask` 200）、展开「⋯」并点两个菜单项、
记录页三标签切换与「进入」、学习台三 Tab 与做题提交。

### 审核给出的关键实测值

- 数字居中：`01` 左/右 `10.03 / 10.05`（差 0.02），上/下 `8.5 / 8.5`（差 0）；`02/03` `9.41/9.41`
- 登录卡片：`400×534`（桌面）、`358×514`（390）、`328×…`（360），与深色区空隙 **14px**
- 首页按钮：390 下 `328/328`、360 下 `298/298`，宽差 0，「继续学习」在上
- 答疑标题：字形中心 `194.99` vs 视口 `195` → 偏差 **0.01px**
- 发送按钮：`44×44`、圆角 50%，与输入框上下各 `12.8` → 差 **0**
- 记录页：行高 `67.4`（改后 63），390 一屏 **7 讲**、360 **6 讲**（改后 7 讲）
- tabs：`98.66/98.67/98.66`（差 0.02），`scrollWidth == clientWidth`

---

## 收尾改进（据审核反馈）

审核提出的三处可优化项，已全部处理并复测：

| # | 问题 | 处置 | 复测 |
|---|---|---|---|
| 1 | `♪` 口播按钮桌面 26×26、手机 32×32 不一致 | 基础尺寸统一为 **32×32** | 390/360/1440 均为 32×32、圆角 50% ✅ |
| 2 | `.ask-more-menu` 收起态仍算出 `display:block`（作者规则盖住 UA 行为，虽不绘制但写法脆弱） | 增加 `.ask-more:not([open]) .ask-more-menu { display:none }` | 收起态 `display:none`、宽 0、点击不命中 ✅ |
| 3 | 360 下记录页刚好 6 讲无余量（第七讲被底栏压 14px） | `.concept-box` 内边距 `12px→10px`、下边距 `8px→6px`，行高 `67→63` | 390 与 360 均一屏 **7 讲** ✅ |

三处改动后全量复测：横向溢出 **0**、pageerror **0**。

---

## 最终状态

**12 项改造全部完成并通过独立审核，桌面端 0 回归。**

改动的文件：
- `frontend/src/components/LoginView.vue`（1.2 / 1.3 / 1.4）
- `frontend/src/App.vue`（2.1 / 2.2 / 4.1 / 4.2）
- `frontend/src/components/AskSpace.vue`（3.1 / 3.2 / 3.3 / 3.4）

**未提交 git，未推送。** 临时预览服务仍在 8001 端口运行。
