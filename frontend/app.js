import { getSession, restoreSession, send, setSession } from "./api.js";
import { $, action, empty, escape as e, toast } from "./ui.js";
import { catalog, labels, menus, role, roles } from "./view-state.js";
import { loginMode as showLogin, registrationEnabled } from "./features/account.js";
import { createActions } from "./features/actions.js";
import { home, detail, favorites } from "./features/catalog.js";
import { mountSearchAgent, searchAgent } from "./features/search-agent.js";
import { appointments, bills, messages, rentals } from "./features/rentals.js";
import { announcements, audit, listings, reports, reviewHistory, support } from "./features/operations.js";
import { adminOverview, mountWorkbenchRange, operatorOverview, payments } from "./features/workbench.js";

let renderNonce = 0;
const loginMode = register => showLogin(register, render);
const pages = { home, searchAgent, detail, favorites, appointments, bills, messages, rentals, audit, listings,
  operations: operatorOverview, adminOverview, payments, support, reports, reviewHistory, announcements };
const acts = createActions(render, loginMode);

function shell(name) {
  $("#navigation").innerHTML = (menus[role()] || menus.guest).map(key => `<a href="#${key}" ${key === name ? 'aria-current="page"' : ""}>${labels[key]}</a>`).join("");
  $("#breadcrumb").textContent = name === "detail" ? "房源详情" : labels[name] || "找好房";
  $("#identity").textContent = roles[role()] || "访客";
  $("#account").textContent = role() === "guest" ? (registrationEnabled ? "登录 / 注册" : "登录") : "退出登录";
}

async function render() {
  const version = ++renderNonce;
  const [pageName, rawId] = location.hash.slice(1).split("/");
  const name = Object.hasOwn(pages, pageName) && (pageName==="detail" || menus[role()]?.includes(pageName)) ? pageName : "home";
  shell(name);
  $("#main").innerHTML = '<p role="status">正在加载…</p>';
  try {
    const content = await pages[name](Number(rawId));
    if (version !== renderNonce) return;
    $("#main").innerHTML=content;
    if (name === "searchAgent") mountSearchAgent($("#agent-search"));
    if (name === "adminOverview" || name === "operations") mountWorkbenchRange($("#main"), render);
    if (name==="home") $("#search").onsubmit = event => {
      event.preventDefault();
      catalog.filters=new URLSearchParams([...new FormData(event.currentTarget)].filter(([,value])=>value!==""));
      catalog.page=1; render();
    };
  } catch (error) {
    if (version !== renderNonce) return;
    shell(name);
    $("#main").innerHTML=`${name==="home"?'<section class="hero"><div class="hero-copy"><h1>让理想生活，<br>有处安放。</h1><p>寓见房屋租赁</p></div><img src="./assets/living.jpg" alt="客厅示意"></section>':""}${empty("暂时无法显示",e(error.message))}${action("重新加载","retry")}`;
  }
}

$("#close-dialog").onclick = () => $("#dialog").close();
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
window.addEventListener("hashchange",render);
render();
