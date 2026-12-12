import { api, send, upload } from "../api.js";
import { escape as e, formDialog, note, pick, text, toast } from "../ui.js";
import { asset, nowDate } from "../view-state.js";
import { listingForm } from "./operations.js";

export function createActions(render, loginMode) {
  const call = async (path, data, method) => { const result = await send(path,data,method); toast("操作已完成"); render(); return result; };
  function fields(title, markup, handler, submit="确认") {
    return formDialog(title,markup,submit,data=>handler(Object.fromEntries(data),data));
  }
  const reason = note("填写原因","reason","required maxlength=255");
  const profileForm = () => fields("建立求租档案",
    text("月租预算上限","budget_max","number",'required min="1" step=".01"')+text("意向区域","district"),
    data=>call("/me/tenant-profile",{...data,district:data.district||null},"PUT"),"保存档案");

  return {
    login:()=>loginMode(false), retry:render,
    favorite:async id=>{if(!await api("/me/tenant-profile"))return profileForm();await call(`/me/favorites/${id}`,undefined,"PUT");},
    view:async id=>{if(!await api("/me/tenant-profile"))return profileForm();fields("申请看房",
      text("开始时间","start_time","datetime-local","required")+text("结束时间","end_time","datetime-local","required")+note("给房东的留言","note"),
      d=>call(`/listings/${id}/viewing-requests`,{...d,start_time:new Date(d.start_time).toISOString(),end_time:new Date(d.end_time).toISOString()}),"发送预约请求");},
    intent:async id=>{if(!await api("/me/tenant-profile"))return profileForm();fields("提交租赁意向",
      text("拟入住日期","move_in_date","date",`required min="${nowDate()}"`)+text("租期（月）","lease_months","number",'required min="1" max="120"'),
      d=>call(`/listings/${id}/rental-intents`,{...d,lease_months:Number(d.lease_months)}),"提交意向");},
    "accept-view":id=>fields("接受看房",'<p>同意后将生成正式预约。</p>',()=>call(`/viewing-requests/${id}/decision`,{decision:"approve"})),
    "reject-view":id=>fields("拒绝看房",reason,d=>call(`/viewing-requests/${id}/decision`,{...d,decision:"reject"})),
    cancel:id=>fields("取消预约",reason,d=>call(`/appointments/${id}/cancel`,d)),
    "accept-intent":id=>fields("接受意向",'<p>接受后将生成合同草案。</p>',()=>call(`/rental-intents/${id}/decision`,{decision:"approve"})),
    "reject-intent":id=>fields("拒绝意向",reason,d=>call(`/rental-intents/${id}/decision`,{...d,decision:"reject"})),
    withdraw:id=>fields("撤回意向",'<p>确认撤回本次租赁意向？</p>',()=>call(`/rental-intents/${id}/withdraw`)),
    confirm:id=>fields("确认合同",'<p>请核对租期、费用和合同条款。双方确认后将生成租赁账单。</p>',()=>call(`/contracts/${id}/confirmation`)),
    "reject-contract":id=>fields("拒绝合同",reason,d=>call(`/contracts/${id}/rejection`,d)),
    pay:id=>fields("确认付款",'<p class="notice">本次仅登记付款状态，不会实际扣款。</p>',()=>call(`/bills/${id}/mock-payment`),"确认登记"),
    handover:async id=>{const existing=await api(`/contracts/${id}/handover`);
      const photos = (existing?.photo_refs || []).map(ref => asset(`/api/files/${ref}`, "")).filter(Boolean);
      const details = existing
        ? `<p class="review-body">${e(existing.checklist)}</p>${photos.map((url, index) =>
            `<p><a href="${e(url)}" target="_blank" rel="noopener">查看交割照片 ${index + 1}</a></p>`).join("")}`
        : note("填写交割清单","checklist","required maxlength=5000")
          + text("交割照片（可选）","photos","file",'multiple accept="image/jpeg,image/png,image/webp"');
      fields("入住交割", details, async (d, form)=>{
        if(!existing) {
          const files = form.getAll("photos").filter(file => file.size);
          if (files.length > 10) throw new Error("最多上传 10 张交割照片。");
          const photos = await Promise.all(files.map(file => upload("handover", file)));
          await send(`/contracts/${id}/handover`, {checklist:d.checklist, photos}, "PUT");
        }
        await call(`/contracts/${id}/handover/confirmation`);
      },"确认交割");},
    checkout:id=>fields("申请退租",text("预计退租日期","requested_date","date","required")+reason,d=>call(`/contracts/${id}/checkout`,d)),
    inspect:id=>fields("退租验收",note("验收记录","inspection_note","required")+text("扣款金额","deduction_amount","number",'required min="0" step=".01"')+text("扣款依据","deduction_reason"),
      d=>call(`/bills/${id}/checkout-inspection`,d)),
    ack:id=>fields("确认结算",'<p>请核对应退金额。</p>',()=>call(`/bills/${id}/checkout-decision`,{decision:"confirm"})),
    refund:id=>fields("确认退款",'<p class="notice">请核对应退金额。本次仅登记退款状态，不会实际转账。</p>',()=>call(`/bills/${id}/mock-refund`),"确认登记"),
    review:id=>fields("评价房源",pick("评分","rating",[[5,"5 分"],[4,"4 分"],[3,"3 分"],[2,"2 分"],[1,"1 分"]])+note("评价内容","content","required"),
      d=>call(`/contracts/${id}/review`,{...d,rating:Number(d.rating)})),
    cert:()=>fields("房东认证",'<p class="notice">证件号请脱敏，例如 99******01。星号前填 1–6 位、星号后填 1–4 位字母或数字，中间使用 3–16 个星号。请勿上传含完整证件号码的图片。</p>'
      +text("姓名","real_name","text","required maxlength=32")+text("脱敏证件号","id_no_mask","text",'required maxlength="32" pattern="[A-Za-z0-9]{1,6}\\*{3,16}[A-Za-z0-9]{1,4}" placeholder="例如 99******01"')
      +text("认证材料图片","material","file",'required accept="image/jpeg,image/png,image/webp"'),async d=>{
        const {material,...body}=d;await call("/me/landlord-certification",{...body,materials:[await upload("certification",material)]});}),
    publish:()=>fields("提交房源审核",listingForm(),async (d,raw)=>{
      const files=raw.getAll("images").filter(f=>f.size);
      if(files.length<3 || files.length>20)throw new Error("请上传 3 至 20 张图片。");
      await call("/me/listings",{...d,images:await Promise.all(files.map(file=>upload("listing",file)))});
    }),
    "approve-cert":id=>fields("通过认证",'<p>确认已经核对材料？</p>',()=>call(`/ops/landlord-certifications/${id}/decision`,{decision:"approve"})),
    "reject-cert":id=>fields("驳回认证",reason,d=>call(`/ops/landlord-certifications/${id}/decision`,{...d,decision:"reject"})),
    "approve-tenant-cert":id=>fields("通过租客实名认证",'<p>确认已经核对材料？</p>',
      ()=>call(`/ops/tenant-certifications/${id}/decision`,{decision:"approve"})),
    "reject-tenant-cert":id=>fields("驳回租客实名认证",reason,
      d=>call(`/ops/tenant-certifications/${id}/decision`,{...d,decision:"reject"})),
    "approve-listing":(id,button)=>fields("通过房源",'<p>通过后将更新公开版本。</p>',
      ()=>call(`/ops/listings/${id}/decision`,{decision:"approve",revision_no:Number(button.parentElement.dataset.revision)})),
    "reject-listing":(id,button)=>fields("驳回房源",reason,d=>call(`/ops/listings/${id}/decision`,{...d,decision:"reject",revision_no:Number(button.parentElement.dataset.revision)})),
    "takedown-listing":id=>fields("下架房源",'<p>确认后，房源会从公开列表移除，房东将收到下架原因。</p>'+reason,async d=>{
      await send(`/ops/listings/${id}/takedown`,d);
      toast("房源已下架");
      location.hash = "home";
    },"确认下架"),
    "edit-listing":async id=>{
      const listing = await api(`/listings/${id}`);
      const saved = listing.pending_revision || listing;
      const images = listing.pending_revision?.images || (listing.images || []).map(url => url.replace(/^\/api\/files\//, ""));
      const keepImages = images.length >= 3;
      const form = fields("修改房源", listingForm(!keepImages), async (d, raw)=>{
        const files = raw.getAll("images").filter(file=>file.size);
        if ((files.length || !keepImages) && (files.length < 3 || files.length > 20)) throw new Error("请上传 3 至 20 张图片。");
        await call(`/me/listings/${id}`, {...d, orientation:saved.orientation, floor_info:saved.floor_info, allow_pet:saved.allow_pet,
          images:files.length ? await Promise.all(files.map(file=>upload("listing",file))) : images}, "PUT");
      }, "提交审核");
      for (const key of ["district","address_detail","layout","area_sqm","rent_monthly","deposit_months","service_fee","other_fee","min_lease_months","available_time_note","description"]) {
        form.elements.namedItem(key).value = saved[key] ?? "";
      }
    },
    "relist-listing":id=>fields("重新上架", '<p>上架后，租客可再次浏览、预约和联系你。</p>',
      ()=>call(`/me/listings/${id}/visibility`, {status:"listed"}), "确认上架"),
    ticket:()=>fields("新建客服工单",text("主题","subject","text","required")+note("需要协助的事项","content","required"),d=>call("/me/support-tickets",d)),
    "reply-ticket":id=>fields("回复客服工单",note("回复内容","content","required"),d=>call(`/ops/support-tickets/${id}/reply`,d)),
    contact:id=>{ location.hash = `chat?listing=${id}`; },
    report:id=>fields("举报房源",text("举报类型","report_type","text","required maxlength=32")+note("举报说明","content","required maxlength=3000"),
      d=>call(`/listings/${id}/reports`,d)),
    "handle-report":id=>fields("处理举报",pick("处理结果","status",[["resolved","成立"],["rejected","不成立"]])
      +pick("房源处理","offline",[["0","保留原状态"],["1","下架"]])+note("处理结论","content","required"),
      d=>call(`/ops/reports/${id}/decision`,{...d,offline:d.offline==="1"})),
    announce:()=>fields("发布公告",text("标题","title","text","required maxlength=120")+note("公告内容","content","required")
      +text("开始时间（北京时间）","starts_at","datetime-local","required")
      +text("结束时间（北京时间）","expires_at","datetime-local","required"), d=>{
        if (d.starts_at >= d.expires_at) throw new Error("公告结束时间必须晚于开始时间。");
        return call("/ops/announcements",{...d,starts_at:`${d.starts_at}:00+08:00`,expires_at:`${d.expires_at}:00+08:00`,publish:true});
      },"发布公告"),
    "withdraw-announcement":id=>fields("撤下公告",'<p>撤下后访客无法继续查看这条公告。</p>',()=>call(`/ops/announcements/${id}/withdraw`)),
  };
}
