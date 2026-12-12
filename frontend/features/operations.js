import { api, items } from "../api.js";
import { action, escape as e, money, note, panel, text } from "../ui.js";
import { badge, dateText, head, list, role } from "../view-state.js";

export const listingForm = (requiredImages = true) => text("区域","district","text","required maxlength=64")+text("详细地址","address_detail","text","required maxlength=255")
  +text("户型","layout","text","required maxlength=32")+text("面积（m²）","area_sqm","number",'required min=".01" step=".01"')
  +text("月租（元）","rent_monthly","number",'required min="0" step=".01"')+text("押金月数","deposit_months","number",'required min="0" max="3" value="1"')
  +text("服务费（元）","service_fee","number",'required min="0" step=".01" value="0"')+text("其它费用（元）","other_fee","number",'required min="0" step=".01" value="0"')
  +text("最短租期（月）","min_lease_months","number",'required min="1" max="120" value="1"')+text("可看房时间","available_time_note","text","required maxlength=255")
  +note("房源说明","description","maxlength=5000")+text(requiredImages ? "房源图片（至少三张）" : "替换房源图片（选填）","images","file",`${requiredImages ? "required " : ""}multiple accept="image/jpeg,image/png,image/webp"`);

export async function listings() {
  const [cert, rows] = await Promise.all([api("/me/landlord-certification"),items("/me/listings")]);
  const status = cert?.cert_status;
  const certified = status === 1;
  const publish = certified ? action("发布房源","publish",0,true) : "";
  const certification = status === 0 ? panel("房东认证待审核", "<p>材料已提交。运营专员审核通过后，即可发布房源。</p>")
    : panel(status === 2 ? "房东认证未通过" : "先提交房东认证",
      `${cert?.reject_reason ? `<p class="review-body">驳回原因：${e(cert.reject_reason)}</p>` : ""}<p>填写姓名和脱敏证件号，上传一张脱敏材料图片。审核通过后即可发布房源。</p>`,
      action(status === 2 ? "重新提交认证" : "提交房东认证","cert",0,true));
  return head("我的房源",certified ? "房东认证已通过。新房源通过运营审核后上架。" : "完成房东认证后即可发布房源。",publish)
    +(certified ? "" : certification)+list(rows,h=>panel(`${e(h.district)} · ${e(h.layout)}`,`<p><strong class="money">${money(h.rent_monthly)}</strong> / 月</p><p class="fine">房源编号 ${e(h.listing_id)}</p>`,
      badge(h.status === "pending" ? "pending_review" : h.status)+(h.pending_revision && h.status !== "pending" ? badge("待审版本") : "")+
      `<a href="#detail/${Number(h.listing_id)}">查看房源</a>`),"暂无已提交的房源");
}

export async function audit() {
  const [certs, tenants, homes] = await Promise.all([items("/ops/landlord-certifications"),items("/ops/tenant-certifications"),items("/ops/listing-reviews")]);
  return head("审核待办","处理房东认证与房源上架或改价申请。",'<a href="#reviewHistory">查看审核历史</a>')+'<h2 class="page-subheading">房东认证</h2>'+
    list(certs,c=>panel(e(c.real_name),`<p>认证编号 ${e(c.landlord_id)} · 脱敏证件号 ${e(c.id_no_mask)}</p>${reviewFiles(c.cert_material_refs,"certification","认证材料")}`,
      action("通过","approve-cert",c.landlord_id,true)+action("驳回","reject-cert",c.landlord_id),"h3"),"暂无待审认证","h3")+
    '<h2 class="page-subheading">租客实名认证</h2>'+list(tenants,c=>panel(e(c.real_name),
      `<p>租客账号 #${e(c.user_id)} · 脱敏证件号 ${e(c.id_no_mask)}</p>${reviewFiles(c.cert_material_refs,"certification","认证材料")}`,
      action("通过","approve-tenant-cert",c.user_id,true)+action("驳回","reject-tenant-cert",c.user_id),"h3"),"暂无待审认证","h3")+
    '<h2 class="page-subheading">房源审核</h2>'+list(homes,h=>panel(`${e(h.pending_revision.district)} · ${e(h.pending_revision.layout)}`,
      `<p>房源编号 ${e(h.listing_id)} · 审核版本 ${e(h.revision_no)} · 月租 ${money(h.pending_revision.rent_monthly)}</p>
       <p>押金 ${e(h.pending_revision.deposit_months)} 个月 · 服务费 ${money(h.pending_revision.service_fee)} · 其他费用 ${money(h.pending_revision.other_fee)}</p>
       ${reviewFiles(h.pending_revision.images,"listing","房源图片")}`,
      `<span class="row" data-revision="${Number(h.revision_no)}">${action("通过","approve-listing",h.listing_id,true)}${action("驳回","reject-listing",h.listing_id)}</span>`,"h3"),"暂无待审房源","h3");
}

