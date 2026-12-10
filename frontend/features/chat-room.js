import { api, send } from "../api.js";
import { $, action, escape as e, money } from "../ui.js";
import { dateText, listingPhoto, role } from "../view-state.js";

const PAGE_SIZE = 30;
const chatHref = id => `#chat?${new URLSearchParams({conversation: id})}`;
const threadPath = id => `/conversations/${encodeURIComponent(id)}`;
const counterpart = row => role() === "tenant" ? "房东" : `租客${row.other_id ? ` #${row.other_id}` : ""}`;
const homeLabel = row => [row.district, row.layout].filter(Boolean).join(" · ") || "房源已删除";

export function chat() {
  return `<div id="chat-room">
    <aside class="room-inbox" aria-label="会话列表">
      <h1>聊一聊</h1>
      <div id="room-threads"><p class="room-empty" role="status">正在加载会话…</p></div>
    </aside>
    <section class="room-thread" aria-label="聊天对话">
      <header class="room-header" hidden>
        <a href="#chat" class="room-back" aria-label="返回会话列表">‹</a>
        <div id="room-title"></div>
      </header>
      <div class="room-scroll" tabindex="0" aria-label="消息历史">
        <button type="button" class="room-older" hidden>加载更早消息</button>
        <div id="room-messages"><p class="room-empty">选择一个会话，或从房源详情联系房东。</p></div>
      </div>
      <form class="room-compose" hidden>
        <label for="room-text" class="visually-hidden">输入消息</label>
        <textarea id="room-text" name="content" rows="2" maxlength="3000" required placeholder="输入消息"></textarea>
        <div class="room-compose-actions">
          <button type="button" class="room-share" hidden>发送房源</button>
          <button type="submit" class="primary">发送</button>
        </div>
      </form>
      <p class="room-status" role="status"></p>
    </section>
  </div>`;
}

function threadLink(row, active) {
  const unread = Number(row.unread);
  return `<a class="room-person" href="${e(chatHref(row.conversation_id))}"${active ? ' aria-current="page"' : ""}>
    <span class="room-avatar" aria-hidden="true">${role() === "tenant" ? "房" : "租"}</span>
    <span class="room-preview">
      <strong>${e(counterpart(row))}</strong>
      <span class="room-listing">${e(homeLabel(row))}</span>
      <span class="room-snippet">${e(row.content)}</span>
    </span>
    ${unread ? `<span class="room-unread" aria-label="${unread} 条未读">${unread > 99 ? "99+" : unread}</span>` : ""}
  </a>`;
}

function listingCard(card, thread) {
  const id = Number(card.listing_id);
  const publicListing = thread.listing_status === "listed";
  const landlord = role() === "landlord";
  const viewable = thread.listing_id && (publicListing || landlord);
  const requestLink = `#messages?${new URLSearchParams({conversation: thread.conversation_id})}`;
  return `<section class="room-listing-card" aria-label="房源卡片">
    <div class="room-listing-visual">${listingPhoto(viewable ? card.cover : null)}</div>
    <div class="room-listing-content">
      <h3>${e(homeLabel(card))}</h3>
      <div class="room-listing-rent"><strong>${money(card.rent_monthly)}</strong><small> / 月（发送时）</small></div>
      <ul class="room-listing-meta">
        <li>${e(card.area_sqm)} m²</li><li>${e(card.min_lease_months)} 个月起租</li>
        ${card.allow_pet ? "<li>可养宠物</li>" : ""}
        ${publicListing ? "" : "<li>当前不可预约</li>"}
      </ul>
      ${viewable ? `<div class="room-listing-actions">
        <a href="#detail/${id}">查看房源</a>
        ${landlord ? `<a href="${e(requestLink)}">处理看房请求</a>` :
        action("收藏房源", "favorite", id) + action("申请看房", "view", id, true)}
      </div>` : ""}
    </div>
  </section>`;
}

