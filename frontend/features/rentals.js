import { api, items } from "../api.js";
import { action, escape as e, money, panel } from "../ui.js";
import { badge, dateText, head, list, role } from "../view-state.js";

export async function appointments() {
  const rows = await items("/me/appointments");
  return head("看房预约","在这里查看已确认的看房时间。")+list(rows,a=>panel(
    "看房安排",`<p>${dateText(a.start_time)} 至 ${dateText(a.end_time)}</p><p class="fine">房源编号 ${e(a.listing_id)}</p>`,
    badge(a.status)+(role()==="tenant"&&a.status==="booked"?action("取消预约","cancel",a.appt_id):"")),"暂无看房预约");
}

export async function rentals() {
  const [intents, contracts, verification] = await Promise.all([items("/me/rental-intents"),items("/me/contracts"),
    role() === "tenant" ? api("/me/identity-verification") : null]);
  return head("意向与合同","双方确认合同后，平台生成一次性租赁账单。")+ '<h2 class="page-subheading">租赁意向</h2>'+
    list(intents,i=>panel(`房源编号 ${e(i.listing_id)}`,
      `<p>拟入住 ${e(i.move_in_date)} · 租期 ${e(i.lease_months)} 个月</p>`,badge(i.status)+(i.status==="pending"?
        role()==="landlord"?action("接受意向","accept-intent",i.intent_id,true)+action("拒绝","reject-intent",i.intent_id):action("撤回","withdraw",i.intent_id):""),"h3"),"暂无租赁意向","h3")+
    '<h2 class="page-subheading">合同</h2>'
    +(role() === "tenant" && verification?.cert_status !== 1 && contracts.some(contract=>["draft","pending"].includes(contract.status))
      ? '<p class="notice">签约前请完善<a href="#personal">实名认证</a>。</p>' : "")
    +list(contracts,c=>panel(`合同编号 ${e(c.contract_id)}`,
      `<p>${e(c.start_date)} 至 ${e(c.end_date)} · 月租 ${money(c.rent_monthly)} · 版本 ${e(c.version_no)}</p><p class="review-body">${e(c.clause_text)}</p>`,
      badge(c.status)+(["draft","pending"].includes(c.status)?action("确认合同","confirm",c.contract_id,true)+action("拒绝","reject-contract",c.contract_id):"")
      +(c.status==="movein"?action("办理入住交割","handover",c.contract_id,true):"")
      +(role()==="tenant"&&c.status==="active"?action("申请退租","checkout",c.contract_id):"")
      +(role()==="tenant"&&c.status==="ended"?action("评价房源","review",c.contract_id):""),"h3"),"暂无合同","h3");
}

export async function bills() {
  return head("账单与退租","查看租赁账单、退租申请和押金结算。")+list(await items("/me/bills"),b=>panel(
    b.bill_type==="rent"?"租赁账单":"退租结算",
    `<p>合同编号 ${e(b.contract_id)} · ${b.bill_type==="rent"?"应付 "+money(b.amount_due):b.refund_amount===null?"等待验收":"应退 "+money(b.refund_amount)}</p>`,
    badge(b.payment_status)+(b.payment_status==="unpaid"?
      b.bill_type==="rent"&&role()==="tenant"?action("确认付款","pay",b.bill_id,true):
      b.bill_type==="checkout"&&role()==="landlord"?action(b.checkout_ack_at?"确认退款":"退租验收",b.checkout_ack_at?"refund":"inspect",b.bill_id,true):
      b.bill_type==="checkout"&&b.inspected_at&&!b.checkout_ack_at&&!b.checkout_dispute?action("确认结算","ack",b.bill_id,true):"":"")),"暂无账单");
}

const messageTitles = { viewing_request:"看房请求", reschedule:"改约请求", bill:"账单通知", contract:"合同通知", appointment:"预约通知", direct:"房源留言" };
export async function messages(conversation) {
  const filters = new URLSearchParams({include_chat: "false"});
  if (conversation) filters.set("conversation_id", conversation);
  else filters.set("include_rental", "false");
  const back = conversation ? `<a href="${e(`#chat?${new URLSearchParams({conversation})}`)}">返回对话</a>` : "";
  return head(conversation ? "本会话的看房请求" : "消息中心", conversation ? "查看预约请求和进度。" : "查看房源审核、下架及其他平台通知。", back)+list(await items(`/me/messages?${filters}`),m=>{
    const takedown = m.sender_type === "system" && m.related_type === "listing" &&
      /^(房源已被平台下架|房源因举报处理下架)/.test(m.content);
    return panel(takedown ? "房源下架通知" : Object.hasOwn(messageTitles, m.type) ? messageTitles[m.type] : "站内消息",`<p class="review-body"
      ${!conversation && !m.read_at ? `data-unread-notification="${Number(m.message_id)}"` : ""}>${e(m.content)}</p>
      ${takedown && Number(m.related_id) > 0 ? `<p><a href="#detail/${Number(m.related_id)}">查看房源 #${Number(m.related_id)}</a></p>` : ""}
      ${m.start_time && m.end_time ? `<p class="fine">${e(dateText(m.start_time))} 至 ${e(dateText(m.end_time))}</p>` : ""}
      <small class="fine">${dateText(m.sent_at)}</small>`,
    role()==="landlord"&&["viewing_request","reschedule"].includes(m.type)?action("接受看房","accept-view",m.message_id,true)+action("拒绝","reject-view",m.message_id):"");
  },"暂无站内消息");
}
