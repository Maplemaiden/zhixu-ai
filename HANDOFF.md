# 知序 AI · 《决策理论与方法》数字人助教 — 交接说明

> 更新时间：2026-12-03  
> 用途：接手时快速对齐现状。细勾选见 [`项目交付Todolist.md`](项目交付Todolist.md)；选型见 [`docs/技术选型.md`](docs/技术选型.md)；产品回正落地见 [`docs/产品回正落地方案.md`](docs/产品回正落地方案.md)。  
> UI 深度测试修复清单见 [`修复报告-简版.md`](修复报告-简版.md)。侧栏用按钮折叠（勿再加悬停压开）。  
> 代码仓库：https://github.com/Maplemaiden/zhixu-ai （勿提交 `.env`）

---

## 1. 是什么

北化「人工智能+管理」竞赛 · **数字人赛道**：课后 AI 助教。

**宣传页 → 登录 → 首页 → 课程学习（一讲一入口）→ 学习台（讲解 / 案例 / 决策现场 / 做题答疑）→ 课件全屏 / 答疑空间 / 浮层知知**

- **宣传页**：独立页面（`LandingView.vue`），浅色 hero + 三步说明；右侧为 Q 版**静态全身像**（`/avatar/zhizhi-fullbody.png`，竖版画框），不播短片；顶栏与首屏各一个登录入口。  
- **登录**：独立页面（`LoginView.vue`），浅色背景上居中白卡；登录/注册切换、显示密码、演示账号两张卡一键填入；顶部「返回宣传页」。  
  两页由 `App.vue` 的 `authStage`（`landing` / `login`）切换，登出后回到宣传页。  
- **首页**：压缩 Hero + DeepSeek 风格窄对话框；右侧 `AvatarPanel` 播 Q 版问候短片（`G01a`/`G01b`）；输入/点预设后跳进答疑空间并自动提问；保留开始学习 / 继续学习。  
- **课程学习**：约 10 个整讲学习台卡片；可进学习台或打开课件。  
- **学习台**：顶栏步骤按钮（在「返回目录」左侧）：  
  - `0` 讲解（讲义 + 划词标注 + 课件入口）  
  - `1` **案例**（每讲都有；只对照说明，不调参）  
  - `2` **决策现场**（十讲都有；两屏「看清再拍板 → 程序讲解」，数字只信程序。例3-1 / 带伞可再拖概率翻转）  
  - `3` **做题答疑**  
  - 顶栏切段默认**不**自动口播（`speak: false`）；点「听本段口播」/上下段/教练播放才会播。  
- **课件讲解**：全屏 `PptClassroom.vue`；浮层知知默认展开（可拖开避开缩略图）。  
- **答疑空间**：嵌在主壳内；浅色 UI；**左侧可展开「历史对话」**（本机按账号存会话，点开可接着问）；右侧按本次回答列相关讲次；`method_id: "course"`。  
- **浮层知知**（`SpiritFloat.vue` + `SpiritAvatarClip.vue`）：可拖；学习台只留浮层（无右栏大形象）；课件 / 答疑 / 学习台常驻；目录页隐藏；首页大知知在视口时隐藏。  
  - 形象：Q 版竖窗，**保留淡紫背景** + 花边外框；半身裁切（海报/成片同一缩放层，避免播短片忽大忽小）。  
  - 三态：展开面板 · `○` 收起竖窗 · `–` 最小化头像小球（停视频/口播）；点小球再展开。  
  - 字幕：短片阶段显示 `avatarClips` 原文；TTS 说完**定格最后一句**，勿回落到课标题。  
- **学习台文案**：说明性内容收到标题旁小「?」（`HintTip.vue`）；引导句不常显；案例进页即展开；决策现场方案按钮做成可选卡片。

产品名：**知序 AI**；教师：王军。云数字人按「固定短片复用」规划，不用全程成片；形象为 **Q 版虚拟 IP**（院赛未要求写实真人脸）。  
侧栏：点 `‹`/`›` 折叠（`zhixu_sidebar_collapsed`）；浮层位置：`zhixu_spirit_dock_v4`；答疑会话：`zhixu_ask_sessions_v1:{userId}`。

**口播 / 短片分工**