function messageBubble(message, thread) {
  return `<article class="room-message${message.mine ? " room-mine" : ""}">
    ${message.listing_card ? listingCard(message.listing_card, thread) : `<p>${e(message.content)}</p>`}
    <time datetime="${e(message.sent_at)}">${e(dateText(message.sent_at))}</time>
  </article>`;
}

function mergeMessages(current, incoming) {
  return [...new Map([...current, ...incoming].map(message => [message.message_id, message])).values()]
    .sort((a, b) => a.message_id - b.message_id);
}

export function mountChat(root, params) {
  const threads = $("#room-threads", root);
  const log = $("#room-messages", root);
  const scroll = $(".room-scroll", root);
  const heading = $(".room-header", root);
  const title = $("#room-title", root);
  const form = $(".room-compose", root);
  const input = form.elements.content;
  const submit = $('button[type="submit"]', form);
  const share = $(".room-share", form);
  const older = $(".room-older", root);
  const status = $(".room-status", root);
  const listing = Number(params.get("listing"));
  let identifier = params.get("conversation") || "";
  let conversation = null;
  let started = Boolean(identifier);
  let messages = [];
  let seenThrough = 0;
  let inboxPage = 1;
  let inboxMarkup = "";
  let refreshing = false;
  let fetchingOlder = false;
  let closed = false;

  if (identifier || listing) root.dataset.active = "true";

  async function refreshInbox() {
    const pageNo = inboxPage;
    const inbox = await api(`/me/conversations?page=${pageNo}&page_size=${PAGE_SIZE}`);
    if (closed || pageNo !== inboxPage) return;
    const markup = (inbox.items.map(row => threadLink(row, row.conversation_id === identifier)).join("") ||
      '<p class="room-empty">还没有聊天。租客可从房源详情发起咨询。</p>') +
      (inboxPage > 1 || inbox.total > inboxPage * PAGE_SIZE ? `<div class="room-pages">
        ${inboxPage > 1 ? '<button type="button" data-step="-1">上一页</button>' : ""}
        ${inbox.total > inboxPage * PAGE_SIZE ? '<button type="button" data-step="1">下一页</button>' : ""}
      </div>` : "");
    if (markup !== inboxMarkup) {
      threads.innerHTML = markup;
      inboxMarkup = markup;
    }
  }

  function showThread() {
    heading.hidden = false;
    form.hidden = !conversation.listing_id;
    share.hidden = conversation.listing_status !== "listed";
    title.innerHTML = `<h2>${e(counterpart(conversation))}</h2>
      ${conversation.listing_status === "listed"
        ? `<a href="#detail/${Number(conversation.listing_id)}">${e(homeLabel(conversation))}</a>`
        : `<span>${e(homeLabel(conversation))}</span>`}`;
  }

  async function markRead() {
    const newestUnread = messages.findLast(item => !item.mine && !item.read_at);
    if (!newestUnread || document.hidden || newestUnread.message_id <= seenThrough) return;
    await send(`${threadPath(identifier)}/read?through=${newestUnread.message_id}`);
    seenThrough = Math.max(seenThrough, newestUnread.message_id);
  }

  async function loadMessages(initial = false, stickToBottom = false) {
    const after = initial ? null : messages.at(-1)?.message_id;
    const page = await api(`${threadPath(identifier)}/messages${after ? `?after=${after}` : ""}`);
    if (closed) return;
    const listingChanged = conversation?.listing_status !== page.conversation.listing_status;
    if (initial || listingChanged) {
      conversation = page.conversation;
      showThread();
    }
    if (initial) older.hidden = !page.has_older;
    if (initial || listingChanged || page.items.length) {
      const atBottom = scroll.scrollHeight - scroll.scrollTop - scroll.clientHeight < 64;
      messages = initial ? page.items : mergeMessages(messages, page.items);
      log.innerHTML = messages.map(item => messageBubble(item, conversation)).join("") || '<p class="room-empty">说说你想了解的房源信息。</p>';
      if (initial || stickToBottom || atBottom) scroll.scrollTop = scroll.scrollHeight;
    }
    if (initial || stickToBottom || scroll.scrollHeight - scroll.scrollTop - scroll.clientHeight < 64) {
      await markRead();
    }
  }

  async function refresh() {
    if (closed || document.hidden || refreshing) return;
    refreshing = true;
    try {
      if (started && conversation) await loadMessages();
      await refreshInbox();
    } catch (error) {
      if (closed) return;
      if (!inboxMarkup) {
        threads.innerHTML = `<p class="room-empty">${e(error.message)}
          <button type="button" data-retry-inbox>重新加载</button></p>`;
      } else {
        status.textContent = error.message;
      }
    } finally {
      refreshing = false;
    }
  }

  async function openThread() {
    if (!identifier && listing) {
      const preview = await api(`/listings/${listing}/conversation`);
      if (closed) return;
      conversation = preview;
      identifier = preview.conversation_id;
      started = preview.started;
    }
    if (started) await loadMessages(true);
    else if (conversation) {
      showThread();
      log.innerHTML = '<p class="room-empty">发条消息，向房东了解这套房源。</p>';
    }
  }

  async function postMessage(card = false) {
    const content = input.value.trim();
    if ((!card && !content) || submit.disabled || !conversation) return;
    submit.disabled = true;
    share.disabled = true;
    status.textContent = "正在发送…";
    try {
      const path = started ? threadPath(identifier) : `/listings/${listing}`;
      const body = await send(`${path}/${card ? "listing-card" : "messages"}`, card ? undefined : {content});
      if (closed) return;
      if (!started) {
        identifier = body.conversation_id;
        started = true;
        history.replaceState(history.state, "", chatHref(identifier));
      }
    } catch (error) {
      if (!closed) status.textContent = error.message;
      return;
    } finally {
      submit.disabled = false;
      share.disabled = false;
    }
    if (!card) {
      input.value = "";
      input.focus({preventScroll: true});
    }
    status.textContent = "";
    try {
      await loadMessages(!messages.length, true);
      await refreshInbox();
    } catch (error) {
      if (!closed) status.textContent = "消息已发送，暂时无法刷新会话。";
    }
  }

  form.addEventListener("submit", event => {
    event.preventDefault();
    postMessage();
  });
  share.addEventListener("click", () => postMessage(true));

  threads.addEventListener("click", async event => {
    if (event.target.closest("[data-retry-inbox]")) {
      await refresh();
      return;
    }
    const button = event.target.closest("[data-step]");
    if (!button) return;
    inboxPage += Number(button.dataset.step);
    try { await refreshInbox(); }
    catch (error) {
      inboxPage -= Number(button.dataset.step);
      status.textContent = error.message;
    }
  });

  older.addEventListener("click", async () => {
    if (!messages.length || fetchingOlder) return;
    fetchingOlder = true;
    older.disabled = true;
    try {
      const page = await api(`${threadPath(identifier)}/messages?before=${messages[0].message_id}`);
      if (closed) return;
      const height = scroll.scrollHeight;
      const offset = scroll.scrollTop;
      older.hidden = !page.has_older;
      messages = mergeMessages(messages, page.items);
      log.innerHTML = messages.map(item => messageBubble(item, conversation)).join("");
      scroll.scrollTop = offset + scroll.scrollHeight - height;
    } catch (error) {
      if (!closed) status.textContent = error.message;
    } finally {
      older.disabled = false;
      fetchingOlder = false;
    }
  });

  if (identifier || listing) log.innerHTML = '<p class="room-empty" role="status">正在加载聊天记录…</p>';
  openThread().catch(error => {
    if (!closed) log.innerHTML = `<p class="room-empty">${e(error.message)} <a href="#chat">返回会话列表</a></p>`;
  }).finally(refresh);
  const timer = setInterval(refresh, 4000);
  document.addEventListener("visibilitychange", refresh);
  return () => {
    closed = true;
    clearInterval(timer);
    document.removeEventListener("visibilitychange", refresh);
  };
}
