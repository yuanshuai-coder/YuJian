import { api, items } from "../api.js";
import { action, empty, escape as e, money, panel, text } from "../ui.js";
import { asset, catalog, head, list, photos, role } from "../view-state.js";

function houseCard(h, index) {
  return `<article class="card"><img src="${e(asset(h.images?.[0],photos[index % photos.length]))}" alt="房屋室内示意" loading="lazy"><div class="card-body">
    <h3>${e(h.district)} · ${e(h.layout)}</h3><p class="fine">${e(h.area_sqm)} m² · ${e(h.min_lease_months)} 个月起租${h.allow_pet ? " · 可养宠物" : ""}</p>
    <div class="row between"><span class="money">${money(h.rent_monthly)}<small class="fine"> / 月</small></span><a href="#detail/${Number(h.listing_id)}">查看房源</a></div></div></article>`;
}

export async function home() {
  const query = new URLSearchParams(catalog.filters); query.set("page",catalog.page); query.set("page_size","6");
  const [result, announcements] = await Promise.all([api(`/listings?${query}`),items("/announcements?page_size=3")]);
  const intro = `<section class="hero"><div class="hero-copy"><h1>让理想生活，<br>有处安放。</h1><p>透明的费用，真实的沟通。<br>找到属于你的城市一隅。</p></div><img src="./assets/living.jpg" alt="采光明亮的客厅示意"></section>`;
  return intro + `<form id="search" class="search">${text("区域","district","search",`value="${e(catalog.filters.get("district"))}" placeholder="例如 高新园区"`)}
    ${text("户型","layout","search",`value="${e(catalog.filters.get("layout"))}" placeholder="例如 一室一厅"`)}
    ${text("月租上限（元）","budget","number",`min="0" step="0.01" value="${e(catalog.filters.get("budget"))}"`)}
    <button class="primary">搜索好房</button></form>
    <div class="section-head"><h2>在架房源</h2><span>共 ${Number(result.total)} 套</span></div>
    ${result.items.length ? `<div class="grid">${result.items.map(houseCard).join("")}</div>` : empty("暂无符合条件的房源","可以调整筛选条件，或请运营审核上架房源。")}
    ${result.total > 6 ? `<div class="row panel">${catalog.page>1 ? action("上一页","prev") : ""}<span>第 ${catalog.page} 页</span>${catalog.page * 6 < result.total ? action("下一页","next") : ""}</div>` : ""}
    ${announcements.map(a => panel(e(a.title),`<p class="review-body">${e(a.content)}</p>`)).join("")}`;
}

export async function detail(id) {
  const [h, reviews] = await Promise.all([api(`/listings/${id}`),items(`/listings/${id}/reviews`)]);
  const keys = [["月租","rent_monthly"],["押金","deposit_amount"],["服务费","service_fee"],["其它费用","other_fee"]];
  const actions = role()==="tenant" ? action("申请看房","view",id,true)+action("提交租赁意向","intent",id)+action("收藏","favorite",id)+action("联系房东","contact",id)+action("举报","report",id)
    : role()==="guest" ? action("登录后预约","login",id,true) : "";
  return `${head(`${e(h.district)} · ${e(h.layout)}`,"房源详情",'<a href="#home">返回房源</a>')}
    <section class="listing-detail"><img alt="房屋室内示意" src="${e(asset(h.images?.[0],photos[0]))}">
    <div class="panel"><h2>租金与费用</h2><ul class="money-grid">${keys.map(([title,k])=>`<li><small>${title}</small><br><strong class="money">${money(h[k])}</strong></li>`).join("")}</ul>
    <p class="muted">${e(h.area_sqm)} m² · 最短租期 ${e(h.min_lease_months)} 个月</p>
    <p>${e(h.address_detail || h.district)}</p><p>${e(h.available_time_note || "看房时间由房东确认")}</p>
    <div class="row">${actions}</div></div></section>${h.description ? panel("房源说明",`<p class="review-body">${e(h.description)}</p>`) : ""}
    <h2>租住评价</h2>${list(reviews,r=>panel(`评分 ${e(r.rating)} / 5`,`<p class="review-body">${e(r.content)}</p>`),"暂无租住评价")}`;
}

export const favorites=async()=>head("我的收藏","保留感兴趣的在架房源。")+list(await items("/me/favorites"),(h,i)=>h.status==="listed"?houseCard(h,i):panel(`房源 #${h.listing_id}`,"<p>已下架</p>"));
