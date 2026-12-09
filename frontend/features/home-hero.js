const slides = [
  ["在这座城，<br>给自己一个家。", "找一间能好好休息，也能好好生活的房子。", "living"],
  ["把日子，<br>过成喜欢的样子。", "有地方晒太阳，有空间做一顿晚饭。", "warm"],
  ["搬一次家，<br>离想要的生活更近。", "从熟悉的街区和合适的预算开始找。", "bright"],
];

export function homeHero() {
  return `<section class="home-hero" aria-roledescription="轮播" aria-label="寓见寄语">
    <h1 class="home-sr">寓见房屋租赁</h1>
    <div class="home-hero-track">
      ${slides.map(([title, copy, image], index) => `<div class="home-slide${index === 0 ? " is-shown" : ""}" aria-hidden="${index !== 0}">
        <div class="home-slide-copy"><p class="home-slide-title">${title}</p><p class="home-slide-note">${copy}</p></div>
        <img src="./assets/${image}.jpg" alt="" ${index === 0 ? 'fetchpriority="high"' : 'decoding="async"'}>
      </div>`).join("")}
    </div>
    <div class="home-hero-controls">
      <button type="button" class="home-rotation" aria-label="暂停自动轮播"><span aria-hidden="true">Ⅱ</span></button>
      ${slides.map((_, index) => `<button type="button" class="home-dot" aria-label="显示第 ${index + 1} 条标语" aria-pressed="${index === 0}"></button>`).join("")}
    </div>
    <span class="home-sr" aria-live="polite"></span>
  </section>`;
}

export function mountHomeHero(hero) {
  const panels = [...hero.querySelectorAll(".home-slide")];
  const dots = [...hero.querySelectorAll(".home-dot")];
  const rotation = hero.querySelector(".home-rotation");
  const status = hero.querySelector(".home-sr");
  const motion = matchMedia("(prefers-reduced-motion: reduce)");
  const controller = new AbortController();
  const options = { signal: controller.signal };
  let current = 0;
  let playing = !motion.matches;
  let hovered = false;
  let timer;

  function show(index, announce = false) {
    panels[current].classList.remove("is-shown");
    panels[current].setAttribute("aria-hidden", "true");
    dots[current].setAttribute("aria-pressed", "false");
    current = index;
    panels[current].classList.add("is-shown");
    panels[current].setAttribute("aria-hidden", "false");
    dots[current].setAttribute("aria-pressed", "true");
    if (announce) status.textContent = slides[current][0].replace("<br>", " ");
  }

  function schedule() {
    clearTimeout(timer);
    rotation.setAttribute("aria-label", playing ? "暂停自动轮播" : "播放自动轮播");
    rotation.firstElementChild.textContent = playing ? "Ⅱ" : "▶";
    if (playing && !hovered && !document.hidden) {
      timer = setTimeout(() => {
        show((current + 1) % panels.length);
        schedule();
      }, 6500);
    }
  }

  function pause() {
    playing = false;
    schedule();
  }

  let pointerPlaying;
  rotation.addEventListener("pointerdown", () => { pointerPlaying = playing; }, options);
  rotation.addEventListener("pointercancel", () => { pointerPlaying = undefined; }, options);
  rotation.addEventListener("click", event => {
    playing = !(event.detail && pointerPlaying !== undefined ? pointerPlaying : playing);
    pointerPlaying = undefined;
    schedule();
  }, options);
  dots.forEach((dot, index) => dot.addEventListener("click", () => {
    pause();
    show(index, true);
  }, options));
  hero.addEventListener("focusin", pause, options);
  hero.addEventListener("pointerenter", event => {
    if (event.pointerType === "mouse") { hovered = true; schedule(); }
  }, options);
  hero.addEventListener("pointerleave", () => { hovered = false; schedule(); }, options);
  motion.addEventListener("change", event => { if (event.matches) pause(); }, options);
  document.addEventListener("visibilitychange", schedule, options);
  schedule();
  return () => { clearTimeout(timer); controller.abort(); };
}
