import { expect, test } from "@playwright/test";

test("房东能从聊一聊看到未读的房源下架通知", async ({ page }) => {
  let unread = 1;
  await page.route("**/api/**", route => {
    const path = new URL(route.request().url()).pathname;
    let data = { items: [], total: 0 };
    if (path === "/api/auth/session") data = { role: "landlord" };
    if (path === "/api/me/notifications/unread") data = { unread };
    if (path === "/api/me/notifications/read") {
      expect(route.request().postDataJSON()).toEqual({ ids: [9] });
      unread = 0;
    }
    if (path === "/api/me/messages") data = { items: [{
      message_id: 9, type: "notice", sender_type: "system", related_type: "listing", related_id: 17,
      content: "房源已被平台下架。原因：需要核实房源资料", sent_at: "2026-12-11T08:00:00Z",
    }] };
    return route.fulfill({ json: { data } });
  });
  await page.goto("/#chat");
  const link = page.getByRole("link", { name: /平台通知/ });
  await expect(link).toContainText("1");
  await expect(page.locator(".profile-notification-dot")).toBeVisible();
  await link.click();
  await expect(page.getByRole("heading", { name: "房源下架通知" })).toBeVisible();
  await expect(page.getByText("房源已被平台下架。原因：需要核实房源资料")).toBeVisible();
  await expect(page.getByRole("link", { name: "查看房源 #17" })).toHaveAttribute("href", "#detail/17");
  await expect(page.locator(".profile-notification-dot")).toBeHidden();
});

test("租客从头像打开个人页面，退出登录始终位于最后", async ({ page }) => {
  await page.setViewportSize({width: 360, height: 760});
  let tenant = true;
  await page.route("**/api/**", route => {
    const path = new URL(route.request().url()).pathname;
    let data = {items: [], total: 0};
    if (path === "/api/auth/session") data = tenant ? {role: "tenant"} : null;
    if (path === "/api/listings/options") data = {district: [], layout: []};
    if (path === "/api/me/notifications/unread") data = {unread: 0};
    if (path === "/api/auth/logout") tenant = false;
    return route.fulfill({json: {data}});
  });
  await page.goto("/");
  const avatar = page.getByRole("button", {name: "租客个人菜单"});
  const dropdown = page.getByRole("navigation", {name: "租客个人菜单"});
  const primary = page.getByRole("navigation", {name: "业务导航"});
  await expect(primary.getByRole("link")).toHaveText(["找好房", "智能找房", "聊一聊"]);
  await expect(dropdown).toBeHidden();
  await avatar.focus();
  await page.keyboard.press("Enter");
  await expect(avatar).toHaveAttribute("aria-expanded", "true");
  await expect(dropdown.locator("a, button")).toHaveText([
    "我的收藏", "我的预约", "我的合同", "账单与退租", "消息中心", "客服工单", "个人信息", "退出登录",
  ]);
  await page.keyboard.press("Tab");
  await expect(dropdown.getByRole("link", {name: "我的收藏"})).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(dropdown).toBeHidden();
  await expect(avatar).toBeFocused();
  await avatar.click();
  await dropdown.getByRole("link", {name: "我的合同"}).click();
  await expect(page.getByRole("heading", {name: "意向与合同"})).toBeVisible();
  await expect(dropdown).toBeHidden();
  await page.setViewportSize({width: 1366, height: 900});
  await avatar.click();
  await expect(dropdown.getByRole("link", {name: "我的合同"})).toHaveAttribute("aria-current", "page");
  await page.locator(".site-header").click({position: {x: 2, y: 2}});
  await expect(dropdown).toBeHidden();
  await avatar.click();
  await dropdown.getByRole("button", {name: "退出登录"}).click();
  await expect(page.getByRole("button", {name: "登录 / 注册"})).toBeFocused();
  await expect(page).toHaveURL(/#home$/);
  await expect(avatar).toBeHidden();
});

test("房东用头像菜单打开房源管理和退出登录", async ({ page }) => {
  await page.setViewportSize({width: 360, height: 760});
  let role = "landlord";
  await page.route("**/api/**", route => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/api/auth/logout") role = null;
    const data = path === "/api/auth/session" ? role && {role} : path === "/api/listings/options"
      ? {district: [], layout: []} : path === "/api/me/landlord-certification" ? null :
      path === "/api/me/notifications/unread" ? {unread: 0} : {items: [], total: 0};
    return route.fulfill({json: {data}});
  });
  await page.goto("/");
  const avatar = page.getByRole("button", {name: "房东个人菜单"});
  const dropdown = page.getByRole("navigation", {name: "房东个人菜单"});
  await expect(page.getByRole("navigation", {name: "业务导航"}).getByRole("link")).toHaveText(["找好房", "聊一聊"]);
  await avatar.click();
  await expect(dropdown.locator("a, button")).toHaveText([
    "我的房源", "看房预约", "意向与合同", "账单与退租", "消息中心", "客服工单", "个人信息", "退出登录",
  ]);
  expect(await dropdown.evaluate(menu => menu.getBoundingClientRect().right <= window.innerWidth)).toBe(true);
  await dropdown.getByRole("link", {name: "我的房源"}).click();
  await expect(page.getByRole("heading", {name: "我的房源"})).toBeVisible();
  await expect(dropdown).toBeHidden();
  await page.setViewportSize({width: 1366, height: 900});
  await avatar.click();
  await expect(dropdown.getByRole("link", {name: "我的房源"})).toHaveAttribute("aria-current", "page");
  await dropdown.getByRole("button", {name: "退出登录"}).click();
  await expect(page.getByRole("button", {name: "登录 / 注册"})).toBeFocused();
  await expect(avatar).toBeHidden();
});

