# 知序 AI · 《决策理论与方法》数字人助教 — 交接说明

> 更新时间：2026-12-19（补：课件点页翻页；底栏只留口播字幕 + 独立问答框）  
> 用途：接手时快速对齐现状。细勾选见 [`项目交付Todolist.md`](项目交付Todolist.md)；选型见 [`docs/技术选型.md`](docs/技术选型.md)；产品回正落地见 [`docs/产品回正落地方案.md`](docs/产品回正落地方案.md)。  
> UI 深度测试修复清单见 [`修复报告-简版.md`](修复报告-简版.md)。侧栏用按钮折叠（勿再加悬停压开）。  
> 代码仓库：https://github.com/Maplemaiden/zhixu-ai （勿提交 `.env`）

---

## 1. 是什么

北化「人工智能+管理」竞赛 · **数字人赛道**：课后 AI 助教。

**宣传页 → 登录 → 首页 → 课程学习（一讲一入口）→ 学习台（讲解 / 案例 / 决策现场 / 做题答疑）→ 课件全屏 / 答疑空间 / 浮层知知**

- **宣传页**：独立页面（`LandingView.vue`），浅色 hero + 三步说明；右侧为 Q 版**静态全身像**（`/avatar/zhizhi-fullbody.png`，竖版画框 `object-fit: cover` 去顶黑边/底水印），不播短片；顶栏与首屏各一个登录入口。  
- **登录**：独立页面（`LoginView.vue`），浅色背景上居中白卡；登录/注册切换、显示密码、演示账号两张卡一键填入；顶部「返回宣传页」。  
  两页由 `App.vue` 的 `authStage`（`landing` / `login`）切换，登出后回到宣传页。  
- **首页**：压缩 Hero + DeepSeek 风格窄对话框；右侧 `AvatarPanel`（compact）+ `ZhizhiPromoClip` 播问候短片 `G01a`/`G01b`。  
  - **大标题**用课程名「决策理论与方法」；「从「第N讲…」继续」才写讲次，勿两个「第N讲」叠在一起。  
  - 问候区：首页不展示播放条/字幕卡；按钮在形象下方（「点我听 / 再听知知打招呼」）。  
  - **首屏 = 成片第 1 帧**（勿用漂白海报 / idle 待机图当 poster）；点播从该帧起，避免忽大忽小。  
  - 画框略瘦高；视频放大裁切去掉上下白边与底豆包水印，取景尽量「发顶到鞋」（`ZhizhiPromoClip` `.is-home`）。勿只靠拉高画框露水印。  
  - **无顶栏面包屑**；勿为塞一屏压矮 Hero。提问框可贴图进答疑。  
- **复习与记录**：Tab 为 **课程脑图** / 历史错题 / 星标题目 / 我的标注（已去掉「知识点速览」「已进入知识点」计数）。  
  - 脑图：`CourseMindmap.vue`，中心→讲次→大纲；宽屏椭圆、可缩放拖动；点选/双击或「进入学习台」跳转。  
  - **星标题目**与错题本独立（`useStore.favorites`，本机按账号）；做题区「星标」对错均可；错题可「加入星标」/「删除」。  
- **课程学习**：约 10 个整讲学习台卡片；可进学习台或打开课件。  
  - 目录搜索 placeholder 为「搜索关键词…」；纯前端 `includes`，匹配章节标题 / 讲次标题 / 描述 / 大纲（不是搜讲次编号）。  
- **学习台**：顶栏步骤按钮（在「返回目录」左侧）：  
  - `0` 讲解（讲义 + 划词标注 + 课件入口）  
  - `1` **案例**（每讲都有；只对照说明，不调参）  
  - `2` **决策现场**（十讲都有；两屏「看清再拍板 → 程序讲解」，数字只信程序。例3-1 / 带伞可再拖概率翻转）  
  - `3` **做题答疑**  
  - **目录/首页进讲**默认自动播开场短片 + 讲解 TTS（`openTopic` 资源加载完后 `playSection`）。  
  - **顶栏切段 /「返回讲解」**：`gotoSection` 先 `stopLessonSpeech()` 再自动 `playSection()`（讲解到一半切决策现场会停旧播新）。  
  - 口播中勿误跳：hash 用 `replaceState`；同一讲同一段重复 `openTopic(..., speak:false)` 不停播不滚顶；短片/TTS 播放中点页空白不收起浮层。  
