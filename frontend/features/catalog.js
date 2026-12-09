import { api, items } from "../api.js";
import { action, empty, escape as e, money, panel, text } from "../ui.js";
import { asset, head, list, listingPhoto, role } from "../view-state.js";
import { homeHero } from "./home-hero.js";

const pageSize = 6;
const filterKeys = ["district", "layout", "budget"];

export function homeLocation(filters, page = 1) {
  const query = new URLSearchParams(filters);
  if (page > 1) query.set("page", page);
  return query.size ? `#home?${query}` : "#home";
}

function pagination(page, totalPages, filters) {
  if (totalPages < 2) return "";
  const pages = totalPages <= 7
    ? Array.from({ length: totalPages }, (_, index) => index + 1)
    : [...new Set([1, Math.max(2, page - 1), page, Math.min(totalPages - 1, page + 1), totalPages])].sort((a,b) => a-b);
  const link = (number, label, name, current = false) => `<a href="${e(homeLocation(filters, number))}" aria-label="${name}"${current ? ' aria-current="page"' : ""}>${label}</a>`;
  return `<nav class="home-pagination" aria-label="房源分页">
    ${page > 1 ? link(page - 1, "‹", "上一页") : '<span class="home-page-disabled" aria-hidden="true">‹</span>'}
    ${pages.map((number, index) => `${number - pages[index - 1] > 1 ? '<span class="home-page-gap" aria-hidden="true">…</span>' : ""}${link(number, number, `第 ${number} 页`, number === page)}`).join("")}
    ${page < totalPages ? link(page + 1, "›", "下一页") : '<span class="home-page-disabled" aria-hidden="true">›</span>'}
    ${totalPages > 7 ? `<form id="page-jump"><label>跳至第 <input name="page" type="number" min="1" max="${totalPages}" step="1" required aria-label="目标页码"> 页</label><button>跳转</button></form>` : ""}
  </nav>`;
}

function houseCard(h) {
  return `<article class="card" data-listing-cover="${Number(h.listing_id)}">${listingPhoto(h.cover || h.images?.[0])}<div class="card-body">
    <h3>${e(h.district)} · ${e(h.layout)}</h3><p class="fine">${e(h.area_sqm)} m² · ${e(h.min_lease_months)} 个月起租${h.allow_pet ? " · 可养宠物" : ""}</p>
    <div class="row between"><span class="money">${money(h.rent_monthly)}<small class="fine"> / 月</small></span><a href="#detail/${Number(h.listing_id)}">查看房源</a></div></div></article>`;
}

export function observeListingCovers(root) {
  const observer = new IntersectionObserver(entries => {
    for (const { target, isIntersecting } of entries) {
      if (!isIntersecting) continue;
      observer.unobserve(target);
      const photo = target.querySelector(".listing-photo");
      if (photo.querySelector("img")) continue;
      api(`/listings/${target.dataset.listingCover}`).then(listing => {
        const src = asset(listing.images?.[0], "");
        if (!src || !photo.isConnected) return;
        const image = document.createElement("img");
        image.alt = "房源照片";
        photo.append(image);
        image.src = src;
      }).catch(() => {});
    }
  }, { rootMargin: "120px" });
  root.querySelectorAll("[data-listing-cover]").forEach(card => observer.observe(card));
  return () => observer.disconnect();
}

export function homeFilters(query) {
  return new URLSearchParams(filterKeys.flatMap(key => {
    const value = query.get(key)?.trim();
    return value ? [[key, value]] : [];
  }));
}

export function homeIntro(filters) {
  return homeHero() + `<form id="search" class="home-search" aria-label="筛选房源">
    ${text("区域","district","search",`value="${e(filters.get("district"))}" placeholder="例如 高新园区"`)}
    ${text("户型","layout","search",`value="${e(filters.get("layout"))}" placeholder="例如 一室一厅"`)}
    ${text("月租上限（元）","budget","number",`min="0" step="0.01" placeholder="不限" value="${e(filters.get("budget"))}"`)}
    <button class="primary">搜索房源</button></form>`;
}

export async function home(page, filters) {
  const query = new URLSearchParams(filters);
  query.set("page_size", pageSize);
  const load = number => {
    query.set("page", number);
    return api(`/listings?${query}`);
  };
  let [result, announcements] = await Promise.all([load(page), items("/announcements?page_size=3")]);
  const totalPages = Math.min(100000, Math.ceil(result.total / pageSize));
  const actualPage = Math.min(page, Math.max(1, totalPages));
  if (actualPage !== page && totalPages) result = await load(actualPage);
  const first = (actualPage - 1) * pageSize + 1;
  return { actualPage, markup: `<div class="home-results-head">
    <h2 id="home-results-title" tabindex="-1">在架房源</h2>
    <p>${result.items.length ? `第 ${first}–${first + result.items.length - 1} 套，共 ${result.total} 套` : "共 0 套"}</p>
    </div>
    ${result.items.length ? `<div class="grid home-grid">${result.items.map(houseCard).join("")}</div>` : filters.size
      ? empty("暂无符合条件的房源", "换个区域、户型或预算再试试。")
      : empty("暂无在架房源", "有房源上架后会显示在这里。")}
    ${pagination(actualPage, totalPages, filters)}
    ${announcements.length ? `<section class="home-announcements" aria-label="平台公告"><h2>平台公告</h2>${announcements.map(a => `<article><h3>${e(a.title)}</h3><p class="review-body">${e(a.content)}</p></article>`).join("")}</section>` : ""}` };
}

export async function detail(id, backTo = "#home") {
  const [h, reviews] = await Promise.all([api(`/listings/${id}`),items(`/listings/${id}/reviews`)]);
  const keys = [["月租","rent_monthly"],["押金","deposit_amount"],["服务费","service_fee"],["其它费用","other_fee"]];
  const actions = role()==="tenant" ? action("申请看房","view",id,true)+action("提交租赁意向","intent",id)+action("收藏","favorite",id)+action("联系房东","contact",id)+action("举报","report",id)
    : role()==="guest" ? action("登录后预约","login",id,true) : "";
  return `${head(`${e(h.district)} · ${e(h.layout)}`,"房源详情",`<a href="${e(backTo)}">返回房源</a>`)}
    <section class="listing-detail">${listingPhoto(h.images?.[0])}
    <div class="panel"><h2>租金与费用</h2><ul class="money-grid">${keys.map(([title,k])=>`<li><small>${title}</small><br><strong class="money">${money(h[k])}</strong></li>`).join("")}</ul>
    <p class="muted">${e(h.area_sqm)} m² · 最短租期 ${e(h.min_lease_months)} 个月</p>
    <p>${e(h.address_detail || h.district)}</p><p>${e(h.available_time_note || "看房时间由房东确认")}</p>
    <div class="row">${actions}</div></div></section>${h.description ? panel("房源说明",`<p class="review-body">${e(h.description)}</p>`) : ""}
    <h2 class="page-subheading">租住评价</h2>${list(reviews,r=>panel(`评分 ${e(r.rating)} / 5`,`<p class="review-body">${e(r.content)}</p>`,"","h3"),"暂无租住评价","h3")}`;
}

export async function favorites() {
  const rows = await items("/me/favorites");
  return head("我的收藏", "在这里找回你收藏的房源。") + (rows.length
    ? `<div class="grid">${rows.map(h => h.status === "listed" ? houseCard(h) : panel(`房源编号 ${e(h.listing_id)}`, "<p class=\"muted\">该房源已下架。</p>")).join("")}</div>`
    : empty("还没有收藏房源", "浏览房源时可在详情页添加收藏。"));
}