- **固定触发点成片**（已接入）：Q 版百度数字人 webm；台词 v4（[`docx`](docs/数字人短视频口播句清单-v4.docx) / [`摘要`](docs/数字人短视频口播句清单-v4.md)）；成片清单 [`docs/数字人短视频-v4-Q版成片清单.md`](docs/数字人短视频-v4-Q版成片清单.md)。  
  - 映射与字幕：[`frontend/src/data/avatarClips.js`](frontend/src/data/avatarClips.js)  
  - 静态资源：`frontend/public/avatar/{id}.webm` + 海报 / 全身静帧；源目录 `backend/data/avatar_videos_v4/`（gitignore）  
  - 播放：`App.vue` → 浮层 `SpiritAvatarClip`；首页 `ZhizhiPromoClip`  
  - **次序**：短片（自带声）→ 结束后再接长讲解 TTS；播放中勿叠百炼/浏览器口播  
  - 触发：进讲解 `LnA` · 案例 `G13` · 决策现场 `LnCk` · 做题 `G04` · 拍板 `G05`→`G06/G07/G09` · 小测 `G10/G11` · 答疑开场 `G03` · 首页 `G01a/b`  
  - **不含 X 系列**（拖概率加料暂未做）  
- **其余长讲解 / 答疑**：百炼 TTS（芊悦 `Cherry`）；失败降级浏览器 `speechSynthesis`。  
- 重做成片：`scripts/batch_tts_v4.py`（Cherry 1.0× mp3）→ ngrok 公网直链 → `scripts/batch_baidu_dh_v4.py`（需 `BAIDU_DH_AUTH`，Q 版 `figureId=4015264`）。

---

## 2. 内容结构（重要）

- **一讲一个学习台**：`lecture_ch1` … `lecture_ch10`（[`frontend/src/data/catalog.js`](frontend/src/data/catalog.js)）。  
- 旧细知识点 id 经 `TOPIC_ALIASES` / `resolveTopicRef` 映射到本讲。  
- 每讲主 `methodId` 管步骤卡/答疑/讲义；`bankId` / `casesId` 挂题库与案例。  
- **第九讲 · 多属性决策** = 教材第九章（原课堂「第十一讲」PPT 已并入，不单列）。  
- **案例与决策现场分开**：案例段讲公式与情景（不调参）；决策现场两屏引导 / 调参 / 翻转，数字只信 Solver。  
- **有 Solver / 决策现场**（十讲都有；学习台里的现场已统一两屏）：  
  - 第一讲 / 第十讲：期望值引擎做带伞、报童损失期望（自编验算表）。带伞第二屏可拖下雨概率翻转。  
  - 第二讲：例3-1（情景+表3-1 拍板 → 程序拆期望值；可拖「销路好」概率把最优从大型翻成中型）、例3-6（两屏先猜剪枝，无调参、无翻转）。例3-2 只在案例段（教材表末期望与格子加总不一致，不进 Solver）。  
  - 第三讲：生产线贯穿原表换五准则（乐观 a₁ / 悲观 a₃ / α=0.3 折中 a₂ / 后悔 a₂ / 等概率 a₁）；第二屏可换准则。  
  - 第四讲效用并合、第五讲单比率 DEA、第六讲目标偏差、第七讲 AHP 方根法、第八讲 $S^{(k)}=S^{(0)}P^k$。  
  - 第九讲 MADM：加权和 / 加权积 / TOPSIS（研究生院 = 例9.2 口径）。  
  - DEA 完整 CCR、目标规划单纯形、ELECTRE / PROMETHEE 仍不在本决策现场。  
- **案例段**：各讲都有公式对照（walkthrough）；第二讲另有例3-1 / 3-2 / 3-6 对照文案。  
- 决策现场玩法（[`labStory.js`](frontend/src/data/labStory.js) 的 `storyPlay` 写入 [`cases.js`](frontend/src/data/cases.js) / [`lectureFill.js`](frontend/src/data/lectureFill.js) / [`extraCases_ch781011.js`](frontend/src/data/extraCases_ch781011.js)；UI [`CaseLab.vue`](frontend/src/components/CaseLab.vue)）：  
  - 默认 `play.story`：两屏（情景+表+拍板 → 程序讲解）。第一屏不要剧透最优；第二屏数字只信 Solver。  
  - `showParams`：第二屏是否出调参栏（第三～九讲、报童多为 true；例3-1 / 例3-6 / 带伞为 false）。  
  - `play.flip`：锁表拖概率看最优翻转（例3-1、带伞）。  
  - `play.answer`：Solver 最优不是方案名时指定拍板答案（效用「准则2」、目标规划「员工」）。  
  - 用户文案用「决策现场」；内部 id（`labSection` / `mode lab` / `computeKind`）不必改。`POST /teach/ask` 的 `section_label` 新旧名「决策现场」「实验台」都认。  
  - 第一屏文案：本条情景在对应 `storyPlay({ setting, speak, meanings, … })`；共用壳（页标题、进度「看清再拍板 / 程序讲解」、徽章「情景」、主按钮「去看程序怎么算」、进段口播）在 `CaseLab.vue` / `App.vue`。第一讲第一条誊录见 [`docs/决策现场-第一讲第一屏.md`](docs/决策现场-第一讲第一屏.md)。  
  - 未进学习台 `casesId` 的贝叶斯 lab（`post` / `post2`）仍是旧调参页，没有两屏。  
