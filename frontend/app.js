import { getSession, restoreSession, send, setSession } from "./api.js";
import { $, action, empty, escape as e, toast } from "./ui.js";
import { labels, menus, role, roles } from "./view-state.js";
import { loginMode as showLogin, registrationEnabled } from "./features/account.js";
import { createActions } from "./features/actions.js";
import { home, homeFilters, homeIntro, homeLocation, detail, favorites } from "./features/catalog.js";
import { mountHomeHero } from "./features/home-hero.js";
import { mountSearchAgent, searchAgent } from "./features/search-agent.js";
import { appointments, bills, messages, rentals } from "./features/rentals.js";
import { announcements, audit, listings, reports, reviewHistory, support } from "./features/operations.js";
import { adminOverview, mountWorkbenchRange, operatorOverview, payments } from "./features/workbench.js";

let renderNonce = 0;
let unmountHome;
let lastHomeHash = "#home";
const loginMode = register => showLogin(register, render);
const pages = { home, searchAgent, detail, favorites, appointments, bills, messages, rentals, audit, listings,
  operations: operatorOverview, adminOverview, payments, support, reports, reviewHistory, announcements };
const acts = createActions(render, loginMode);

function shell(name) {
  document.body.dataset.page = name;
  $("#navigation").innerHTML = (menus[role()] || menus.guest).map(key => `<a href="#${key}" ${key === name ? 'aria-current="page"' : ""}>${labels[key]}</a>`).join("");
  $("#breadcrumb").textContent = name === "detail" ? "房源详情" : labels[name] || "找好房";
  $("#identity").textContent = roles[role()] || "访客";
  $("#account").textContent = role() === "guest" ? (registrationEnabled ? "登录 / 注册" : "登录") : "退出登录";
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
    $("#main").innerHTML = homeIntro(filters) + '<section id="home-results" aria-label="房源列表"></section>';
    unmountHome = mountHomeHero($(".home-hero"));
    $("#search").onsubmit = event => {
      event.preventDefault();
      goHome(homeLocation(homeFilters(new URLSearchParams(new FormData(event.currentTarget)))));
    };
  }
  for (const input of $("#search").querySelectorAll("input")) {
    input.value = filters.get(input.name) || "";
  }
  const results = $("#home-results");
  results.setAttribute("aria-busy", "true");
  if (!results.children.length) results.innerHTML = '<p role="status">正在加载房源…</p>';
  try {
    const { markup, actualPage } = await home(page, filters);
    if (version !== renderNonce) return;
    lastHomeHash = homeLocation(filters, actualPage);
    if (actualPage !== requested) history.replaceState(history.state, "", lastHomeHash);
    results.innerHTML = markup;
    const jump = $("#page-jump");
    if (jump) jump.onsubmit = event => {
      event.preventDefault();
      goHome(homeLocation(filters, Number(new FormData(jump).get("page"))));
    };
    if (moveFocus) $("#home-results-title").focus();
  } catch (error) {
    if (version !== renderNonce) return;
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
  if (name === "home") return renderHome(new URLSearchParams(query), version, moveFocus === true && Boolean(unmountHome));
  unmountHome?.();
  unmountHome = undefined;
  $("#main").innerHTML = '<p role="status">正在加载…</p>';
  try {
    const content = await (name === "detail" ? detail(Number(rawId), lastHomeHash) : pages[name](Number(rawId)));
    if (version !== renderNonce) return;
    $("#main").innerHTML=content;
    if (name === "searchAgent") mountSearchAgent($("#agent-search"));
    if (name === "adminOverview" || name === "operations") mountWorkbenchRange($("#main"), render);
  } catch (error) {
    if (version !== renderNonce) return;
    shell(name);
    $("#main").innerHTML=`${empty("暂时无法显示",e(error.message))}${action("重新加载","retry")}`;
  }
}

$("#close-dialog").onclick = () => $("#dialog").close();
$(".skip").onclick = event => { event.preventDefault(); $("#main").focus(); };
$("#account").onclick = async () => {
  if (!getSession()) return loginMode(false);
  try { await send("/auth/logout"); } catch (error) { toast(error.message); if (getSession()) return; }
  setSession(null); location.hash="home"; render();
};
$("#main").addEventListener("click", async event => {
  const button=event.target.closest("[data-action]");
  if (!button || !Object.hasOwn(acts,button.dataset.action)) return;
  try { await acts[button.dataset.action](Number(button.dataset.id),button); }
  catch (error) { toast(error.message); }
});
$("#main").innerHTML = '<p role="status">正在检查登录状态…</p>';
$("#account").disabled = true;
await restoreSession();
$("#account").disabled = false;
window.addEventListener("hashchange", () => render(true));
render();
