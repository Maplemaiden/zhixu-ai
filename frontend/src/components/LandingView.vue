<script setup>
/**
 * 宣传页：只介绍产品，不嵌表单。
 * 登录入口两处（顶栏 + 首屏主按钮），点击后由父组件切换到登录页。
 */
defineEmits(["login"]);

const features = [
  { no: "01", title: "跟着课程学", desc: "以讲次为线索，先听讲解，再看案例对照教材规则。" },
  { no: "02", title: "决策现场：你来拍板", desc: "期望值、不确定型、多属性排序都走 Solver，先自己选一次。" },
  { no: "03", title: "有疑问就问", desc: "卡住的概念直接问知知，做错的题下次回来复盘。" },
];
</script>

<template>
  <div class="landing">
    <a class="skip" href="#landing-main">跳至主要内容</a>

    <header class="landing-header shell">
      <span class="brand" aria-label="知知">
        <span class="brand-mark" aria-hidden="true"><i /><i /></span>
        <span>知知<small> ZHI ZHI</small></span>
      </span>
      <nav aria-label="宣传页导航">
        <a class="nav-learn" href="#features">认识知知</a>
        <button class="outline" type="button" @click="$emit('login')">
          登录 <span aria-hidden="true">↗</span>
        </button>
      </nav>
    </header>

    <main id="landing-main">
      <section class="hero shell" aria-labelledby="headline">
        <div class="hero-copy">
          <p class="eyebrow"><span aria-hidden="true" /> 决策理论与方法 <b>/</b> AI 学习搭子</p>
          <h1 id="headline">让难懂的决策理论，<br /><em>一步步学明白。</em></h1>
          <p class="lead">
            按讲听讲解、进决策现场拍板、做题追问，都在同一套学习台里。<br class="desktop-break" />数字由程序算，知知只负责把步骤讲清楚。
          </p>
          <div class="hero-actions">
            <button class="primary" type="button" @click="$emit('login')">
              登录学习 <span aria-hidden="true">↗</span>
            </button>
            <a class="inline-link" href="#features">先看看怎么学 <span aria-hidden="true">↓</span></a>
          </div>
        </div>

        <figure class="hero-art">
          <div class="hero-portrait">
            <img
              src="/avatar/zhizhi-fullbody.png?v=2"
              width="1080"
              height="1548"
              alt="知知全身像，决策理论学习搭子"
            />
          </div>
          <figcaption>
            <span class="available"><i aria-hidden="true" /> 知知 · 学习搭子</span>
            <span>随时听你提问</span>
          </figcaption>
        </figure>
      </section>

      <section id="features" class="features shell" aria-labelledby="features-title">
        <div class="section-head">
          <p class="section-kicker">THE LEARNING LOOP</p>
          <h2 id="features-title">从听懂，到真的会用。</h2>
        </div>
        <ol class="feature-list">
          <li v-for="f in features" :key="f.no">
            <span class="step">{{ f.no }}</span>
            <div>
              <h3>{{ f.title }}</h3>
              <p>{{ f.desc }}</p>
            </div>
          </li>
        </ol>
      </section>
    </main>

    <footer class="landing-footer shell">
      <span>知知 · 决策理论与方法学习空间</span>
      <div class="footer-links">
        <button class="footer-login" type="button" @click="$emit('login')">已准备好？去登录 <span aria-hidden="true">↗</span></button>
      </div>
    </footer>
  </div>
</template>