- 课件图：`frontend/public/lectures/{ch}/slide-XX.jpg`；索引 `lectureSlides.js` ← `lectureDecks.generated.json`。  
  - 重建：`python scripts/build_lecture_decks.py`（第九讲用 `11（多属性决策）`）。  
  - 口播：`knowledge/narration/chN.md`（按「第N页」）写入每页 `narration`；十讲页数已与课件对齐。  
- 步骤卡：`backend/app/services/step_cards*.py`。  
- 讲义：`lesson_reading.py` ← `knowledge/midterm/*.md`。  
- 案例 / 决策现场数据：`frontend/src/data/cases.js` 经 `lectureFill.js` 补全各讲公式案例与可验算现场。  
- Solver：`expected_value.py` · `uncertainty.py` · `madm.py` · `formula_labs.py`（效用并合 / AHP 方根法 / 马尔可夫 / 单比率 DEA / 目标偏差）。

### 一讲一入口：整合了什么 / 缺什么

**不是**把以前每个细知识点内容都拼进同一页；只是**目录入口收拢**。主线内容仍只加载本讲主 `methodId` / `bankId` / `casesId`。

主 method：ch1 `overview_elements` · ch2 `expected_value` · ch3 `uncertainty_criteria` · ch4 `utility_combine` · ch5 `dea` · ch6 `goal_programming` · ch7 `ahp` · ch8 `markov` · ch9 `madm` · ch10 `discrete_sim`。

### 知识 md（`knowledge/midterm/`）

概述_第一讲 · 期望值_第二讲 · 不确定型_第三讲 · 效用并合_第四讲 · DEA_第五讲 · 目标规划_第六讲 · AHP_第七讲 · 马尔可夫_第八讲 · **多属性决策_第九章** · 离散事件仿真_第十讲

---

## 3. 技术栈

| 层 | 选型 |
|----|------|
| 前端 | Vue3 + Vite + KaTeX；讲义/答疑 Markdown 本地渲染 |
| 后端 | FastAPI；密钥仅服务端；可托管 `frontend/dist` |
| 账号 | SQLite（`backend/data/*.db` 已 gitignore）；演示 `demo/demo123` |
| LLM | DeepSeek（`.env`）；402/无 Key 有降级 |
| 检索 | 关键词切片 RAG（Chroma 二期） |
| TTS | 百炼 `qwen3-tts-flash`；默认音色 `Cherry`（芊悦）；`rate≠1` 时服务端 **ffmpeg atempo 本地变速**（云端该模型不吃 rate）；依赖 `imageio-ffmpeg`；缓存 `backend/data/tts_cache/`（gitignore） |
| 数字人 | 浮层知知 + TTS；Q 版固定短片 v4（38 条 webm）已接入触发点；X 系列未做 |

---

## 4. 怎么跑

**开发：后端 `8001`，前端 `127.0.0.1:5173`**。后端务必 `--reload`。

```bash
# 后端
cd backend
.venv\Scripts\activate
uvicorn app.main:app --reload --host 127.0.0.1 --port 8001

# 前端（另开终端）
cd frontend
npm run dev
```

