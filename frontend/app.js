import { api, getSession, restoreSession, send, setSession } from "./api.js";
import { $, action, empty, escape as e, toast } from "./ui.js";
import { asset, labels, menus, profileNavigation, role, roles } from "./view-state.js";
import { loginMode as showLogin, registrationEnabled } from "./features/account.js";
import { defaultAvatar, mountPersonal, personal } from "./features/personal.js";
import { createActions } from "./features/actions.js";
import { home, homeFilters, homeIntro, homeLocation, applyHomeFilters, mountHomeFilters, detail, favorites, observeListingCovers } from "./features/catalog.js";
import { mountHomeHero } from "./features/home-hero.js";
import { showEntryAnnouncements } from "./features/announcements.js";
import { mountSearchAgent, searchAgent } from "./features/search-agent.js";
import { chat, mountChat } from "./features/chat-room.js";
import { appointments, bills, messages, rentals } from "./features/rentals.js";
import { announcements, audit, listings, reports, reviewHistory, support } from "./features/operations.js";
import { adminOverview, mountWorkbenchRange, operatorOverview, payments } from "./features/workbench.js";
import { mountDailyBars } from "./features/operations-trends.js";
import { mountHostMonitor } from "./features/host-monitor.js";

let renderNonce = 0;
let unmountHome;
let unobserveCovers;
let unmountChat;
let unmountHostMonitor;
let lastHomeHash = "#home";
const loginMode = register => showLogin(register, render);
const pages = { home, searchAgent, chat, detail, favorites, appointments, bills, messages, rentals, audit, listings, personal,
  operations: operatorOverview, adminOverview, payments, support, reports, reviewHistory, announcements };
const acts = createActions(render, loginMode);
const profileAccount = $("#profile-account");
const profileAvatar = $("#profile-avatar");
const profileMenu = $("#profile-menu");
const profilePhoto = $("#profile-photo");
const account = $("#account");
const profileIcons = {
  favorites: "M12 3l2.8 5.7 6.2.9-4.5 4.4 1 6.2-5.5-2.9-5.5 2.9 1-6.2L3 9.6l6.2-.9z",
  appointments: "M4 6h16v14H4zM8 3v6m8-6v6M4 11h16",
  rentals: "M6 3h8l4 4v14H6zM14 3v5h4M9 12h6m-6 4h6",
  bills: "M5 3h14v18l-3-2-4 2-4-2-3 2zM8 8h8m-8 4h8",
  messages: "M18 9a6 6 0 0 0-12 0v5l-2 3h16l-2-3zm-8 11a2 2 0 0 0 4 0",
  support: "M4 12a8 8 0 0 1 16 0v4a4 4 0 0 1-4 4h-3M4 11h3v6H4zm13 0h3v6h-3z",
  listings: "M3 11l9-8 9 8M5 10v10h14V10m-9 10v-5h4v5",
  personal: "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zm-7 8v-1a7 5 0 0 1 14 0v1",
  logout: "M12 4H5v16h7m2-12 4 4-4 4m-5-4h10",
};
const profileIcon = key => `<svg class="profile-link-icon" viewBox="0 0 24 24" fill="none"
  stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${profileIcons[key]}"/></svg>`;
$("#profile-logout").insertAdjacentHTML("afterbegin", profileIcon("logout"));

let unreadRequest = 0;
async function updateNotificationBadge() {
  const count = $("#profile-notification-count");
  const session = getSession();
  if (!count || !session || document.hidden) return;
  const request = ++unreadRequest;
  try {
    const {unread} = await api("/me/notifications/unread");
    if (request !== unreadRequest || session !== getSession()) return;
    for (const badge of [count, $("#room-platform-notification-count")].filter(Boolean)) {
      badge.hidden = !(unread > 0);
      badge.textContent = badge.hidden ? "" : unread > 99 ? "99+" : String(unread);
      badge.setAttribute("aria-label", `${unread} 条未读通知`);
    }
    $(".profile-notification-dot").hidden = !(unread > 0);
    if (unread > 0) profileAvatar.setAttribute("aria-description", `${unread} 条未读通知`);
    else profileAvatar.removeAttribute("aria-description");
  } catch {}
}

function setProfileMenu(open) {
  profileMenu.hidden = !open;
  profileAvatar.setAttribute("aria-expanded", String(open));
  if (open) updateNotificationBadge();
}

