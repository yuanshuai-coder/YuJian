import { api } from "../api.js";
import { $, escape as e, money, panel } from "../ui.js";
import { dateText, head, nowDate } from "../view-state.js";

const businessMetrics = [["当前在架房源", "listed_now"], ["正式预约", "appointments"],
  ["双方确认合同", "contracts"], ["业务对话", "conversations"]];
const ranges = {};

function dateRange(scope) {
  const current = ranges[scope] || {start:nowDate(), end:nowDate()};
  return { query:new URLSearchParams(current), form:`<form class="panel row workbench-range" data-range="${scope}">
    <label>开始日期<input type="date" name="start" value="${e(current.start)}" required></label>
    <label>结束日期<input type="date" name="end" value="${e(current.end)}" required></label>
    <button type="submit" class="primary">查询</button></form>` };
}

export function mountWorkbenchRange(root, render) {
  const form = $("[data-range]", root);
  if (!form) return;
  form.onsubmit = event => {
    event.preventDefault();
    const { start, end } = Object.fromEntries(new FormData(form));
    const endField = form.elements.end;
    if (start > end || Date.parse(end) - Date.parse(start) > 366 * 86400000) {
      endField.setCustomValidity("请选择有效日期，开始和结束最多相差 366 天。");
      endField.reportValidity();
      return;
    }
    ranges[form.dataset.range] = { start, end };
    render();
  };
  form.oninput = () => form.elements.end.setCustomValidity("");
}

function metrics(data, amounts = []) {
  return `<div class="grid workbench-metrics">${businessMetrics.map(([label,key]) =>
    panel(label, `<p class="money">${Number(data[key])}</p>`)).join("")}${amounts.map(([label,key]) =>
    panel(label, `<p class="money">${money(data[key])}</p>`)).join("")}</div>`;
}

function quickLinks(links) {
  return `<nav class="panel workbench-links" aria-label="运营快捷入口">${links.map(([route,label]) =>
    `<a href="#${route}">${label}</a>`).join("")}</nav>`;
}

function trend(rows) {
  const maximum = Math.max(1, ...rows.flatMap(row => [Number(row.receipts), Number(row.refunds)]));
  return panel("每日模拟资金趋势", `<div class="workbench-scroll"><table class="workbench-table">
    <thead><tr><th scope="col">日期</th><th scope="col">收款</th><th scope="col">退款</th></tr></thead>
    <tbody>${rows.map(row => `<tr><th scope="row">${e(row.day)}</th>${["receipts","refunds"].map(key =>
      `<td><meter aria-label="${key === "receipts" ? "收款" : "退款"}" min="0" max="${maximum}" value="${Number(row[key])}"></meter>${money(row[key])}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`);
}

export async function operatorOverview() {
  const {query, form} = dateRange("operations");
  const [data, daily] = await Promise.all([api(`/ops/business-summary?${query}`), api(`/ops/business-summary/trend?${query}`)]);
  return head("运营工作台", "查看经营数据和处理日常运营业务。", `<a href="/api/ops/business-summary/export?${e(query)}" download>导出 CSV</a>`)
    +quickLinks([["audit","审核待办"],["reports","举报处理"],["support","客服工单"],["announcements","公告管理"],["payments","资金流水"]])
    +form+metrics(data,[["模拟收款","receipts"],["模拟退款","refunds"]])+trend(daily);
}

export async function adminOverview() {
  const {query, form} = dateRange("adminOverview");
  const [data, health] = await Promise.all([api(`/admin/system-overview?${query}`), api("/health").catch(() => null)]);
  const host = data.host_metrics_status === "not_configured" ? "主机资源监控尚未接入。" : e(data.host_metrics_status);
  return head("系统总览", "按日期查看系统业务指标。")+form+metrics(data)+panel("系统状态", health
    ? `<p>MySQL ${health.mysql === "up" ? "正常" : "异常"} · Redis ${health.redis === "up" ? "正常" : "异常"}</p><p>${host}</p>`
    : `<p>当前无法读取依赖健康状态。</p><p>${host}</p>`);
}

export async function payments(pageNumber) {
  const page = Number.isInteger(pageNumber) && pageNumber > 0 ? pageNumber : 1;
  const {items, total, page_size:pageSize} = await api(`/ops/payment-transactions?page=${page}`);
  return head("资金流水", `模拟收款与退款，共 ${Number(total)} 条。`)+panel("流水明细", items.length
    ? `<div class="workbench-scroll"><table class="workbench-table"><thead><tr>${["业务单号","方向","金额","合同 / 账单","发生时间"].map(label => `<th scope="col">${label}</th>`).join("")}</tr></thead><tbody>
       ${items.map(row => `<tr><th scope="row">${e(row.biz_no)}</th><td>${row.txn_type === "receipt" ? "收款" : "退款"}</td>
       <td>${money(row.amount)}</td><td>#${e(row.contract_id)} / #${e(row.bill_id)}</td><td>${e(dateText(row.occurred_at))}</td></tr>`).join("")}</tbody></table></div>`
    : "<p>暂无流水记录。</p>", `${page > 1 ? `<a href="#payments/${page-1}">上一页</a>` : ""}${page*pageSize < total ? `<a href="#payments/${page+1}">下一页</a>` : ""}`);
}
