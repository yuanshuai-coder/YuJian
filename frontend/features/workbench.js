import { api } from "../api.js";
import { $, escape as e, money, panel } from "../ui.js";
import { dateText, head, nowDate } from "../view-state.js";
import { hostMonitor } from "./host-monitor.js";
import { dailyBars } from "./operations-trends.js";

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

function metrics(data) {
  return `<div class="grid workbench-metrics">${businessMetrics.map(([label,key]) =>
    panel(label, `<p class="money">${Number(data[key])}</p>`)).join("")}</div>`;
}

export async function operatorOverview(query) {
  const days = query.get("days") === "30" ? 30 : 7;
  const rows = await api(`/ops/business-summary/daily?days=${days}`);
  const controls = `<nav class="trend-period" aria-label="统计周期">${[7, 30].map(period =>
    `<a href="#operations?days=${period}"${period === days ? ' aria-current="page"' : ""}>近 ${period} 天</a>`).join("")}</nav>`;
  return head("运营工作台", "", `${controls}<a href="/api/ops/business-summary/export?days=${days}" download>导出数据</a>`)
    +dailyBars(rows);
}

export async function adminOverview() {
  const {query, form} = dateRange("adminOverview");
  const data = await api(`/admin/system-overview?${query}`);
  return head("系统总览", "查看主机资源和业务指标。")+hostMonitor()+form+metrics(data);
}

export async function payments(pageNumber) {
  const page = Number.isInteger(pageNumber) && pageNumber > 0 ? pageNumber : 1;
  const {items, total, page_size:pageSize} = await api(`/ops/payment-transactions?page=${page}`);
  return head("资金流水", `平台登记的收款与退款，共 ${Number(total)} 条。`)+panel("流水明细", items.length
    ? `<div class="workbench-scroll"><table class="workbench-table"><thead><tr>${["业务单号","方向","金额","合同 / 账单","发生时间"].map(label => `<th scope="col">${label}</th>`).join("")}</tr></thead><tbody>
       ${items.map(row => `<tr><th scope="row">${e(row.biz_no)}</th><td>${row.txn_type === "receipt" ? "收款" : "退款"}</td>
       <td>${money(row.amount)}</td><td>#${e(row.contract_id)} / #${e(row.bill_id)}</td><td>${e(dateText(row.occurred_at))}</td></tr>`).join("")}</tbody></table></div>`
    : "<p>暂无流水记录。</p>", `${page > 1 ? `<a href="#payments/${page-1}">上一页</a>` : ""}${page*pageSize < total ? `<a href="#payments/${page+1}">下一页</a>` : ""}`);
}
