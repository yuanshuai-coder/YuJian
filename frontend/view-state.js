import { getSession } from "./api.js";
import { escape as e, empty } from "./ui.js";

export const labels = { home:"找好房", searchAgent:"智能找房", favorites:"我的收藏", appointments:"看房预约", rentals:"意向与合同", bills:"账单与退租", messages:"消息中心", listings:"我的房源", audit:"审核待办", reviewHistory:"审核历史", operations:"运营工作台", adminOverview:"系统总览", payments:"资金流水", support:"客服工单", reports:"举报处理", announcements:"公告管理" };
export const roles = { tenant:"租客", landlord:"房东", operator:"平台运营", admin:"系统管理员" };
export const menus = { guest:["home"], tenant:["home","searchAgent","favorites","appointments","rentals","bills","messages","support"], landlord:["home","listings","appointments","rentals","bills","messages","support"], operator:["operations","audit","reviewHistory","reports","announcements","support","payments","home"], admin:["adminOverview","home"] };
export const states = { draft:"草案", pending:"待确认", accepted:"已接受", rejected:"已拒绝", withdrawn:"已撤回", closed:"已关闭", unpaid:"待支付", movein:"待入住", active:"在租", ended:"已结束", void:"已作废", booked:"已预约", completed:"已完成", cancelled:"已取消", late_cancel:"临近取消", listed:"在架", offline:"下架", paid:"已结清" };
export const role = () => getSession()?.role || "guest";
export const dateText = value => value ? new Date(value).toLocaleString("zh-CN", { timeZone:"Asia/Shanghai", hour12:false }) : "—";
export const photos = ["./assets/bright.jpg","./assets/living.jpg","./assets/warm.jpg"];
export const asset = (url, fallback) => /^\/api\/files\/[a-z0-9/.]+$/i.test(url || "") ? url : fallback;
export const nowDate = () => new Intl.DateTimeFormat("en-CA",{timeZone:"Asia/Shanghai",year:"numeric",month:"2-digit",day:"2-digit"}).format(new Date());
export const head = (title, subtitle, actions = "") => `<header class="section-head"><div><h1>${title}</h1><p class="muted">${subtitle}</p></div><div class="row">${actions}</div></header>`;
export const badge = value => `<span class="badge">${e(states[value] || value)}</span>`;
export const list = (rows, view, title = "暂无记录") => rows.length ? `<div class="page-list">${rows.map(view).join("")}</div>` : empty(title, "新记录将显示在这里。");

export const catalog = { filters: new URLSearchParams(), page: 1 };
