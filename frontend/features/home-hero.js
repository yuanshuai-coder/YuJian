const slides = [
  ["在这座城，<br>给自己一个家。", "找一间能好好休息，也能好好生活的房子。", "living"],
  ["把日子，<br>过成喜欢的样子。", "有地方晒太阳，有空间做一顿晚饭。", "warm"],
  ["搬一次家，<br>离想要的生活更近。", "从熟悉的街区和合适的预算开始找。", "bright"],
];

export function homeHero() {
  return `<section class="home-hero" aria-label="寓见寄语">
    <h1 class="home-sr">寓见房屋租赁</h1>
    <div class="home-hero-track">
      ${slides.map(([title, copy, image], index) => `<div class="home-slide${index === 0 ? " is-shown" : ""}" aria-hidden="${index !== 0}">
        <div class="home-slide-copy"><p class="home-slide-title">${title}</p><p class="home-slide-note">${copy}</p></div>
        <img src="./assets/${image}.jpg" alt="" ${index === 0 ? 'fetchpriority="high"' : 'decoding="async"'}>
      </div>`).join("")}
    </div>
  </section>`;
}

export function mountHomeHero(hero) {
  const panels = [...hero.querySelectorAll(".home-slide")];
  const motion = matchMedia("(prefers-reduced-motion: reduce)");
  let current = 0;
  const timer = setInterval(() => {
    if (document.hidden || motion.matches) return;
    panels[current].classList.remove("is-shown");
    panels[current].setAttribute("aria-hidden", "true");
    current = (current + 1) % panels.length;
    panels[current].classList.add("is-shown");
    panels[current].setAttribute("aria-hidden", "false");
  }, 6500);
  return () => clearInterval(timer);
}
