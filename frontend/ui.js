export const $ = (selector, root = document) => root.querySelector(selector);
export const escape = value => String(value ?? "").replace(/[&<>"']/g, c => (
  { "&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;" }[c]
));
export const cash = value => new Intl.NumberFormat("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(value);
export const money = value => `¥${cash(value)}`;
export const text = (label, name, kind = "text", extra = "") => `<label>${label}<input name="${name}" type="${kind}" ${extra}></label>`;
export const note = (label, name, extra = "") => `<label>${label}<textarea name="${name}" rows="3" ${extra}></textarea></label>`;
export const pick = (label, name, options) => `<label>${label}<select name="${name}">${options.map(([value, title]) => `<option value="${value}">${title}</option>`).join("")}</select></label>`;
export const action = (label, name, id, primary = false) => `<button type="button" data-action="${name}" data-id="${Number(id) || 0}" class="${primary ? "primary" : ""}">${label}</button>`;
export const empty = (heading, sub = "", level = "h2") => `<section class="panel empty-state"><${level}>${heading}</${level}>${sub ? `<p class="muted">${sub}</p>` : ""}</section>`;
export const panel = (heading, detail, controls = "", level = "h2") => `<article class="panel"><header class="panel-header"><${level}>${heading}</${level}>${controls ? `<div class="panel-actions">${controls}</div>` : ""}</header>${detail}</article>`;

let timer;
export function toast(message) {
  const element = $("#toast");
  element.textContent = message;
  element.hidden = false;
  clearTimeout(timer);
  timer = setTimeout(() => { element.hidden = true; }, 3500);
}

export function formDialog(title, fields, submit, handler) {
  $("#dialog-title").textContent = title;
  $("#dialog-body").innerHTML = `<form class="stack">${fields}<div class="error" role="alert"></div><button class="primary" type="submit">${submit}</button></form>`;
  const form = $("#dialog-body form");
  form.addEventListener("submit", async event => {
    event.preventDefault();
    const button = $("button[type=submit]", form);
    button.disabled = true;
    $(".error", form).textContent = "";
    try {
      await handler(new FormData(form));
      $("#dialog").close();
    } catch (error) {
      $(".error", form).textContent = error.message;
    } finally { button.disabled = false; }
  });
  if (!$("#dialog").open) $("#dialog").showModal();
  return form;
}
