import { getSession, restoreSession, send, setSession } from "./api.js";
import { $, action, empty, escape as e, toast } from "./ui.js";
import { labels, menus, role, roles, tenantNavigation, tenantPersonalLinks } from "./view-state.js";
import { loginMode as showLogin, registrationEnabled } from "./features/account.js";
import { createActions } from "./features/actions.js";
import { home, homeFilters, homeIntro, homeLocation, applyHomeFilters, mountHomeFilters, detail, favorites, observeListingCovers } from "./features/catalog.js";
import { mountHomeHero } from "./features/home-hero.js";
import { mountSearchAgent, searchAgent } from "./features/search-agent.js";
import { chat, mountChat } from "./features/chat-room.js";
import { appointments, bills, messages, rentals } from "./features/rentals.js";
import { announcements, audit, listings, reports, reviewHistory, support } from "./features/operations.js";
import { adminOverview, mountWorkbenchRange, operatorOverview, payments } from "./features/workbench.js";

let renderNonce = 0;
let unmountHome;
let unobserveCovers;
let unmountChat;
let lastHomeHash = "#home";
const loginMode = register => showLogin(register, render);
const pages = { home, searchAgent, chat, detail, favorites, appointments, bills, messages, rentals, audit, listings,
  operations: operatorOverview, adminOverview, payments, support, reports, reviewHistory, announcements };
const acts = createActions(render, loginMode);
const tenantAccount = $("#tenant-account");
const tenantAvatar = $("#tenant-avatar");
const tenantMenu = $("#tenant-menu");
const account = $("#account");
$("#tenant-links").innerHTML = Object.entries(tenantPersonalLinks)
  .map(([key, label]) => `<a href="#${key}">${e(label)}</a>`).join("");

function setTenantMenu(open) {
  tenantMenu.hidden = !open;
  tenantAvatar.setAttribute("aria-expanded", String(open));
}

function shell(name) {
  document.body.dataset.page = name;
  const identity = role();
  const nav = $("#navigation");
  if (nav.dataset.role !== identity) {
    nav.dataset.role = identity;
    const navigation = identity === "tenant" ? tenantNavigation : (menus[identity] || menus.guest);
    nav.innerHTML = navigation.map(key => `<a href="#${key}">${labels[key]}</a>`).join("");
  }
  nav.querySelector("[aria-current]")?.removeAttribute("aria-current");
  const active = nav.querySelector(`[href="#${name === "detail" ? "home" : name}"]`);
  if (active) {
    active.setAttribute("aria-current", name === "detail" ? "location" : "page");
    const link = active.getBoundingClientRect();
    const bounds = nav.getBoundingClientRect();
    if (link.right > bounds.right) nav.scrollLeft += link.right - bounds.right;
    else if (link.left < bounds.left) nav.scrollLeft -= bounds.left - link.left;
  }
  setTenantMenu(false);
  tenantMenu.querySelector("[aria-current]")?.removeAttribute("aria-current");
  tenantMenu.querySelector(`[href="#${name}"]`)?.setAttribute("aria-current", "page");
  tenantAccount.hidden = identity !== "tenant";
  account.hidden = identity === "tenant";
  $("#identity").textContent = roles[identity] || "访客";
  account.textContent = identity === "guest" ? (registrationEnabled ? "登录 / 注册" : "登录") : "退出登录";
}

function goHome(hash) {
  if (location.hash === hash) render(true);
  else location.hash = hash;
}

async function renderHome(params, version, moveFocus) {
  const filters = homeFilters(params);
  const requested = Number(params.get("page") || 1);
  const page = Number.isInteger(requested) ? Math.max(1, Math.min(100000, requested)) : 1;
  lastHomeHash = homeLocation(filters, page);
  if (!unmountHome) {
    $("#main").innerHTML = homeIntro() + '<section id="home-results" aria-label="房源列表"></section>';
    unmountHome = mountHomeHero($(".home-hero"));
    mountHomeFilters($("#search"), selected => goHome(homeLocation(selected)));
  }
  applyHomeFilters($("#search"), filters);
  const results = $("#home-results");
  results.setAttribute("aria-busy", "true");
  if (!results.children.length) results.innerHTML = '<p role="status">正在加载房源…</p>';
  try {
    const { markup, actualPage } = await home(page, filters);
    if (version !== renderNonce) return;
    lastHomeHash = homeLocation(filters, actualPage);
    if (actualPage !== requested) history.replaceState(history.state, "", lastHomeHash);
    unobserveCovers?.();
    results.innerHTML = markup;
    unobserveCovers = observeListingCovers(results);
    const jump = $("#page-jump");
    if (jump) jump.onsubmit = event => {
      event.preventDefault();
      goHome(homeLocation(filters, Number(new FormData(jump).get("page"))));
    };
    if (moveFocus) $("#home-results-title").focus();
  } catch (error) {
    if (version !== renderNonce) return;
    unobserveCovers?.();
    results.innerHTML = `${empty("暂时无法加载房源",e(error.message))}${action("重新加载","retry")}`;
    if (moveFocus) $("[data-action=retry]", results).focus();
  } finally {
    if (version === renderNonce) results.removeAttribute("aria-busy");
  }
}

