import { getSession } from "./api.js";
import { escape as e, empty } from "./ui.js";

export const labels = { home:"找好房", searchAgent:"智能找房", chat:"聊一聊", favorites:"我的收藏", appointments:"看房预约", rentals:"意向与合同", bills:"账单与退租", messages:"消息中心", listings:"我的房源", audit:"审核待办", reviewHistory:"审核历史", operations:"运营工作台", adminOverview:"系统总览", payments:"资金流水", support:"客服工单", reports:"举报处理", announcements:"公告管理" };
export const roles = { tenant:"租客", landlord:"房东", operator:"平台运营", admin:"系统管理员" };
const personalServices = {bills: labels.bills, messages: labels.messages, support: labels.support, personal: "个人信息"};
export const profileNavigation = {
  tenant: {primary: ["home", "searchAgent", "chat"], personal: {
    favorites: labels.favorites, appointments: "我的预约", rentals: "我的合同", ...personalServices,
  }},
  landlord: {primary: ["home", "chat"], personal: {
    listings: labels.listings, appointments: labels.appointments, rentals: labels.rentals, ...personalServices,
  }},
};
export const menus = {
  guest: ["home"],
  ...Object.fromEntries(Object.entries(profileNavigation).map(([key, group]) =>
    [key, [...group.primary, ...Object.keys(group.personal)]])),
  operator: ["operations", "audit", "reviewHistory", "reports", "announcements", "support", "payments", "home"],
  admin: ["adminOverview", "home"],
};
const states = {
  expired:["已过期"],
  draft:["草案"], pending:["待确认","pending"], pending_review:["待审核","pending"], processing:["处理中","pending"],
  accepted:["已接受","positive"], approved:["已通过","positive"], rejected:["已拒绝","negative"],
  withdrawn:["已撤回"], closed:["已关闭"], unpaid:["待支付","pending"], movein:["待入住","pending"],
  active:["在租","positive"], ended:["已结束"], void:["已作废"], booked:["已预约","positive"], completed:["已完成","positive"],
  cancelled:["已取消"], late_cancel:["临近取消","negative"], listed:["在架","positive"], offline:["已下架"], paid:["已结清","positive"],
  refunded:["已退款","positive"], published:["已发布","positive"], resolved:["已处理","positive"], replied:["已回复","positive"],
  healthy:["正常","positive"], unhealthy:["异常","negative"], unavailable:["暂不可用","pending"],
};
export const role = () => getSession()?.role || "guest";
export const dateText = value => value ? new Date(value).toLocaleString("zh-CN", { timeZone:"Asia/Shanghai", hour12:false }) : "—";
export const asset = (url, fallback) => /^\/api\/(?:files\/[a-z0-9/.]+|conversations\/\d+:\d+:\d+\/(?:cover|avatar)|listings\/\d+\/contact-avatar)$/i.test(url || "") ? url : fallback;
export const nowDate = () => new Intl.DateTimeFormat("en-CA",{timeZone:"Asia/Shanghai",year:"numeric",month:"2-digit",day:"2-digit"}).format(new Date());
export const head = (title, subtitle, actions = "") => `<header class="page-heading"><div><h1>${title}</h1>${subtitle ? `<p class="muted">${subtitle}</p>` : ""}</div>${actions ? `<div class="row page-actions">${actions}</div>` : ""}</header>`;
export function badge(value) {
  const [label, tone] = Object.hasOwn(states, value) ? states[value] : [value];
  return `<span class="badge"${tone ? ` data-tone="${tone}"` : ""}>${e(label)}</span>`;
}
export const list = (rows, view, title = "暂无记录", level = "h2") => rows.length ? `<div class="page-list">${rows.map(view).join("")}</div>` : empty(title, "", level);

export function listingPhoto(url, compact = false) {
  const src = asset(url, "");
  return `<div class="listing-photo${compact ? " agent-cover" : ""}"><span class="fine"${src ? " hidden" : ""}>${compact ? "无照片" : "暂无房源照片"}</span>${src ? `<img src="${e(src)}" alt="房源照片" loading="lazy">` : ""}</div>`;
}