- **课件讲解**：全屏 `PptClassroom.vue`；进课件仍自动口播第 1 页（十讲首页 wav 打进 `public/avatar/classroom-p1/`，不打云端）；浮层保持竖窗，**不**自动展开字幕栏。课件口播 `preferCloud: true`（失败不掉系统音，避免中途换声）。  
  - **跳页口播（易踩坑，已修）**：从第 1 页直接点到第 20 页时，必须立刻停旧播并只播**当前页首句**（十讲已是静态 wav，不再打百炼）。  
    - 前端：`haltSpeechPipeline` → `abortBackgroundTts`（从 inflight **先删再 abort**，禁止复用已取消的 null promise）→ 同步 `beginNarrationFor`；连点缩略图才防抖，单次远跳不排队。  
    - `POST /tts/speak` 的 `priority`：**`interrupt`** = 新开一页（`bump_play_epoch` + cancel 旧百炼 HTTP + **跳过云端锁**，勿干等旧请求）；**`play`** = 同页续句（不 bump，避免把自己 409 掉）；**`prefetch`** = 下一页预取（绑世代，被 interrupt 后让路）。  
    - 切勿再给「每一句」都 bump 世代——日志里一串 `409` 就是这个坑。  
  - **底栏**：只留口播字幕 + 提问框。无底栏翻页/播放，无「这页没听懂 / 举个例子 / 考我一下」。点课件翻页（左侧约 1/5 上一页，其余下一页；标注工具开着不翻）。提问走本页 `POST /teach/ask`，带最近 6 轮 history；回答在输入框**上方独立对话框**，不写进口播字幕。**「问」右侧同一按钮**在「展开 / 收起」之间切换（无记录时给空态）。换讲清空对话。  
  - **整栏折叠**：知知字幕正上方居中向下箭头收起字幕+提问；收起后页面底边居中向上箭头拉回。课件舞台跟着变高。  
  - **口播倍速**：字幕栏右侧 `0.75×～2×`（`zhixu_classroom_rate_v1`）。  
  - **标注轮盘**（`PptMarkWheel.vue`，可拖到 `#ppt-mark-dock`）：默认**鼠标**（不拦截点击，才能点页翻页）；另有画笔 / 荧光笔 / 文字框 / 橡皮 / 截图。笔迹与文字框按页存在 `zhixu_ppt_ink_v1:{userId}:{chapterId}`（1280×720 坐标）。橡皮是滑动擦除（可切断笔画）；擦到文字框弹「保留 / 擦掉」。截图 JPEG 入库「我的标注」（`source=ppt`），幻灯片上飘「已记入我的标注」，可回到对应页。  
- **答疑空间**：嵌在主壳内；浅色 UI；**左侧可展开「历史对话」**（本机按账号存会话，点开可接着问）；**右侧「相关讲次」可收起**（`zhixu_ask_aside_collapsed`，主区跟着变宽）；栏标题用「相关讲次」勿写「相关知识点」；`method_id: "course"`。  
  - 回答**不展示**知识 md 出处编号（前后端 `_strip_source_citations` / `stripAskSourceCitations`）。  
  - 支持**贴图识图**：composer「图」按钮；可只贴图不写字；`POST /teach/ask` 带 `image_base64`，有图时走 `deepseek-flash`。  
  - 回答口播：按句切分 → 百炼 Cherry（`preferCloud`）；**首句就绪即播**，只预取下一句，勿等全稿合成。  
  - 问完后底部不再轮播通用追问；改为按**右侧相关讲次**生成定向问题（检索小节 / 大纲 / 本讲预设），最多 3 条。  
