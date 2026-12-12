import { api } from "../api.js";

const windowMs = 60000;
const intervalMs = 1000;
const colors = ["#35634c", "#285b9b"];
const charts = [
  { title: "CPU 使用率", percent: true, series: [["cpu_percent", "CPU"]] },
  { title: "内存使用率", percent: true, series: [["memory_percent", "内存"]] },
  { title: "磁盘空间使用率", percent: true, series: [["disk_percent", "系统卷"]] },
  { title: "磁盘吞吐量", series: [["disk_read_bps", "读取"], ["disk_write_bps", "写入"]] },
  { title: "网络吞吐量", series: [["network_receive_bps", "接收"], ["network_send_bps", "发送"]] },
];

export function hostMonitor() {
  return `<section id="host-monitor" class="host-monitor" aria-labelledby="host-monitor-title">
    <div class="host-monitor-head"><div><h2 id="host-monitor-title">主机资源监控</h2>
    <p class="muted">每秒更新 · 最近 60 秒 · 网络统计为 API 运行环境可见的网卡流量</p></div>
    <p data-monitor-status role="status" class="muted">正在采样…</p></div>
    <div class="grid monitor-grid">${charts.map(({ title, series }) => `<article class="panel monitor-chart">
      <h3>${title}</h3><div class="monitor-values">${series.map(([, label], index) =>
        `<span class="monitor-series series-${index}">${label} <strong>—</strong></span>`).join("")}</div>
      <canvas aria-hidden="true"></canvas><div class="monitor-scale muted"><span>60 秒前</span><span>现在</span></div>
    </article>`).join("")}</div></section>`;
}

function pretty(value, percent) {
  if (!Number.isFinite(value)) return "—";
  if (percent) return `${value.toFixed(1)}%`;
  if (value >= 1048576) return `${(value / 1048576).toFixed(1)} MiB/s`;
  return `${(value / 1024).toFixed(1)} KiB/s`;
}

function draw(canvas, samples, { series, percent }) {
  const { width, height } = canvas.getBoundingClientRect();
  if (!width || !height) return;
  const ratio = window.devicePixelRatio || 1;
  canvas.width = Math.round(width * ratio);
  canvas.height = Math.round(height * ratio);
  const context = canvas.getContext("2d");
  context.scale(ratio, ratio);
  const left = 66, top = 9, right = width - 6, bottom = height - 9;
  if (right <= left) return;
  const maximum = percent ? 100 : 2 ** Math.ceil(Math.log2(Math.max(1024,
    ...samples.flatMap(sample => series.map(([key]) => sample[key] ?? 0)))));
  context.font = "11px system-ui";
  context.fillStyle = "#616b63";
  context.strokeStyle = "#d9ded8";
  for (const fraction of [0, 0.5, 1]) {
    const y = bottom - fraction * (bottom - top);
    context.fillText(pretty(maximum * fraction, percent), 0, y + 4, left - 4);
    context.beginPath();
    context.moveTo(left, y);
    context.lineTo(right, y);
    context.stroke();
  }
  const newest = samples.at(-1)?.sampled_at;
  series.forEach(([key], index) => {
    context.strokeStyle = context.fillStyle = colors[index];
    context.lineWidth = 2;
    context.beginPath();
    let previous = null;
    for (const sample of samples) {
      const value = sample[key];
      if (!Number.isFinite(value)) { previous = null; continue; }
      const x = right - (right - left) * (newest - sample.sampled_at) / windowMs;
      const y = bottom - (bottom - top) * value / maximum;
      if (previous === null || sample.sampled_at - previous > 2500) context.moveTo(x, y);
      else context.lineTo(x, y);
      previous = sample.sampled_at;
    }
    context.stroke();
    const last = samples.at(-1)?.[key];
    if (Number.isFinite(last)) {
      context.beginPath();
      context.arc(right, bottom - (bottom - top) * last / maximum, 2.5, 0, 2 * Math.PI);
      context.fill();
    }
  });
}

export function mountHostMonitor(root) {
  const status = root.querySelector("[data-monitor-status]");
  const cards = [...root.querySelectorAll(".monitor-chart")];
  const canvases = cards.map(card => card.querySelector("canvas"));
  const values = cards.map(card => [...card.querySelectorAll("strong")]);
  const controller = new AbortController();
  const redraw = () => canvases.forEach((canvas, index) => draw(canvas, samples, charts[index]));
  let samples = [];
  let pending = false;
  const observer = new ResizeObserver(redraw);
  canvases.forEach(canvas => observer.observe(canvas));

  async function refresh() {
    if (pending || document.hidden) return;
    pending = true;
    try {
      const history = await api("/admin/host-metrics", { signal: controller.signal });
      samples = history.samples;
      const sample = samples.at(-1);
      charts.forEach(({ series, percent }, index) => series.forEach(([key], line) => {
        values[index][line].textContent = pretty(sample?.[key], percent);
      }));
      redraw();
      const message = history.stale ? "等待服务器采样…" : "实时采样中";
      if (status.textContent !== message) status.textContent = message;
    } catch {
      if (!controller.signal.aborted && status.textContent !== "采集暂不可用，正在重试…") {
        status.textContent = "采集暂不可用，正在重试…";
      }
    } finally { pending = false; }
  }

  refresh();
  const timer = setInterval(refresh, intervalMs);
  document.addEventListener("visibilitychange", refresh);
  return () => {
    clearInterval(timer);
    document.removeEventListener("visibilitychange", refresh);
    controller.abort();
    observer.disconnect();
  };
}
