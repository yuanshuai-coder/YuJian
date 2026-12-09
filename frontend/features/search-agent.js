import { api, send } from "../api.js";
import { $, escape as e, money } from "../ui.js";
import { head, listingPhoto } from "../view-state.js";

const moneyFields = ["budget_min", "budget"];
const fields = ["district", "layout", ...moneyFields, "lease_months", "allow_pet"];

const renderedValue = (field, value) => value == null ? "" : field === "allow_pet" ? (value ? "yes" : "") : String(value);

function options(list, selected) {
  const values = [...new Set([...list, ...(selected ? [selected] : [])])];
  return `<option value="">不限</option>${values.map(value =>
    `<option value="${e(value)}"${selected === value ? " selected" : ""}>${e(value)}</option>`).join("")}`;
}

function card(house, reasons = []) {
  return `<article class="agent-card">
    ${listingPhoto(house.cover, true)}
    <div class="agent-card-info">
      <a class="agent-listing-link" href="#detail/${Number(house.listing_id)}">${e(house.district)} · ${e(house.layout)}</a>
      <div class="agent-card-facts"><strong>${money(house.rent_monthly)}</strong> / 月 · ${e(house.area_sqm)} m²</div>
      ${reasons.length ? `<details><summary>推荐理由</summary><ul class="agent-reasons">${reasons.map(reason => `<li>${e(reason)}</li>`).join("")}</ul></details>` : ""}
    </div>
    <label class="agent-compare-choice"><input type="checkbox" name="compare" aria-label="对比 ${e(house.district)} ${e(house.layout)}" value="${Number(house.listing_id)}">对比</label>
  </article>`;
}

function priceSummary(filters) {
  const {budget_min: min, budget: max} = filters || {};
  if (min != null && max != null) return `${Number(min)}–${Number(max)} 元/月`;
  if (min != null) return `${Number(min)} 元/月以上`;
  if (max != null) return `${Number(max)} 元/月以内`;
  return "";
}

function bubble(message, speaker = "assistant") {
  const assistant = speaker === "assistant";
  return `<div class="agent-message agent-${speaker}">
    ${assistant ? '<span class="agent-avatar" aria-hidden="true">寓</span>' : ""}
    <div class="agent-message-content">
      <span class="agent-speaker">${assistant ? "找房助手" : "你"}</span>
      <p class="agent-bubble">${e(message)}</p>
    </div>
  </div>`;
}

const welcome = () => bubble("你好！说说你的预算、想住的区域，或其他在意的事，我帮你一起找。");

function results(data) {
  if (!data) return welcome();
  const notices = (data.notices || []).map(notice => `<p class="agent-notice">${e(notice)}</p>`).join("");
  const text = data.reply || data.question?.text;
  const reply = text ? bubble(text) : "";
  if (data.question || !data.candidates) return `${reply}<div class="agent-result-extra">${notices}</div>`;
  if (data.status === "no_match") return `${reply}<div class="agent-result-extra">${notices}<h2 class="agent-result-label">暂无符合条件的房源</h2></div>`;
  const { items, total, page, page_size: pageSize } = data.candidates;
  const recommended = new Set(data.recommendations.map(item => item.listing.listing_id));
  const remaining = items.filter(house => !recommended.has(house.listing_id));
  return `${reply}<div class="agent-result-extra">${notices}<section class="agent-result-list" aria-label="推荐房源"><h2 class="agent-result-label">推荐房源</h2>
    ${data.recommendations.map(item => card(item.listing, item.reasons)).join("")}</section>
    ${remaining.length ? `<details class="agent-result-list"><summary>更多匹配房源（本页 ${remaining.length} 套）</summary>${remaining.map(house => card(house)).join("")}</details>` : ""}
    <div class="row agent-result-actions">
      <button type="button" data-agent="compare" disabled>对比所选房源</button>
      ${page > 1 ? `<button type="button" data-agent="page" data-page="${page - 1}">上一页</button>` : ""}
      ${page * pageSize < total ? `<button type="button" data-agent="page" data-page="${page + 1}">下一页</button>` : ""}
    </div><div id="agent-comparison"></div></div>`;
}