- **浮层知知**（`SpiritFloat.vue` + `SpiritAvatarClip.vue`）：可拖；学习台只留浮层（无右栏大形象）；课件 / 答疑 / 学习台常驻；目录页隐藏；首页大知知在视口时隐藏。  
  - 形象：Q 版竖窗，**保留淡紫背景** + 花边外框；半身裁切（海报/成片同一缩放层，避免播短片忽大忽小）。  
  - **默认竖窗（只播动画/口播，不展开字幕和功能栏）**；点竖窗才展开提问/字幕面板；`○` 收回竖窗；`×` **关闭**为头像小球（停视频/口播）。切页、播短片、TTS **都不要**自动展开面板。鼠标放上默认小窗也出播放 / ×（不要中间那个圆）。  
  - 关闭后：只有再次触发口播/短片才打开竖窗（仍不自动展开面板）；位置 `zhixu_spirit_dock_v5`（右下角默认，避开侧栏），关闭态 `zhixu_spirit_minimized_v1`。  
  - 收起/展开**共用同一** `SpiritAvatarClip`（切展开态勿拆掉带声 `<video>`）。  
  - 「停止|播放」在展开面板**右上**（与 ○ / × 一行，`toggleSpiritPlayback`）：讲话中点停止 = **原位暂停**；再点播放 = **从暂停点续播**。无暂停任务时按当前页默认顺序重播。  
  - 字幕只在**展开面板**里显示；短片原文 / TTS 定格末句（`frozenSpiritLine`），勿回落到课标题。  
  - **浮层提问后**：`holdingReply` 让字幕跟回答走（可滚动看全文），勿被课件/开场白定格句盖住；课件/短片重新开口再放下回答。  
  - **三态画面**（`SpiritAvatarClip`）：不说话 = 闭嘴眨眼（`idle/gen-open|mid|shut.webp`）；**TTS 讲话、无短片** = 读书静帧（`gen-reading.webp`，书挡住嘴）；短片播放/原位暂停 = `<video>`。层切换用**右侧淡紫卡片滑入遮挡**再换图（勿硬切）；原位暂停仍停视频当前帧。  
- **学习台文案**：说明性内容收到标题旁小「?」（`HintTip.vue`）；引导句不常显；案例进页即展开；决策现场方案按钮做成可选卡片。

产品名：**知序 AI**；教师：王军。云数字人按「固定短片复用」规划，不用全程成片；形象为 **Q 版虚拟 IP**（院赛未要求写实真人脸）。  
视觉以队友 **B V6.1 墨绿书案** 为准（`frontend/src/style.css`：暖纸底 + 墨绿主色 + 系统中文无衬线）；数字人有效画面约 2:3 / 浮层小窗约 120×192。  
侧栏：点 `‹`/`›` 折叠（`zhixu_sidebar_collapsed`）；浮层位置：`zhixu_spirit_dock_v5`；关闭小球：`zhixu_spirit_minimized_v1`；答疑会话：`zhixu_ask_sessions_v1:{userId}`；答疑右栏：`zhixu_ask_aside_collapsed`；学习进度/错题/星标：`zhixu_ai_v2_store:{userId}`；课件口播倍速：`zhixu_classroom_rate_v1`；轮盘位置：`zhixu_ppt_wheel_pos_v1`；课件笔迹：`zhixu_ppt_ink_v1:{userId}:{chapterId}`。截图文件在 `backend/data/note_snaps/`（gitignore）。

**口播 / 短片分工**