test("消息红点和独立个人信息页可操作", async ({ page }) => {
  let info = {role: "tenant", display_name: "小寓", phone_mask: "190****0001"};
  let unread = 2;
  await page.route("**/api/**", route => {
    const path = new URL(route.request().url()).pathname;
    const method = route.request().method();
    let data = {items: [], total: 0};
    if (path === "/api/auth/session") data = info;
    if (path === "/api/listings/options") data = {district: [], layout: []};
    if (path === "/api/me/notifications/unread") data = {unread};
    if (path === "/api/me/notifications/read") {
      expect(route.request().postDataJSON()).toEqual({ids: [1, 2]});
      unread = 0;
    }
    if (path === "/api/me/messages") data = {items: [1, 2].map(message_id => ({
      message_id, type: "notice", content: "平台通知", sent_at: "2026-12-11T01:00:00Z",
    }))};
    if (path === "/api/me/personal-info") {
      if (method === "PUT") info = {...info, ...route.request().postDataJSON()};
      data = info;
    }
    if (path === "/api/me/identity-verification") data = null;
    if (path === "/api/me/password") {
      expect(route.request().postDataJSON()).toEqual({current_password: "old-password", new_password: "new-password"});
      info = null;
    }
    return route.fulfill({json: {data}});
  });
  await page.goto("/");
  const avatar = page.getByRole("button", {name: "租客个人菜单"});
  await avatar.click();
  await expect(page.locator("#profile-photo")).toHaveAttribute("src", "/assets/avatar-jerry.svg");
  await expect(page.locator("#profile-notification-count")).toHaveText("2");
  await page.locator('#profile-menu [href="#messages"]').click();
  await expect(page.getByRole("heading", {name: "消息中心"})).toBeVisible();
  await avatar.click();
  await expect(page.locator("#profile-notification-count")).toBeHidden();
  await page.getByRole("link", {name: "个人信息"}).click();
  await expect(page.getByRole("heading", {name: "实名认证"})).toBeVisible();
  const portrait = page.getByRole("img", {name: "账号头像"});
  const details = page.locator(".personal-details");
  await page.setViewportSize({width: 1366, height: 900});
  const desktopAvatar = await portrait.boundingBox();
  const desktopDetails = await details.boundingBox();
  expect(desktopAvatar.width).toBeGreaterThan(220);
  expect(desktopDetails.x).toBeGreaterThanOrEqual(desktopAvatar.x + desktopAvatar.width);
  await page.setViewportSize({width: 360, height: 760});
  const mobileAvatar = await portrait.boundingBox();
  const mobileDetails = await details.boundingBox();
  expect(mobileDetails.y).toBeGreaterThanOrEqual(mobileAvatar.y + mobileAvatar.height);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(360);
  await page.getByRole("button", {name: "编辑个人信息"}).click();
  await page.getByLabel("用户名").fill("新名字");
  await page.getByRole("button", {name: "保存", exact: true}).click();
  await expect(page.getByRole("heading", {name: "新名字"})).toBeVisible();
  await page.getByRole("button", {name: "修改密码"}).click();
  await page.getByLabel("当前密码").fill("old-password");
  await page.getByLabel("新密码", {exact: true}).fill("new-password");
  await page.getByLabel("确认新密码").fill("new-password");
  await page.locator("dialog").getByRole("button", {name: "修改密码"}).click();
  await expect(avatar).toBeHidden();
  await expect(page.getByRole("button", {name: "登录 / 注册"})).toBeVisible();
});