- 开发页：http://127.0.0.1:5173/  
- 打包给别人测 / ngrok：`cd frontend && npm run build` 后开 http://127.0.0.1:8001/（ngrok 打 `8001`，改前端后要重新 build）  
- 远端临时：`ngrok http 127.0.0.1:8001`（免费版先点 Visit Site）  
- 健康：`GET /health`（看 `llm_configured` / `tts_configured`）· 文档：`/docs`  
- `.env.example` → `.env`：`DEEPSEEK_API_KEY`、`DASHSCOPE_API_KEY`；可选 `TTS_VOICE=Cherry`、`TTS_RATE=1.0`  
- 女声音色试听：http://127.0.0.1:8001/tts/preview （或 `5173/tts-voices.html`）  
- 百炼报 `Arrearage` / good standing：查阿里云**费用中心是否欠费**，与「模型免费额度还在」不是一回事  

### 关键接口

| 路径 | 说明 |
|------|------|
| `POST /auth/login` · `/register` · `GET /auth/me` | 登录（`demo/demo123`） |
| `GET/POST /notes` · `DELETE /notes/{id}` | 高亮/标注 |
| `GET /teach/step_card/{method_id}` | 步骤卡 |
| `GET /teach/reading/{method_id}` | 讲义切片 |
| `POST /teach/ask` | RAG 答疑；`course` = 全课；`section` 0～3 |
| `POST /teach/classify` | 方法分类兜底 |
| `POST /compute/expected_value` · `/uncertainty` · `/madm` · `/formula` | Solver（决策现场调用） |
| `GET /quiz/{id}` · `POST /quiz/grade` | 题库与判分 |
| `POST /tts/speak` · `GET /tts/voices` · `GET /tts/preview` · `GET /tts/file/{name}` | 百炼口播；本地变速缓存文件 |

学习段 `section`：`0` 讲解 · `1` 案例 · `2` 决策现场 · `3` 做题答疑。前端会把实际段名当 `section_label` 传给 `ask`。

---

## 5. 改代码约定

1. 数字只信 Solver；模型不口算；决策现场「知知解释」须带程序结果摘要。  
2. `ask`：学习台带本讲 `method_id` + `section` + `section_label`；答疑空间用 `course`。  
3. 目录只维护 `lecture_chN`；旧 id 只加别名，勿再加细入口。  
4. 公式 `$...$` / `$$...$$`；讲义/答疑走 `renderLessonMarkdown` / `renderRichText`。  
5. 课件改图或改口播后跑 `build_lecture_decks.py`；口播只改 `knowledge/narration/chN.md`，不要手改 generated json。  
6. UI 少写操作说明；侧栏用按钮折叠（勿再加悬停压开）。说明放 `HintTip`，别再铺引导条。  
7. 案例和决策现场分开：对照文案进案例段，两屏引导 / 调参 / 翻转进决策现场。拍板屏不要剧透最优答案。教材原表进决策现场时格子加总须与结论一致，对不上只放案例段（例3-2）。例3-1 不要再拆回三屏或加「一定好/一定差」热身问。新现场用 `storyPlay`，不要各讲手写一套两屏字段。  
8. 决策现场口播用老师对学生的语气（见 [`docs/决策现场-口播语气.md`](docs/决策现场-口播语气.md)）：第一屏不说验算/揭晓；少堆拍板；概率读成「七成」；第二屏说「按期望值，也是××」。云数字人短片文案用**课堂口语体**（见口播句清单），勿堆「啦/哈/哦/嘛」。  
9. 答疑多轮：前端带最近 6 条、后端每条再截 600 字；历史列表只解决「找回旧对话」，不扩大模型窗口。要加长窗口需前后端一起改。  
10. TTS：`useSpeech` 优先 `POST /tts/speak`，失败再浏览器；cancel 后稍等再 speak；本地 `/tts/file/…` 在开发态须走 `/api` 前缀。  
11. 短片台词只改 v4 清单；决策现场按 lab 条数配片，勿再写成「每讲一条」。成片 id 与 `avatarClips.js` / `public/avatar/` 文件名一致。  
12. 不提交 `.env` / `*.db` / `node_modules` / `frontend/dist` / `tts_cache` / `avatar_tts_v4` / `avatar_videos_v4`。看 `8001` 打包页须先 `npm run build`。  
13. 短片播完再接 TTS；短片自带声，播放中勿叠浏览器/百炼口播。首页形象区勿压得太矮（脸会被裁）。  
14. 浮层用 Q 版、保留背景+花边，勿再抠图（衣服也是淡紫，易误伤）。待命海报与成片须同一裁切几何。字幕定格末句（`useSpeech` 播完勿清空 `currentLine`）。  
15. 宣传页只放静态全身像，勿再挂 `companion.svg` 占位或宣传页短片。