- **固定触发点成片**（已接入）：Q 版百度数字人 webm；台词 v4（[`docx`](docs/数字人短视频口播句清单-v4.docx) / [`摘要`](docs/数字人短视频口播句清单-v4.md)）；成片清单 [`docs/数字人短视频-v4-Q版成片清单.md`](docs/数字人短视频-v4-Q版成片清单.md)。  
  - 映射与字幕：[`frontend/src/data/avatarClips.js`](frontend/src/data/avatarClips.js)  
  - 静态资源：`frontend/public/avatar/{id}.webm` + 海报 / 全身静帧 / `idle/*.webp`；源目录 `backend/data/avatar_videos_v4/`（gitignore）  
  - 播放：`App.vue` → 浮层 `SpiritAvatarClip`；首页 `AvatarPanel` 内 `ZhizhiPromoClip`  
  - **次序**：短片（自带声）→ 结束后再接长讲解 TTS；播放中勿叠百炼/浏览器口播  
  - 触发：进讲解 `LnA` · 案例 `G13` · 决策现场 `LnCk` · 做题 `G04` · 拍板 `G05`→`G06/G07/G09` · 小测 `G10/G11` · 答疑开场 `G03` · 首页 `G01a/b`  
  - **不含 X 系列**（拖概率加料暂未做）  
  - **切页硬停**：`hardStopAllSpeech()`（改 `view` 前调用）停短片 + 学习台 TTS + 答疑 + 课件 + 浮层本地口播，再播新页开场，避免叠音（如答疑未说完回首页）。  
  - **原位暂停**：`clipPaused` + `pauseInPlace` / `resumeInPlace`；暂停勿切回海报、勿重算浮层尺寸。  
- **其余长讲解 / 答疑 / 课件**：百炼 TTS（芊悦 `Cherry`）。  
  - **口播清洗**（前后端对齐）：[`frontend/src/utils/speakPlain.js`](frontend/src/utils/speakPlain.js) ↔ `tts._plain_text` / `reading_*_for_speak`。去掉 PPT/教材页码备注、Markdown 表改「见表不逐格念」、块公式改「公式见屏幕」；**禁止**用 `/\bP.?\d+/i` 一类规则（会误删 `p10`/`p20` 概率符号 → 缓存 miss → 课件中途换声）。  
  - **内容哈希缓存**：`backend/app/services/tts.py` 按「模型+音色+语速+正文」落 `backend/data/tts_cache/h_*.wav`（gitignore）；命中不打云端。  
  - **学习台固定稿预合成（范围 A）**：步骤卡 + 讲义前 2 节清洗后切片 + 案例/现场壳文案，约 787 句。  
    - 预合成：`backend\.venv\Scripts\python.exe scripts\pregen_tts_desk_a.py`  
    - 映射表：`scripts\build_tts_desk_map.py` → `backend/data/tts_desk_a_map.json`  
    - 前端一次拉 `GET /tts/desk_map`，固定稿**直出** `/tts/file/…`，勿再逐句 `POST /tts/speak`（否则句间仍会卡几百毫秒）。  
    - 进讲播短片时 `prefetchLines` 预热后续讲解音频。  
    - 改清洗规则或讲义后须重跑预合成 + desk_map，否则听感仍走旧句或现合成变慢。  
  - **课件静态口播**：十讲第 1 页（`classroom-p1/` + `classroomPage1Tts.js`，重建 `pregen_tts_classroom_page1.py`）；第一讲全页（`classroom-ch1/` + `classroomCh1Tts.js`，重建 `pregen_tts_classroom_ch1.py`）；**第 2～10 讲全页**（`classroom-ch2/`…`classroom-ch10/` + `classroomCh2to9Tts.js`，重建 `pregen_tts_classroom_ch2_9.py`）。课件翻页口播 `staticOnly`，只播打包 wav，**不打百炼**。答疑仍走云端。`readyUrls` 对清洗前后 key 都注册。跳页逻辑见上「课件讲解」。  
  - **TTS 优先级实现**：[`useSpeech.js`](frontend/src/composables/useSpeech.js)（`abortBackgroundTts` / `fetchCloudUrls`）+ [`tts.py`](backend/app/services/tts.py)（`play_epoch` / 可取消百炼 POST）+ [`tts` 路由](backend/app/routers/tts.py)。  
  - **答疑动态稿**：`answerToSpeakLines` 按句切；`speakLines(..., preferCloud: true)`；首句不等 desk_map；只预取下一句。云 TTS 失败**不**降浏览器音（课件同）。播云音频前 `speechSynthesis.cancel()`，防叠音。  
  - 浮层追问仍是 AI 动态稿，走即时合成（可命中哈希缓存）。  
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
| LLM | DeepSeek（`.env`）；纯文本默认 `deepseek-chat`；**贴图答疑** `DEEPSEEK_VISION_MODEL=deepseek-flash`；402/无 Key 有降级 |
| 检索 | 关键词切片 RAG（Chroma 二期） |
| TTS | 百炼 `qwen3-tts-flash`；默认 `Cherry`；`speakPlain` 清洗 + 内容哈希缓存 + 学习台 A 预合成 + **十讲课件全页静态 wav**（翻页不打云）；课件跳页 `priority=interrupt\|play\|prefetch`（勿每句 bump）；课件/答疑 `preferCloud`；`rate≠1` 时本地 ffmpeg atempo；依赖 `imageio-ffmpeg`；`tts_cache/` gitignore |
| 数字人 | 浮层知知 + TTS；Q 版固定短片 v4（38 条 webm）已接入；待命眨眼 / TTS 读书静帧 / 右侧遮挡过渡；X 系列未做 |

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
- 打包给别人测 / ngrok：`cd frontend && npm run build` 后开 http://127.0.0.1:8001/（ngrok **打 `8001`**，不要打 `8765` 音频目录；改前端后要重新 build）  
- 远端临时：`ngrok http 127.0.0.1:8001`（免费版先点 Visit Site）。**本机断网后公网链接失效**；本机仍可用 `5173` / `8001`。  
- 健康：`GET /health`（看 `llm_configured` / `tts_configured`）· 文档：`/docs`  
- `.env.example` → `.env`：`DEEPSEEK_API_KEY`、`DASHSCOPE_API_KEY`；可选 `TTS_VOICE=Cherry`、`TTS_RATE=1.0`、`DEEPSEEK_VISION_MODEL=deepseek-flash`  
- 女声音色试听：http://127.0.0.1:8001/tts/preview （或 `5173/tts-voices.html`）  
- 百炼报 `Arrearage` / good standing：查阿里云**费用中心是否欠费**，与「模型免费额度还在」不是一回事  
- 识图报模型不接受图片：确认 DeepSeek 已开通多模态 / `DEEPSEEK_VISION_MODEL`

