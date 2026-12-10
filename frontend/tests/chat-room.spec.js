import { expect, test } from "@playwright/test";
import { fileURLToPath } from "node:url";

test("租客从房源发起聊天，房东回复后自动出现在租客对话", async ({ browser, baseURL }) => {
  const tenant = await browser.newPage({viewport: {width: 390, height: 844}});
  const landlord = await browser.newPage({viewport: {width: 1366, height: 900}});
  const id = "7:2:3";
  const listing = {listing_id: 7, district: "沙河口区", layout: "一室一厅", listing_status: "listed",
    rent_monthly: "1400.00", deposit_amount: "1400.00", service_fee: "0", other_fee: "0",
    min_lease_months: 3, area_sqm: 35, images: [], cover: "/api/files/listing/3/cover.jpg"};
  const rows = [];
  const reads = [];
  async function mock(page, role) {
    await page.route("**/api/**", async route => {
      const url = new URL(route.request().url());
      const path = decodeURIComponent(url.pathname);
      if (path === listing.cover) return route.fulfill({
        path: fileURLToPath(new URL("../public/assets/living.jpg", import.meta.url)),
      });
      const method = route.request().method();
      const info = {...listing, conversation_id: id, other_id: role === "tenant" ? 3 : 2};
      let data = {items: [], total: 0};
      if (path === "/api/auth/session") data = {role};
      if (path === "/api/listings/7") data = listing;
      if (path === "/api/listings/7/conversation") data = {...info, started: Boolean(rows.length)};
      if (path === "/api/me/conversations" && rows.length) {
        data = {items: [{...info, ...rows.at(-1), unread: rows.at(-1).role === role ? 0 : 1}], total: 1};
      }
      if (path === `/api/conversations/${id}/messages` && method === "GET") {
        data = {conversation: info, has_older: false, items: rows.filter(row =>
          row.message_id > Number(url.searchParams.get("after") || 0)).map(row => ({...row, mine: row.role === role}))};
      }
      if (method === "POST" && path.endsWith("/messages")) {
        const message_id = rows.length + 1;
        rows.push({message_id, role, content: route.request().postDataJSON().content, sent_at: "2026-12-10T01:00:00Z"});
        data = {conversation_id: id, message_id};
      }
      if (method === "POST" && path.endsWith("/listing-card")) {
        expect(route.request().postData()).toBeNull();
        const message_id = rows.length + 1;
        rows.push({message_id, role, content: "分享了房源", listing_card: listing, sent_at: "2026-12-10T01:00:00Z"});
        data = {conversation_id: id, message_id};
      }
      if (path === "/api/me/tenant-profile") data = {tenant_id: 2};
      if (path === "/api/me/messages") {
        expect(url.searchParams.get("conversation_id")).toBe(id);
        data = {items: [{message_id: 50, type: "viewing_request", content: "想预约看房",
          sent_at: "2026-12-10T01:00:00Z", start_time: "2026-12-12T06:00:00Z", end_time: "2026-12-12T07:00:00Z"}]};
      }
      if (path.endsWith("/read") && method === "POST") reads.push([role, url.searchParams.get("through")]);
      return route.fulfill({json: {data}});
    });
  }
  try {
    await mock(tenant, "tenant");
    await mock(landlord, "landlord");
    await tenant.goto(`${baseURL}/#detail/7`);
    await tenant.getByRole("button", {name: "联系房东"}).click();
    await tenant.getByRole("textbox", {name: "输入消息"}).fill("周六可以看房吗？");
    await tenant.getByRole("button", {name: "发送", exact: true}).click();
    await expect(tenant.locator(".room-mine")).toContainText("周六可以看房吗？");
    await expect(tenant).toHaveURL(/conversation=7%3A2%3A3/);
    await landlord.goto(`${baseURL}/#chat`);
    await landlord.locator(".room-person").click();
    await expect(landlord.locator("#room-messages")).toContainText("周六可以看房吗？");
    await landlord.getByRole("textbox", {name: "输入消息"}).fill("周六下午可以。");
    await landlord.getByRole("button", {name: "发送", exact: true}).click();
    await expect(tenant.locator("#room-messages")).toContainText("周六下午可以。", {timeout: 10_000});
    await expect.poll(() => reads).toContainEqual(["tenant", "2"]);
    await tenant.getByRole("button", {name: "发送房源"}).click();
    const shared = tenant.getByRole("region", {name: "房源卡片"});
    await expect(shared).toContainText("沙河口区 · 一室一厅");
    await expect.poll(() => shared.getByRole("img").evaluate(image => image.naturalWidth)).toBeGreaterThan(1);
    expect(await shared.evaluate(card => Math.abs(card.getBoundingClientRect().width
      - document.querySelector("#room-messages").getBoundingClientRect().width))).toBeLessThan(1);
    await shared.getByRole("button", {name: "申请看房"}).click();
    await expect(tenant.locator("#dialog-title")).toHaveText("申请看房");
    await tenant.getByRole("button", {name: "关闭", exact: true}).click();
    const received = landlord.getByRole("region", {name: "房源卡片"});
    await expect(received.getByRole("link", {name: "查看房源"})).toHaveAttribute("href", "#detail/7", {timeout: 10_000});
    expect(await received.evaluate(card => Math.abs(card.getBoundingClientRect().width
      - document.querySelector("#room-messages").getBoundingClientRect().width))).toBeLessThan(1);
    await received.getByRole("link", {name: "处理看房请求"}).click();
    await expect(landlord.getByRole("heading", {name: "本会话的看房请求"})).toBeVisible();
    await expect(landlord.getByRole("button", {name: "接受看房"})).toBeVisible();
    await tenant.reload();
    await expect(tenant.locator("#room-messages")).toContainText("周六下午可以。");
    await expect(shared).toContainText("1,400.00");
    await tenant.getByRole("link", {name: "返回会话列表"}).click();
    await expect(tenant.locator(".room-person")).toBeVisible();
  } finally {
    await tenant.close();
    await landlord.close();
  }
});