export async function reviewHistory(rawPage) {
  const page = rawPage > 0 ? rawPage : 1;
  const {items: rows, total, page_size: size} = await api(`/ops/review-history?page=${page}`);
  return head("审核历史",`共 ${Number(total)} 条审核结果。`,'<a href="#audit">返回审核待办</a>')
    +list(rows,row=>{
      const title = row.kind === "listing" ? `房源 #${e(row.object_id)}${row.district ? ` · ${e(row.district)} · ${e(row.layout)}` : ""}`
        : `${row.kind === "tenant_certification" ? "租客" : "房东"}认证 #${e(row.object_id)}`;
      return panel(title, `<p>审核时间 ${e(dateText(row.reviewed_at))}${row.reviewer_id ? ` · 运营账号 #${e(row.reviewer_id)}` : ""}</p>
        ${row.reason ? `<p class="review-body">审核说明：${e(row.reason)}</p>` : ""}`,
        badge(row.decision === "approve" ? "approved" : "已驳回"));
    },"暂无审核历史")
    +(total > size || page > 1 ? `<div class="row panel">${page > 1 ? `<a href="#reviewHistory/${page-1}">上一页</a>` : ""}
      <span>第 ${page} 页</span>${page*size < total ? `<a href="#reviewHistory/${page+1}">下一页</a>` : ""}</div>` : "");
}

function reviewFiles(value, purpose, label) {
  let keys = value;
  try { if (typeof value === "string") keys = JSON.parse(value); }
  catch { keys = []; }
  const valid = Array.isArray(keys) ? keys.filter(key => typeof key === "string" &&
    key.startsWith(`${purpose}/`) && /^(listing|certification)\/[0-9]+\/[a-f0-9]{32}\.(jpg|png|webp)$/.test(key)) : [];
  return valid.length ? `<div class="row">${valid.map((key,index) =>
    `<a href="/api/files/${e(key)}" target="_blank" rel="noopener">${label} ${index+1}</a>`).join("")}</div>` : "";
}

export async function support() {
  const ops = role()==="operator";
  return head("客服工单","运营人员在站内回复。",ops?"":action("新建工单","ticket",0,true))+
    list(await items(ops?"/ops/support-tickets":"/me/support-tickets"),t=>panel(e(t.subject),
      `<p class="review-body">${e(t.content)}</p>${t.reply?`<div class="notice"><strong>客服回复</strong><p class="review-body">${e(t.reply)}</p></div>`:""}`,
      ops&&!t.reply?action("回复工单","reply-ticket",t.ticket_id):badge(t.reply?"replied":"待回复")),"暂无客服工单");
}

export async function reports() {
  return head("举报处理","填写处理结论后关闭待办。")+
    list(await items("/ops/reports"), r=>panel(`举报 #${r.report_id} · ${e(r.report_type)}`,
      `<p class="review-body">${e(r.content)}</p><p>${e(r.handle_result)}</p>`,
      ["pending","processing"].includes(r.status)?action("处理举报","handle-report",r.report_id):badge(r.status)),"暂无举报记录");
}

export async function announcements() {
  return head("公告管理","公告在设定时段内向入站访客弹出。",action("发布公告","announce",0,true))+
    list(await items("/ops/announcements"), a=>panel(e(a.title),`<p class="review-body">${e(a.content)}</p>
      <p>开始时间：${e(dateText(a.starts_at || a.published_at))} · 结束时间：${a.expires_at ? e(dateText(a.expires_at)) : "未设置"}（北京时间）</p>`,
      badge(a.publish_status)+(a.publish_status==="published"?action("撤下公告","withdraw-announcement",a.announcement_id):"")),"暂无平台公告");
}