### 关键接口

| 路径 | 说明 |
|------|------|
| `POST /auth/login` · `/register` · `GET /auth/me` | 登录（`demo/demo123`） |
| `GET/POST /notes` · `DELETE /notes/{id}` · `GET /notes/{id}/image` | 高亮/标注；课件截图可带 `image_base64` + `source=ppt` |
| `GET /teach/step_card/{method_id}` | 步骤卡 |
| `GET /teach/reading/{method_id}` | 讲义切片 |
| `POST /teach/ask` | RAG 答疑；`course` = 全课；`section` 0～3；可选 `image_base64` / `image_mime`（贴图） |
| `POST /teach/classify` | 方法分类兜底 |
| `POST /compute/expected_value` · `/uncertainty` · `/madm` · `/formula` | Solver（决策现场调用） |
| `GET /quiz/{id}` · `POST /quiz/grade` | 题库与判分 |
| `POST /tts/speak` · `GET /tts/desk_map` · `GET /tts/voices` · `GET /tts/preview` · `GET /tts/file/{name}` | 口播；desk_map=学习台固定稿直出；file=本地缓存；speak 的 `priority`：`interrupt` / `play` / `prefetch`（见 §1 课件跳页） |

学习段 `section`：`0` 讲解 · `1` 案例 · `2` 决策现场 · `3` 做题答疑。前端会把实际段名当 `section_label` 传给 `ask`。

---

## 5. 改代码约定