---

## 6. 还差什么

**中期（B6）**

- [ ] 录屏脚本 + 演示视频 + 一页纸（数字人短片：固定节点预合成复用，课件不做成片）  
- [ ] 功能冻结后只修 blocker  
- [ ] DeepSeek 余额实测  

**产品回正（部分已落地）**

- [x] 期望值 / 不确定型决策现场（教材原表；例3-1 两屏引导 + 拖概率翻转；例3-6 两屏先猜剪枝）  
- [x] 第九讲 MADM 决策现场（加权和 / 加权积 / TOPSIS + 调权；ELECTRE/PROMETHEE 不做）  
- [x] 课件各页教学文案 `narration` 已导入（十讲 476 页）  
- [x] 案例与决策现场拆开；十讲都有公式案例 + 可验算决策现场  
- [x] 十讲决策现场统一两屏「看清再拍板 → 程序讲解」（用户可见名由「实验台」改为「决策现场」）  
- [x] 电脑版 UI 深度测试修复（见修复报告）  
- [x] 宣传页 / 登录页拆分；移动端 UI 精修（队友 2026-12-01）  
- [x] 学习台安静 UI（`HintTip`、案例默认展开、右栏大形象去掉）  
- [x] 答疑空间历史会话（本机持久化，可接着问）  
- [x] 百炼 TTS 接入（`Cherry` + 本地语速；试听页 `/tts/preview`）  
- [x] 短片口播清单 v4（分讲决策现场 16 条 + 全局壳）  
- [x] Q 版短片成片（Cherry 音频驱动 · 38 条，无 X）并接入产品触发点  
- [x] 浮层知知竖窗改版（花边框 / 最小化小球 / 短片→TTS 时序 / 字幕定格）  
- [x] 宣传页换 Q 版静态全身像  
- [ ] 错题回流 / 题库加量打磨  
- [ ] X 系列短片（拖概率翻转加料）可选  
- [ ] 加载态 G12 是否常播：暂未强制接入  

**刻意二期**：全程云口型实时驱动、Chroma、内嵌原始 pptx 编辑器、DEA 完整 CCR / 目标规划单纯形、正式上云。

**小债**：请求日志；`README` 可能过时；看打包页须先 `npm run build` 再开 `8001`（开发看 `5173`）；端口占用清 `8001`/`5173`。贝叶斯 `post` / `post2` 未挂两屏；AHP 教案矩阵 CR 偏高（原表如此）；`修复报告-简版.md` / `CaseLab` 壳仍可能出现历史名「实验台」「实验进度」。案例段 walkthrough 口播未按同一语气重写。答疑发给模型仍只带最近 6 条。

---

## 7. 接手 15 分钟

1. 起后端 `8001 --reload` + 前端；打开应是**宣传页**（右侧静态全身像，不是旧 companion 占位）→「登录学习」→ `demo/demo123`；看 `/health` 的 `llm_configured` / `tts_configured`。  
2. 首页：右侧 Q 版知知应播问候短片（脸在画面中）；窄对话框提问应跳进答疑空间；侧栏用按钮折叠。  
3. 第二讲学习台：点「听本段口播」应先播 `L2A` 短片再 TTS（字幕定格末句）；顶栏干切段不自动播。案例 `G13`、决策现场例3-1 `L2C1`、做题 `G04` 同理。顶栏第 3 步应写「决策现场」。  
4. 浮层：花边竖窗可拖；展开后 `–` 变头像小球并停播，`○` 收起竖窗；播短片时画面大小应与待命一致、不露腿。  
5. 第一讲带伞两屏（可翻转）；第三讲换准则；第四～八、十讲先拍板再程序；第七讲 AHP 出权重/CR；第九讲可切 TOPSIS。  
6. 打开答疑空间应播 `G03`；课件/答疑有浮层；答疑左侧可展开历史。看 8001 若旧 UI，先 `npm run build` 再 Ctrl+F5。  
7. 可选：`/tts/preview` 听芊悦语速。  
8. 中期优先 Todolist **B6**（录屏 + 一页纸）；大改看 [`docs/产品回正落地方案.md`](docs/产品回正落地方案.md)。

有冲突时：**可运行代码与 Todolist > 本 HANDOFF > 开题文档 > 过时 README**。
