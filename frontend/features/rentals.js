import { api, items } from "../api.js";
import { action, escape as e, money, panel } from "../ui.js";
import { badge, dateText, head, list, role } from "../view-state.js";

export async function appointments() {
  const rows = await items("/me/appointments");
  return head("看房预约","房东同意后，预约才会出现在此处。")+list(rows,a=>panel(
    `房源 #${a.listing_id} · 预约 #${a.appt_id}`,`<p>${dateText(a.start_time)} 至 ${dateText(a.end_time)}</p>`,
    badge(a.status)+(role()==="tenant"&&a.status==="booked"?action("取消预约","cancel",a.appt_id):"")));
}

export async function rentals() {
  const [intents, contracts] = await Promise.all([items("/me/rental-intents"),items("/me/contracts")]);
  return head("意向与合同","双方确认后生成一次性租赁账单。")+ '<h2>租赁意向</h2>'+
    list(intents,i=>panel(`房源 #${i.listing_id} · 意向 #${i.intent_id}`,
      `<p>拟入住 ${e(i.move_in_date)} · 租期 ${e(i.lease_months)} 个月</p>`,badge(i.status)+(i.status==="pending"?
        role()==="landlord"?action("接受意向","accept-intent",i.intent_id,true)+action("拒绝","reject-intent",i.intent_id):action("撤回","withdraw",i.intent_id):"")))+
    '<h2>合同</h2>'+list(contracts,c=>panel(`合同 #${c.contract_id}`,
      `<p>${e(c.start_date)} 至 ${e(c.end_date)} · 月租 ${money(c.rent_monthly)} · 版本 ${e(c.version_no)}</p><p class="review-body">${e(c.clause_text)}</p>`,
      badge(c.status)+(["draft","pending"].includes(c.status)?action("确认合同","confirm",c.contract_id,true)+action("拒绝","reject-contract",c.contract_id):"")
      +(c.status==="movein"?action("办理入住交割","handover",c.contract_id,true):"")
      +(role()==="tenant"&&c.status==="active"?action("申请退租","checkout",c.contract_id):"")
      +(role()==="tenant"&&c.status==="ended"?action("评价房源","review",c.contract_id):"")));
}

export async function bills() {
  return head("账单与退租","查看租赁账单、退租申请和押金结算。")+list(await items("/me/bills"),b=>panel(
    `${b.bill_type==="rent"?"租赁账单":"退租结算"} #${b.bill_id}`,
    `<p>合同 #${b.contract_id} · ${b.bill_type==="rent"?"应付 "+money(b.amount_due):b.refund_amount===null?"等待验收":"应退 "+money(b.refund_amount)}</p>`,
    badge(b.payment_status)+(b.payment_status==="unpaid"?
      b.bill_type==="rent"&&role()==="tenant"?action("模拟支付","pay",b.bill_id,true):
      b.bill_type==="checkout"&&role()==="landlord"?action(b.checkout_ack_at?"模拟退款":"退租验收",b.checkout_ack_at?"refund":"inspect",b.bill_id,true):
      b.bill_type==="checkout"&&b.inspected_at&&!b.checkout_ack_at&&!b.checkout_dispute?action("确认结算","ack",b.bill_id,true):"":"")));
}

export async function messages() {
  return head("消息中心","查看预约请求和业务进度。")+list(await items("/me/messages"),m=>panel(
    `消息 #${m.message_id}`,`<p class="review-body">${e(m.content)}</p><small>${dateText(m.sent_at)}</small>`,
    role()==="landlord"&&["viewing_request","reschedule"].includes(m.type)?action("接受看房","accept-view",m.message_id,true)+action("拒绝","reject-view",m.message_id):""));
}