1. 数字只信 Solver；模型不口算；决策现场「知知解释」须带程序结果摘要。  
2. `ask`：学习台带本讲 `method_id` + `section` + `section_label`；答疑空间用 `course`；贴图走 `image_base64`（前端先压 JPEG，见 `imageAsk.js`），有图切 vision 模型。  
3. 目录只维护 `lecture_chN`；旧 id 只加别名，勿再加细入口。目录搜索是本地子串，不是关键词表。  
4. 公式 `$...$` / `$$...$$`；讲义/答疑走 `renderLessonMarkdown` / `renderRichText`。  
5. 课件改图或改口播后跑 `build_lecture_decks.py`；口播只改 `knowledge/narration/chN.md`，不要手改 generated json。  
6. UI 少写操作说明；侧栏用按钮折叠（勿再加悬停压开）。说明放 `HintTip`，别再铺引导条。  
7. 案例和决策现场分开：对照文案进案例段，两屏引导 / 调参 / 翻转进决策现场。拍板屏不要剧透最优答案。教材原表进决策现场时格子加总须与结论一致，对不上只放案例段（例3-2）。例3-1 不要再拆回三屏或加「一定好/一定差」热身问。新现场用 `storyPlay`，不要各讲手写一套两屏字段。  
8. 决策现场口播用老师对学生的语气（见 [`docs/决策现场-口播语气.md`](docs/决策现场-口播语气.md)）：第一屏不说验算/揭晓；少堆拍板；概率读成「七成」；第二屏说「按期望值，也是××」。云数字人短片文案用**课堂口语体**（见口播句清单），勿堆「啦/哈/哦/嘛」。  
9. 答疑多轮：前端带最近 6 条、后端每条再截 600 字；历史列表只解决「找回旧对话」，不扩大模型窗口。要加长窗口需前后端一起改。大图勿整图持久化进 localStorage（`sanitizeMessagesForPersist`）。  
10. TTS：学习台固定稿先 `ensureDeskMap` / `prefetchLines`，有 map 直出 `/tts/file`；**课件十讲全页走静态 wav，翻页不 `POST /tts/speak`**。课件页内答疑仍打云。课件/答疑用 `preferCloud`，失败不改浏览器音。改讲义/清洗规则后重跑 `pregen_tts_desk_a.py` + `build_tts_desk_map.py`；改课件口播后按讲次重跑 `pregen_tts_classroom_page1.py` / `pregen_tts_classroom_ch1.py` / `pregen_tts_classroom_ch2_9.py`。  
    课件/答疑按句播：首句先出声，只预取下一句；勿整页/整本一块请求，也勿一次并发预取多句抢首句。  
    **课件跳页**：`haltSpeechPipeline` → abort（先从 inflight 删除）→ 当前页首句 `priority=interrupt`；同页续句 `play`；下一页 `prefetch`。  
    **禁止**每句都 `bump_play_epoch`（会 409 掉自己正在打的首句，表现为跳页后久久无声）。  
    改 TTS 后：后端 `--reload`；ngrok/8001 须 `npm run build` + Ctrl+F5。  
    口播清洗前后端必须同规则；**勿**用忽略大小写的 `P+数字` 去页码（会吃掉 `p10`）。  
11. 短片台词只改 v4 清单；决策现场按 lab 条数配片，勿再写成「每讲一条」。成片 id 与 `avatarClips.js` / `public/avatar/` 文件名一致。  
12. 不提交 `.env` / `*.db` / `node_modules` / `frontend/dist` / `tts_cache` / `avatar_tts_v4` / `avatar_videos_v4`。看 `8001` 打包页须先 `npm run build`。idle 源 jpg / 合成脚本可留本地，不必进仓。  
13. 短片播完再接 TTS；短片自带声，播放中勿叠浏览器/百炼口播。首页形象区勿压得太矮（脸会被裁）；**不要**为塞一屏去压矮 Hero 卡片——省高度优先去掉首页顶栏白带。  
14. 浮层用 Q 版、保留背景+花边，勿再抠图。待命/读书/成片须同一半身裁切几何。**默认竖窗只播动画，勿自动展开字幕/功能栏**（点竖窗才展开）。关闭（×）后触发才打开竖窗。播放键在右上。字幕定格末句（`frozenSpiritLine`，勿回落课标题）。  
    三态：不说话眨眼；TTS 无短片用 `gen-reading.webp`；短片走 video。换层用右侧遮挡过渡，勿硬切；原位暂停仍停视频帧。  
    浮层提问后字幕跟回答走（`holdingReply`），全文可滚，勿截 72 字、勿继续显示课件定格句。  