async function render(moveFocus = false) {
  const version = ++renderNonce;
  const [route, query] = location.hash.slice(1).split("?", 2);
  const [pageName, rawId] = route.split("/");
  const name = Object.hasOwn(pages, pageName) && (pageName==="detail" || menus[role()]?.includes(pageName)) ? pageName : "home";
  shell(name);
  unmountChat?.();
  unmountChat = undefined;
  if (name === "home") return renderHome(new URLSearchParams(query), version, moveFocus === true && Boolean(unmountHome));
  unobserveCovers?.();
  unobserveCovers = undefined;
  unmountHome?.();
  unmountHome = undefined;
  if (moveFocus === true) window.scrollTo(0, 0);
  $("#main").innerHTML = '<p role="status">正在加载…</p>';
  try {
    const content = await (name === "detail" ? detail(Number(rawId), lastHomeHash) :
      name === "messages" ? messages(new URLSearchParams(query).get("conversation")) : pages[name](Number(rawId)));
    if (version !== renderNonce) return;
    $("#main").innerHTML=content;
    if (name === "favorites") unobserveCovers = observeListingCovers($("#main"));
    if (moveFocus === true) {
      const heading = $("#main h1");
      if (heading) { heading.tabIndex = -1; heading.focus({ preventScroll: true }); }
    }
    if (name === "searchAgent") mountSearchAgent($("#agent-search"));
    if (name === "chat") unmountChat = mountChat($("#chat-room"), new URLSearchParams(query));
    if (name === "adminOverview" || name === "operations") mountWorkbenchRange($("#main"), render);
  } catch (error) {
    if (version !== renderNonce) return;
    shell(name);
    $("#main").innerHTML=`${empty("暂时无法显示",e(error.message))}${action("重新加载","retry")}`;
  }
}

$("#close-dialog").onclick = () => $("#dialog").close();
$(".skip").onclick = event => { event.preventDefault(); $("#main").focus(); };
async function signOut(button) {
  button.disabled = true;
  try { await send("/auth/logout"); }
  catch (error) { toast(error.message); if (getSession()) return; }
  finally { button.disabled = false; }
  setSession(null);
  if (location.hash !== "#home") history.pushState(null, "", "#home");
  const homeRender = render();
  account.focus({preventScroll: true});
  await homeRender;
}

account.onclick = () => getSession() ? signOut(account) : loginMode(false);
$("#tenant-logout").onclick = event => signOut(event.currentTarget);
tenantAvatar.onclick = () => setTenantMenu(tenantMenu.hidden);
tenantMenu.addEventListener("click", event => {
  if (!event.target.closest("a")) return;
  setTenantMenu(false);
  tenantAvatar.focus({preventScroll: true});
});
document.addEventListener("click", event => {
  if (!tenantMenu.hidden && !tenantAccount.contains(event.target)) setTenantMenu(false);
});
tenantAccount.addEventListener("focusout", event => {
  if (event.relatedTarget && !tenantAccount.contains(event.relatedTarget)) setTenantMenu(false);
});
document.addEventListener("keydown", event => {
  if (event.key !== "Escape" || tenantMenu.hidden) return;
  setTenantMenu(false);
  tenantAvatar.focus({preventScroll: true});
});
$("#main").addEventListener("click", async event => {
  const button=event.target.closest("[data-action]");
  if (!button || !Object.hasOwn(acts,button.dataset.action)) return;
  try { await acts[button.dataset.action](Number(button.dataset.id),button); }
  catch (error) { toast(error.message); }
});
function checkListingPhoto(event) {
  const image = event.target;
  if (!(image instanceof HTMLImageElement) || !image.parentElement?.classList.contains("listing-photo")) return;
  const unavailable = event.type === "error" || image.naturalWidth <= 1 || image.naturalHeight <= 1;
  image.hidden = unavailable;
  image.previousElementSibling.hidden = !unavailable;
}
$("#main").addEventListener("load", checkListingPhoto, true);
$("#main").addEventListener("error", checkListingPhoto, true);
$("#main").innerHTML = '<p role="status">正在检查登录状态…</p>';
account.disabled = true;
await restoreSession();
account.disabled = false;
window.addEventListener("hashchange", () => render(true));
render();