<style scoped>
.landing {
  --primary: #6658df;
  --primary2: #8b7cf5;
  --primary-soft: #f0edff;
  --ink: #20243a;
  --text: #41475e;
  --muted: #5f6781;   /* 在 #f7f8fd 上是 5.2:1，比 #6b7290 的 4.46 更稳 */
  --line: #e8eaf3;
  --sans-mono: ui-monospace, Consolas, monospace;
  min-height: 100svh;
  display: flex;
  flex-direction: column;
  /* 顶部一层淡紫光晕，整体仍是浅底，避免整页发暗 */
  background:
    radial-gradient(ellipse 90% 46% at 50% 0%, #e9eaff 0%, transparent 62%),
    #f7f8fd;
  color: var(--ink);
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
  background: var(--primary);
  color: #fff;
  border-radius: 0 0 8px 0;
  z-index: 10;
}
.skip:focus {
  left: 0;
}
.landing a:focus-visible,
.landing button:focus-visible {
  outline: 3px solid var(--primary);
  outline-offset: 2px;
}
.landing-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  min-height: 82px;
  border-bottom: 1px solid var(--line);
}
.brand {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  font-weight: 800;
  letter-spacing: -0.02em;
  color: var(--ink);
}
.brand small {
  font-size: 10px;
  font-weight: 650;
  letter-spacing: 0.14em;
  color: var(--muted);
}
.brand-mark {
  display: inline-grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 3px;
  width: 34px;
  height: 34px;
  padding: 7px;
  border-radius: 10px;
  background: var(--primary);
}
.brand-mark i {
  display: block;
  border-radius: 2px;
  background: #fff;
}
.landing-header nav {
  display: flex;
  align-items: center;
  gap: 30px;
}
.nav-learn,
.inline-link,
.footer-login {
  font-size: 14px;
  font-weight: 640;
  color: var(--text);
  background: none;
  border: 0;
  padding: 0;
  cursor: pointer;
}
.nav-learn:hover,
.inline-link:hover,
.footer-login:hover {
  color: var(--primary);
}
.outline {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 12px;
  min-height: 44px;
  padding: 0 16px;
  border: 1px solid #dfe1ee;
  border-radius: 10px;
  background: #fff;
  color: var(--ink);
  font-size: 14px;
  font-weight: 680;
  white-space: nowrap;
  cursor: pointer;
}
.outline:hover {
  background: var(--primary-soft);
  border-color: #cfc8f5;
  color: var(--primary);
}
.hero {
  display: grid;
  /* 右侧留给竖版全身像，左文右图 */
  grid-template-columns: minmax(0, 1.15fr) minmax(260px, 0.72fr);
  align-items: center;
  gap: clamp(28px, 5.3vw, 64px);
  padding-block: clamp(48px, 6.3vw, 96px) clamp(45px, 5vw, 74px);
}
.eyebrow {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 9px;
  color: var(--text);
  font-size: 12px;
  font-weight: 640;
  letter-spacing: 0.11em;
  margin: 0;
}
.eyebrow span {
  display: inline-block;
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--primary);
}
.eyebrow b {
  font-weight: 400;
  color: #9aa0bb;
}
.hero h1 {
  font-size: clamp(31px, 4.55vw, 66px);
  letter-spacing: -0.058em;
  line-height: 1.19;
  margin: 20px 0;
  color: var(--ink);
}
.hero h1 em {
  font-style: normal;
  color: var(--primary);
}
.lead {
  color: var(--muted);
  font-size: clamp(15px, 1.35vw, 18px);
  line-height: 1.85;
  max-width: 36em;
  margin: 0;
}
.hero-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px 26px;
  margin-top: 29px;
}
.primary {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 12px;
  min-height: 54px;
  padding: 0 20px;
  border: 1px solid transparent;
  border-radius: 10px;
  background: var(--primary);
  color: #fff;
  font-size: 14px;
  font-weight: 680;
  cursor: pointer;
  box-shadow: 0 10px 24px rgba(102, 88, 223, 0.22);
}
.primary:hover {
  background: #5246c4;
}
.inline-link {
  display: inline-flex;
  align-items: center;
  min-height: 44px;
  color: #5448b8;
}
.hero-art {
  min-width: 0;
  max-width: 360px;
  margin: 0 auto;
  overflow: hidden;
  border: 1px solid var(--line);
  border-radius: 22px;
  background: #fff;
  box-shadow: 0 18px 45px rgba(32, 36, 58, 0.07);
}
.hero-portrait {
  /* 竖版全身像：铺满画框，不露出原片顶黑边和底下水印 */
  aspect-ratio: 9 / 14;
  background: linear-gradient(180deg, #e8d7f4 0%, #dcc8ef 100%);
  overflow: hidden;
}
.hero-art img {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: cover;
  object-position: center 46%;
}
.hero-art figcaption {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  min-height: 46px;
  padding: 10px 17px;
  border-top: 1px solid #eceef5;
  font-size: 12px;
  color: var(--muted);
}
.available {
  font-weight: 650;
  color: var(--ink);
}
.available i {
  display: inline-block;
  width: 7px;
  height: 7px;
  margin-right: 4px;
  border-radius: 50%;
  background: var(--primary);
  box-shadow: 0 0 0 3px rgba(102, 88, 223, 0.14);
}
.features {
  border-top: 1px solid var(--line);
  padding-block: 29px 49px;
  scroll-margin-top: 12px;
}
.section-head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: 7px 15px;
  margin-bottom: 20px;
}
.section-kicker {
  font-family: var(--sans-mono);
  font-size: 11px;
  font-weight: 730;
  letter-spacing: 0.13em;
  color: #5b4fc4;
  margin: 0;
}
.section-head h2 {
  font-size: clamp(20px, 2vw, 28px);
  letter-spacing: -0.03em;
  margin: 0;
  color: var(--ink);
}
.feature-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
}
.feature-list li {
  display: grid;
  grid-template-columns: 40px minmax(0, 1fr);
  align-items: start;
  gap: 13px;
  padding: 17px;
  border: 1px solid var(--line);
  border-radius: 13px;
  background: #fff;
  box-shadow: 0 6px 18px rgba(32, 36, 58, 0.04);
}
.step {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 40px;
  height: 40px;
  border: 1px solid #ddd8fa;
  border-radius: 9px;
  background: var(--primary-soft);
  color: #5b4fc4;
  font: 700 13px / 1 var(--sans-mono);
  line-height: 1;
  font-variant-numeric: tabular-nums;
}
.feature-list h3 {
  font-size: 15px;
  margin: 1px 0 5px;
  color: var(--ink);
}
.feature-list p {
  color: var(--muted);
  font-size: 13px;
  line-height: 1.65;
  margin: 0;
}
.landing-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  padding-block: 14px 23px;
  border-top: 1px solid var(--line);
  color: var(--muted);
  font-size: 12px;
}
.footer-links {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0 20px;
}
.footer-login {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-height: 44px;
  color: #5448b8;
  font-size: 12px;
}