15. 宣传页只放静态全身像（`zhizhi-fullbody.png`），勿再挂宣传页短片。首页问候：**成片第 1 帧当首屏**，勿用 idle/漂白海报；裁切去白边与豆包水印并尽量露全鞋（见 `ZhizhiPromoClip`）；Hero 大标题用课名。复习页用课程脑图，勿恢复知识点速览列表。星标与错题分库存，错题支持删除。  
16. 切页先 `hardStopAllSpeech()` 再改 `view`。台内切段用 `stopLessonSpeech()`。浮层停止=原位暂停，播放=从暂停点续；勿在暂停时切海报，**也勿因短片/TTS 强制展开面板**。  
17. 进讲开场短片：`SpiritFloat` 收起/展开共用一个 video 节点；自动播放失败时立即结束短片阶段并可用 TTS 补念开场句。三态层在 `SpiritAvatarClip`，勿在讲话时拆 video。  
18. 课件底栏只留字幕和提问框；点幻灯片翻页。提问对话框在输入框上方、与口播字幕分开，带多轮 history。「问」旁同一按钮切换展开/收起。答疑右栏用按钮收起（`zhixu_ask_aside_collapsed`），勿固定占宽。  
19. 课件标注轮盘默认是鼠标；点「鼠标」或再点当前工具才退出画/擦。橡皮是滑动擦，不是一键清页；擦文字框必须确认。截图进「我的标注」走 JPEG，提示写「已记入」不是「计入」；勿把原图像素塞进 localStorage。答疑展示不要出处「[编号]」。

---

## 6. 还差什么

**中期（B6）**

- [ ] 录屏脚本 + 演示视频 + 一页纸（数字人短片：固定节点预合成复用，课件不做成片）  
- [ ] 功能冻结后只修 blocker  
- [ ] DeepSeek 余额实测（含 vision / flash）  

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
- [x] 浮层知知竖窗改版（花边框 / 关闭小球 / 短片→TTS 时序 / 字幕定格）  
- [x] 宣传页换 Q 版静态全身像（裁切收紧）  
- [x] 切页硬停口播；浮层停止/播放合并 + 原位暂停续播；字幕勿回落课标题  
- [x] 首页去掉「首页」顶栏白带（卡片尺寸保持原 compact）  
- [x] 学习台固定口播预合成 A（desk_map + 内容哈希缓存；进讲自动播短片→TTS；句间预取）  
- [x] 口播中防误跳（hash replaceState；同段重复进入不停播滚顶；播时不点空白收浮层）  
- [x] 课件第 1 页静态口播（十讲 20 句 wav，进课件不打云端）  
- [x] 浮层默认竖窗：自动播动画/口播，不自动展开字幕和功能栏  
- [x] 口播清洗（页码备注 / 表格 / 公式）+ desk_map 重建；台内切段停旧播新  
- [x] 答疑贴图识图（DeepSeek flash）+ 知知音色首句即播 + 相关讲次定向追问  
- [x] 课件口播换声修复（勿误删 p10；preferCloud；防叠音）  
- [x] 浮层三态（眨眼 / TTS 读书 / 短片）+ 右侧遮挡过渡；dock `v5` 右下角  
- [x] 课件跳页口播：`interrupt` / `play` / `prefetch`；abort 不复用 null；远跳不干等旧锁  
- [x] 宣传页全身像裁顶黑边与底水印；首页问候片上移裁浅紫空带  
- [x] 墨绿书案 V6.1（队友）：主题色 / 脑图避让 / 数字人 2:3 取景 / 系统无衬线  
- [x] 复习页「课程脑图」替换知识点速览（可跳转学习台）  
- [x] 星标题目（与错题独立）+ 错题删除 / 错题可转入星标  
- [x] 首页问候：成片首帧静态、去漂白海报；画框裁切兼顾发顶/鞋/水印；Hero 大标题用课名  
- [x] 浮层提问字幕跟回答；答疑右栏可收起  
- [x] 课件标注轮盘（鼠标/画/荧光笔/文字/橡皮/截图）+ 底栏整栏折叠 + 口播倍速；答疑藏出处编号  
- [x] 十讲课件全页静态口播（翻页 `staticOnly`，不打百炼）  
- [x] 课件点页翻页；底栏去掉翻页/播放/三个 chip；独立问答框（history + 「问」旁切换展开/收起）  
- [ ] 错题回流 / 题库加量打磨；蒙对题仅能星标，未做「手动加入错题库」  
- [ ] X 系列短片（拖概率翻转加料）可选  
- [ ] 加载态 G12 是否常播：暂未强制接入  