export async function searchAgent() {
  const [context, available] = await Promise.all([api("/me/search-context"), api("/agent/search/options")]);
  const saved = context?.filters || context || {};
  const budget = e(saved.budget);
  const lease = e(saved.lease_months);
  return head("智能找房", "按你的需求找房，并说明每套房源的推荐理由。") + `
    <div id="agent-search" data-session="${e(context?.session_id)}">
      <form class="agent-chat">
        <details class="panel agent-conditions">
        <summary><span>找房条件</span><span class="muted" id="agent-price-summary">${e(priceSummary(saved))}</span></summary>
        <div class="agent-filters">
          <div class="agent-field"><label for="agent-district">区域</label><select id="agent-district" name="district">${options(available.district, saved.district)}</select></div>
          <div class="agent-field"><label for="agent-layout">户型</label><select id="agent-layout" name="layout">${options(available.layout, saved.layout)}</select></div>
          <label>月租下限（元）<input name="budget_min" type="number" min="0" max="99999999.99" step="0.01" value="${e(saved.budget_min)}"></label>
          <label>月租上限（元）<input name="budget" type="number" min="0" max="99999999.99" step="0.01" value="${budget}"></label>
          <label>预计租期（月）<input name="lease_months" type="number" min="1" max="120" step="1" value="${lease}"></label>
          <div class="agent-field"><label for="agent-pets">宠物要求</label><select id="agent-pets" name="allow_pet"><option value="">不限</option>
            <option value="yes"${saved.allow_pet ? " selected" : ""}>需要可养宠物</option></select></div>
        </div>
        <div class="row">
          <button type="button" data-agent="clear">清空条件</button>
        </div>
        </details>
        <section class="agent-conversation" aria-label="找房对话" tabindex="0">
          <div id="agent-turns"></div>
          <div id="agent-results" aria-live="polite">${context?.session_id ? results(context) : welcome()}</div>
          <div id="agent-pending"></div>
        </section>
        <div class="agent-composer panel">
          <label for="agent-message" class="visually-hidden">找房需求</label>
          <textarea id="agent-message" name="message" rows="2" maxlength="500"
            placeholder="例如：想找月租 1400 左右的一室一厅"></textarea>
          <div class="agent-composer-actions">
            <p role="status" id="agent-status"></p>
            <button type="submit" name="skip">按现有条件找房</button>
            <button class="primary" type="submit">发送</button>
          </div>
        </div>
      </form>
    </div>`;
}

function comparison(listings) {
  const facts = [["月租", "rent_monthly"], ["押金", "deposit_amount"], ["服务费", "service_fee"],
    ["其他费用", "other_fee"], ["最短租期", "min_lease_months"]];
  return `<section class="panel"><h2>房源对比</h2><div class="agent-table"><table>
    <thead><tr><th scope="col">项目</th>${listings.map(house =>
      `<th scope="col"><a href="#detail/${Number(house.listing_id)}">${e(house.district)} · ${e(house.layout)}</a></th>`).join("")}</tr></thead>
    <tbody>${facts.map(([label, key]) => `<tr><th scope="row">${label}</th>${listings.map(house =>
      `<td>${house[key] == null ? "未标注" : key === "min_lease_months" ? `${e(house[key])} 个月` : money(house[key])}</td>`).join("")}</tr>`).join("")}</tbody>
    </table></div></section>`;
}