@media (max-width: 940px) {
  .shell {
    width: calc(100% - 64px);
  }
  .desktop-break {
    display: none;
  }
  .hero {
    gap: 28px;
  }
  .feature-list li {
    padding: 13px;
    gap: 10px;
  }
}
@media (max-width: 720px) {
  .shell {
    width: calc(100% - 40px);
  }
  .landing-header {
    min-height: 68px;
  }
  .nav-learn {
    display: none;
  }
  .hero {
    grid-template-columns: 1fr;
    padding-block: 32px;
    gap: 24px;
  }
  .hero h1 {
    font-size: clamp(27px, 8.4vw, 52px);
    margin-block: 14px;
  }
  .hero-actions {
    margin-top: 18px;
    gap: 8px 18px;
  }
  .primary {
    min-height: 48px;
  }
  .hero-art {
    max-width: 300px;
  }
  .hero-portrait {
    aspect-ratio: 9 / 13;
  }
  .feature-list {
    grid-template-columns: 1fr;
    gap: 8px;
  }
  .features {
    padding-block: 21px 29px;
  }
  .section-head {
    margin-bottom: 14px;
  }
}
@media (max-width: 350px) {
  .shell {
    width: calc(100% - 28px);
  }
  .brand small {
    display: none;
  }
  .eyebrow {
    letter-spacing: 0.05em;
  }
  .hero h1 {
    font-size: clamp(22px, 8.4vw, 29px);
  }
}
</style>