function shell(name) {
  document.body.dataset.page = name;
  const identity = role();
  const profile = profileNavigation[identity];
  const nav = $("#navigation");
  if (nav.dataset.role !== identity) {
    nav.dataset.role = identity;
    const navigation = profile?.primary || menus[identity] || menus.guest;
    nav.innerHTML = navigation.map(key => `<a href="#${key}">${labels[key]}</a>`).join("");
    $("#profile-links").innerHTML = Object.entries(profile?.personal || {})
      .map(([key, label]) => `<a href="#${key}">${profileIcon(key)}<span>${e(label)}</span>${
        key === "messages" ? '<span id="profile-notification-count" class="profile-unread" hidden></span>' : ""}</a>`).join("");
    if (profile) {
      const label = `${roles[identity]}个人菜单`;
      profileAvatar.setAttribute("aria-label", label);
      profileMenu.setAttribute("aria-label", label);
    }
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
  setProfileMenu(false);
  profileMenu.querySelector("[aria-current]")?.removeAttribute("aria-current");
  profileMenu.querySelector(`[href="#${name}"]`)?.setAttribute("aria-current", "page");
  profileAccount.hidden = !profile;
  account.hidden = Boolean(profile);
  if (profile) {
    const photo = asset(getSession()?.avatar_url, defaultAvatar(identity));
    if (profilePhoto.getAttribute("src") !== photo) profilePhoto.src = photo;
    profilePhoto.hidden = false;
    updateNotificationBadge();
  } else {
    profilePhoto.hidden = true;
    profilePhoto.removeAttribute("src");
  }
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
  unmountHostMonitor?.();
  unmountHostMonitor = undefined;
  if (name === "home") return renderHome(new URLSearchParams(query), version, moveFocus === true && Boolean(unmountHome));
  unobserveCovers?.();
  unobserveCovers = undefined;
  unmountHome?.();
  unmountHome = undefined;
  if (moveFocus === true) window.scrollTo(0, 0);
  $("#main").innerHTML = '<p role="status">正在加载…</p>';
  try {
    const content = await (name === "detail" ? detail(Number(rawId), lastHomeHash) :
      name === "operations" ? operatorOverview(new URLSearchParams(query)) :
      name === "messages" ? messages(new URLSearchParams(query).get("conversation")) : pages[name](Number(rawId)));
    if (version !== renderNonce) return;
    $("#main").innerHTML=content;
    if (name === "favorites") unobserveCovers = observeListingCovers($("#main"));
    if (moveFocus === true) {
      const heading = $("#main h1");
      if (heading) { heading.tabIndex = -1; heading.focus({ preventScroll: true }); }
    }
    if (name === "searchAgent") mountSearchAgent($("#agent-search"));
    if (name === "chat") {
      unmountChat = mountChat($("#chat-room"), new URLSearchParams(query));
      updateNotificationBadge();
    }
    if (name === "personal") mountPersonal($("#personal-page"), render);
    if (name === "messages" && !query && profileNavigation[role()]) {
      const ids = [...document.querySelectorAll("[data-unread-notification]")].map(item => Number(item.dataset.unreadNotification));
      if (ids.length) send("/me/notifications/read", {ids}).then(updateNotificationBadge).catch(() => {});
    }
    if (name === "adminOverview") mountWorkbenchRange($("#main"), render);
    if (name === "operations") mountDailyBars($(".business-trend"));
    if (name === "adminOverview") unmountHostMonitor = mountHostMonitor($("#host-monitor"));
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
$("#profile-logout").onclick = event => signOut(event.currentTarget);
profileAvatar.onclick = () => setProfileMenu(profileMenu.hidden);
profilePhoto.addEventListener("error", () => {
  const fallback = defaultAvatar(role());
  if (profilePhoto.getAttribute("src") !== fallback) profilePhoto.src = fallback;
});
setInterval(updateNotificationBadge, 15000);
document.addEventListener("visibilitychange", updateNotificationBadge);
profileMenu.addEventListener("click", event => {
  if (!event.target.closest("a")) return;
  setProfileMenu(false);
  profileAvatar.focus({preventScroll: true});
});
document.addEventListener("click", event => {
  if (!profileMenu.hidden && !profileAccount.contains(event.target)) setProfileMenu(false);
});
profileAccount.addEventListener("focusout", event => {
  if (event.relatedTarget && !profileAccount.contains(event.relatedTarget)) setProfileMenu(false);
});
document.addEventListener("keydown", event => {
  if (event.key !== "Escape" || profileMenu.hidden) return;
  setProfileMenu(false);
  profileAvatar.focus({preventScroll: true});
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
showEntryAnnouncements();