export function mountSearchAgent(root) {
  const form = $("form", root);
  const result = $("#agent-results", root);
  const turns = $("#agent-turns", root);
  const pendingTurn = $("#agent-pending", root);
  const conversation = $(".agent-conversation", root);
  const status = $("#agent-status", root);
  let initial = Object.fromEntries(fields.map(field => [field, root.dataset.session ? form.elements[field].value : ""]));
  let busy = false;
  const chosen = () => [...root.querySelectorAll("input[name=compare]:checked")].map(input => input.value);

  async function perform(operation, pending) {
    if (busy) return;
    busy = true;
    const controls = [...root.querySelectorAll("button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled)")];
    controls.forEach(control => { control.disabled = true; });
    status.textContent = pending;
    try {
      await operation();
      status.textContent = "";
    } catch (error) {
      status.textContent = error.message;
    } finally {
      controls.forEach(control => { control.disabled = false; });
      busy = false;
    }
  }

  function update(data, returnToComposer = false) {
    root.dataset.session = data?.session_id || "";
    initial = Object.fromEntries(fields.map(field => {
      const input = form.elements[field];
      const value = renderedValue(field, data?.filters?.[field]);
      if (value && input instanceof HTMLSelectElement && ![...input.options].some(option => option.value === value)) {
        input.add(new Option(value, value));
      }
      input.value = value;
      return [field, value];
    }));
    form.elements.message.value = "";
    $("#agent-price-summary", root).textContent = priceSummary(data?.filters);
    result.innerHTML = results(data);
    requestAnimationFrame(() => {
      conversation.scrollTop = data ? result.offsetTop : 0;
      if (returnToComposer || data?.question) form.elements.message.focus({preventScroll:true});
    });
  }

  function query(body, turn) {
    const session = root.dataset.session;
    return perform(async () => {
      if (turn) {
        pendingTurn.innerHTML = bubble(turn, "user");
        conversation.scrollTop = conversation.scrollHeight;
      }
      try {
        const data = await send("/agent/search", { ...body, ...(session ? { session_id: session } : {}) });
        if (turn) {
          const previous = $(".agent-message", result);
          if (previous) turns.append(previous);
          turns.append(pendingTurn.firstElementChild);
        }
        update(data, Boolean(turn));
      } finally {
        pendingTurn.replaceChildren();
      }
    }, "正在查找房源…");
  }

  form.addEventListener("submit", event => {
    event.preventDefault();
    const message = form.elements.message.value.trim();
    const filters = Object.fromEntries(fields.flatMap(field => {
      const value = form.elements[field].value;
      if (value === initial[field]) return [];
      return [[field, value === "" ? null : field === "allow_pet" ? true : field === "lease_months" ? Number(value) : value]];
    }));
    if (moneyFields.some(field => Object.hasOwn(filters, field))) {
      for (const field of moneyFields) filters[field] = form.elements[field].value || null;
      if (filters.budget_min !== null && filters.budget !== null && Number(filters.budget_min) > Number(filters.budget)) {
        status.textContent = "月租下限不能高于上限。";
        return;
      }
    }
    query({ message, filters, skip_clarification: event.submitter?.name === "skip" || !message },
          message || "按已选条件找房");
  });

  root.addEventListener("change", event => {
    if (event.target.name !== "compare") return;
    if (chosen().length > 3) {
      event.target.checked = false;
      status.textContent = "最多同时对比三套房源。";
    } else {
      status.textContent = "";
    }
    $("[data-agent=compare]", result).disabled = chosen().length < 2;
  });

  root.addEventListener("click", event => {
    const control = event.target.closest("[data-agent]");
    if (!control) return;
    if (control.dataset.agent === "clear") {
      perform(async () => {
        await send("/me/search-context", undefined, "DELETE");
        turns.replaceChildren();
        update(null);
      }, "正在清空找房条件…");
    }
    if (control.dataset.agent === "page") {
      query({ page: Number(control.dataset.page), skip_clarification: true });
    }
    if (control.dataset.agent === "compare") {
      const params = new URLSearchParams(chosen().map(id => ["ids", id]));
      perform(async () => {
        const comparisonPanel = $("#agent-comparison", result);
        comparisonPanel.innerHTML = comparison(await api(`/listings/compare?${params}`));
        comparisonPanel.scrollIntoView({block:"nearest"});
      }, "正在读取房源费用…");
    }
  });
}
