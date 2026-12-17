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
        <span class="brand-mark" aria-hidden="true">知</span>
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
          <p class="eyebrow">决策理论与方法 <b>/</b> AI 学习搭子</p>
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
            <span class="available">知知 · 学习搭子</span>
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
.landing { min-height: 100dvh; background: var(--bg); }
.landing-header nav, .hero-actions { display: flex; gap: clamp(12px, 2vw, 28px); align-items: center; }
button, a { display: inline-flex; align-items: center; justify-content: center; gap: 8px; min-height: 44px; font-size: .9375rem; font-weight: 600; }
button { padding: 0 20px; border: 1px solid var(--control-line); border-radius: var(--radius); background: transparent; }
.nav-learn { color: var(--text); }
.hero {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(244px, 32%);
  align-items: center;
  gap: clamp(24px, 4vw, 64px);
  padding-block: clamp(32px, 4vw, 48px);
}
.eyebrow, .available { display: flex; align-items: center; gap: 8px; font-weight: 600; margin: 0; }
.eyebrow { color: var(--muted); font-size: .875rem; }
.eyebrow b { color: var(--muted); font-weight: 400; }
h1 { margin: 18px 0 20px; font: 700 var(--title-size) / var(--title-leading) var(--heading); }
em { color: var(--primary); font-style: normal; }
.lead { font-size: 1.0625rem; line-height: 1.85; color: var(--text); margin: 0; max-width: 34em; }
.hero-actions { flex-wrap: wrap; margin-top: 32px; }
.primary { min-height: 48px; padding-inline: 24px; background: var(--primary); color: #fff; border-color: transparent; font-size: 1rem; }
.inline-link { color: var(--primary); }
.hero-art { margin: 0; padding-left: clamp(24px, 3.6vw, 48px); border-left: 1px solid var(--border); }
.hero-portrait { height: clamp(232px, 22vw, 300px); }
.hero-portrait img { display: block; width: auto; max-width: 100%; height: 100%; margin-inline: auto; object-fit: contain; }
figcaption { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 4px; padding-block: 14px; border-top: 1px solid var(--border); color: var(--muted); font-size: .875rem; }
.available { color: var(--ink); }
.features { display: grid; grid-template-columns: 1fr 2fr; column-gap: 32px; border-top: 1px solid var(--border); padding-block: 36px; }
h2 { margin: 8px 0 24px; font-size: 1.5rem; }
.feature-list { list-style: none; margin: 0; padding: 0; }
.feature-list li { display: flex; gap: 20px; align-items: baseline; }
.feature-list li + li { margin-top: 18px; padding-top: 18px; border-top: 1px solid var(--border); }
.step { color: var(--muted); flex: none; font-size: .9375rem; font-weight: 500; }
h3 { margin: 0 0 6px; font-size: 1.125rem; }
.feature-list p { margin: 0; color: var(--text); line-height: 1.75; }
.landing-footer { border-top: 1px solid var(--border); border-bottom: 0; color: var(--muted); font-size: .875rem; }
.footer-login { padding: 0; border: 0; color: var(--primary); }
@media (hover: hover) and (pointer: fine) {
  .primary:hover { background: var(--primary-hover); }
  .outline:hover { background: var(--primary-soft); color: var(--primary); border-color: var(--primary); }
  a:hover, .footer-login:hover { color: var(--primary-hover); text-decoration: underline; text-underline-offset: 4px; }
}
.primary:active { background: var(--primary-down); }
@media (max-width: 780px) {
  .hero { grid-template-columns: minmax(0, 1fr); gap: 32px; }
  .desktop-break { display: none; }
  .hero-art { width: min(100%, 380px); margin-inline: auto; padding: 0; border: 0; }
  .hero-portrait { height: 252px; }
  .features { grid-template-columns: minmax(0, 1fr); padding-block: 24px; }
  .hero-actions { margin-top: 24px; }
}
@media (max-width: 540px) {
  .landing-header nav { gap: 10px; }
  .landing-header button { padding-inline: 10px; }
  .hero-actions button { padding-inline: 16px; }
  .lead { font-size: 1rem; }
  .eyebrow, .inline-link, .landing-header a, figcaption { font-size: .875rem; }
  .hero-art { padding-inline: 12px; }
  .landing-footer { flex-direction: column-reverse; align-items: start; }
}
</style>
