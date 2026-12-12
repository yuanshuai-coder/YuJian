import { api } from "../api.js";
import { $, escape as e } from "../ui.js";

export async function showEntryAnnouncements() {
  const pageSize = 100;
  const announcements = [];
  try {
    let page = 1;
    let result;
    do {
      result = await api(`/announcements?page_size=${pageSize}&page=${page++}`);
      announcements.push(...result.items);
    } while (result.items.length === pageSize && announcements.length < result.total);
  } catch {
    // The rest of the site stays available if announcements cannot load.
  }
  if (!announcements.length) return;

  const popup = $("#entry-announcements");
  popup.hidden = false;
  popup.querySelector(".announcement-content").innerHTML = announcements.map(a =>
    `<article><h3>${e(a.title)}</h3><p class="review-body">${e(a.content)}</p></article>`
  ).join("");
  const timer = setTimeout(close, 3000);
  popup.querySelector("button").onclick = close;

  function close() {
    clearTimeout(timer);
    popup.hidden = true;
  }
}
