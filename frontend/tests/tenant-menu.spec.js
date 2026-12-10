import { expect, test } from "@playwright/test";

test("租客从头像打开个人页面，退出登录始终位于最后", async ({ page }) => {
  await page.setViewportSize({width: 360, height: 760});
  let tenant = true;
  await page.route("**/api/**", route => {
    const path = new URL(route.request().url()).pathname;
    let data = {items: [], total: 0};
    if (path === "/api/auth/session") data = tenant ? {role: "tenant"} : null;
    if (path === "/api/listings/options") data = {district: [], layout: []};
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
    "我的收藏", "我的预约", "我的合同", "账单与退租", "消息中心", "客服工单", "退出登录",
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

test("房东继续通过业务导航打开自己的页面", async ({ page }) => {
  await page.route("**/api/**", route => {
    const path = new URL(route.request().url()).pathname;
    const data = path === "/api/auth/session" ? {role: "landlord"} : path === "/api/listings/options"
      ? {district: [], layout: []} : {items: [], total: 0};
    return route.fulfill({json: {data}});
  });
  await page.goto("/");
  await expect(page.getByRole("navigation", {name: "业务导航"}).getByRole("link", {name: "我的房源"})).toBeVisible();
  await expect(page.getByRole("button", {name: "退出登录"})).toBeVisible();
  await expect(page.getByRole("button", {name: "租客个人菜单"})).toBeHidden();
});