**刻意二期**：全程云口型实时驱动、Chroma、内嵌原始 pptx 编辑器、DEA 完整 CCR / 目标规划单纯形、正式上云。

**小债**：请求日志；`README` 可能过时；看打包页须先 `npm run build` 再开 `8001`（开发看 `5173`）；端口占用清 `8001`/`5173`。贝叶斯 `post` / `post2` 未挂两屏；AHP 教案矩阵 CR 偏高（原表如此）；`修复报告-简版.md` / `CaseLab` 壳仍可能出现历史名「实验台」「实验进度」。案例段 walkthrough 口播未按同一语气重写。答疑发给模型仍只带最近 6 条。浏览器 `speechSynthesis` 仅作非 preferCloud 路径兜底（课件/答疑已关掉）。idle 合成脚本与源 jpg 仍可能只在本地。

---

## 7. 接手 15 分钟

1. 起后端 `8001 --reload` + 前端；打开应是**宣传页**（全身像铺满画框、无顶黑边）→「登录学习」→ `demo/demo123`；看 `/health` 的 `llm_configured` / `tts_configured`。  
2. 首页：**无「首页」顶栏白带**；大标题是「决策理论与方法」；右侧问候为首帧静态、点按钮再听；鞋与发顶基本完整、尽量无豆包水印；提问框可贴图进答疑；侧栏按钮折叠。复习页打开「课程脑图」应能点进学习台；错题可删、可星标。  
3. 从目录进第二讲：应自动先播 `L2A` 再 TTS；浮层保持竖窗、**不要**自动弹出字幕栏。固定稿走 `/tts/desk_map` + `/tts/file`。**顶栏切到案例/决策现场应立刻停讲解再播新段**。  
4. 浮层：默认花边竖窗在右下（可拖；待命眨眼）；TTS 无短片时应捧书；短片结束切读书/待命有遮挡过渡。点竖窗才出功能栏和字幕；右上「播放/停止」；`○` 收回竖窗，`×` 关闭为小球并停播。展开后面板字幕可滚动看全文；在面板里提问后字幕应换成回答，不要仍停在开场白/课件句。  
5. 进课件第 1 页应几乎马上出声（本地 wav）。点课件应翻页（左侧约 1/5 回上一页）。**从第 1 页直接点缩略图到第 20 页**：应立刻讲第 20 页。底栏无翻页/播放/三个 chip，只留提问框；提问后对话框在输入框上方展开，**不替换**口播字幕。「问」旁按钮在展开/收起之间切换。字幕栏可改倍速；正上方箭头能收起整栏，底边箭头拉回。轮盘默认鼠标，画一笔再切回鼠标应不再画；截图应飘「已记入我的标注」并出现在「我的标注」。  
6. 打开答疑空间应播 `G03`；贴一张课件截图提问应出识图讲解且用知知音色、首句较快开口；底部建议应跟右侧相关讲次相关。右侧栏标题是「相关讲次」，点 `›` 应收成窄条、主区变宽。回答里**不应**再出现「[3]」这类出处编号。答疑说到一半回首页应立刻停答疑口播再播首页问候。看 8001 若旧 UI，先 `npm run build` 再 Ctrl+F5。  
7. 可选：`/tts/preview` 听芊悦语速。  
8. 中期优先 Todolist **B6**（录屏 + 一页纸）；大改看 [`docs/产品回正落地方案.md`](docs/产品回正落地方案.md)。

有冲突时：**可运行代码与 Todolist > 本 HANDOFF > 开题文档 > 过时 README**。
