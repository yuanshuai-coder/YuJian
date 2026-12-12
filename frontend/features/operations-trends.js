import { escape as e, money } from "../ui.js";

const series = [
  ["listings", "新上架房源", "套"], ["appointments", "新增预约", "笔"],
  ["contracts", "新确认合同", "份"], ["amount", "每日交易额", "元"],
];
const shortMoney = new Intl.NumberFormat("zh-CN", { notation: "compact", maximumFractionDigits: 1 });

function axisMaximum(maximum, currency) {
  const unit = currency ? 10 ** Math.floor(Math.log10(Math.max(1, maximum / 4))) : 1;
  return Math.max(4, Math.ceil(maximum / (4 * unit)) * 4 * unit);
}

function chart(rows, [key, label, unit]) {
  const currency = key === "amount";
  const format = value => currency ? money(value) : `${value} ${unit}`;
  const days = rows.map(row => ({ date: row.day, value: Number(row[key]) }));
  const maximum = Math.max(0, ...days.map(day => day.value));
  const scale = axisMaximum(maximum, currency);
  const selected = days.findLastIndex(day => day.value > 0);
  const active = selected === -1 ? days.length - 1 : selected;
  const detail = day => `${day.date} · ${label} ${format(day.value)}`;
  return `<article class="panel trend-chart" data-series="${key}" aria-labelledby="trend-title-${key}">
    <div class="trend-card-head"><div><h3 id="trend-title-${key}">${label}</h3>
      ${currency ? '<p class="muted">按已登记收款统计</p>' : ""}</div>
      <p class="trend-period-total" aria-label="所选周期合计"><span>周期合计</span>
        <strong>${format(days.reduce((total, day) => total + day.value, 0))}</strong></p></div>
    <div class="trend-plot" style="--days:${Math.max(1, days.length)}">
      <span class="trend-unit">${unit}</span>
      <div class="trend-axis" aria-hidden="true">${[1,.75,.5,.25,0].map(fraction =>
        `<span>${currency ? shortMoney.format(scale * fraction) : scale * fraction}</span>`).join("")}</div>
      <div class="trend-groups">${days.map((day, index) => {
        const tick = days.length <= 7 || index % 6 === 0 || index === days.length - 1;
        const title = e(detail(day));
        return `<button type="button" class="trend-day" aria-label="${title}" title="${title}" aria-pressed="${index === active}">
          <span class="trend-bars" aria-hidden="true">${day.value > 0 ? `<span style="--bar-height:${100 * day.value / scale}%"></span>` : ""}</span>
          ${tick ? `<time datetime="${e(day.date)}">${e(day.date.slice(5).replace("-", "/"))}</time>` : ""}</button>`;
      }).join("")}</div>
      ${maximum === 0 ? '<p class="trend-empty">所选周期内暂无记录</p>' : ""}
    </div>
    <p class="trend-selected" aria-live="polite">${days[active] ? e(detail(days[active])) : ""}</p>
  </article>`;
}

export function dailyBars(rows) {
  return `<section class="business-trend" aria-labelledby="daily-trend-title">
    <h2 id="daily-trend-title">每日业务趋势</h2>
    <div class="trend-charts">${series.map(metric => chart(rows, metric)).join("")}</div>
  </section>`;
}

export function mountDailyBars(root) {
  root.addEventListener("click", event => {
    const day = event.target.closest(".trend-day");
    if (!day) return;
    const card = day.closest(".trend-chart");
    card.querySelector('.trend-day[aria-pressed="true"]')?.setAttribute("aria-pressed", "false");
    day.setAttribute("aria-pressed", "true");
    card.querySelector(".trend-selected").textContent = day.getAttribute("aria-label");
  });
}
