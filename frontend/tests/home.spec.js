import { expect, test } from "@playwright/test";

test.beforeEach(async ({ page }) => {
  await page.route("**/api/auth/session", route => route.fulfill({ json: { data: null } }));
  await page.route("**/api/announcements?*", route => route.fulfill({ json: { data: { items: [] } } }));
  await page.route("**/api/listings/7", route => route.fulfill({ json: { data: {
    district: "测试街区 2", layout: "一室一厅", area_sqm: 38,
    min_lease_months: 1, rent_monthly: 1400, deposit_amount: 1400, service_fee: 0, other_fee: 0,
  } } }));
  await page.route("**/api/listings/7/reviews", route => route.fulfill({ json: { data: { items: [] } } }));
  await page.route("**/api/listings?*", route => {
    const params = new URL(route.request().url()).searchParams;
    const current = Number(params.get("page"));
    const total = params.has("district") ? 12 : 61;
    const rows = Math.max(0, Math.min(6, total - (current - 1) * 6));
    const items = Array.from({ length: rows }, (_, index) => ({
      listing_id: (current - 1) * 6 + index + 1,
      district: `测试街区 ${current}`, layout: "一室一厅", area_sqm: 38,
      min_lease_months: 1, rent_monthly: 1400,
    }));
    return route.fulfill({ json: { data: { items, total } } });
  });
});

test("页码跳转成功并保留筛选及浏览器历史", async ({ page }) => {
  await page.goto("/");
  const pagination = page.getByRole("navigation", { name: "房源分页" });
  await pagination.getByRole("link", { name: "第 2 页", exact: true }).click();
  await expect(page.getByRole("heading", { name: "测试街区 2 · 一室一厅" })).toHaveCount(6);
  await expect(page.getByRole("heading", { name: "在架房源" })).toBeFocused();
  await pagination.getByRole("spinbutton", { name: "目标页码" }).fill("10");
  await pagination.getByRole("button", { name: "跳转" }).click();
  await expect(pagination.locator('[aria-current="page"]')).toHaveText("10");
  await page.getByRole("searchbox", { name: "区域" }).fill("高新园区");
  await page.getByRole("button", { name: "搜索房源" }).click();
  await expect(pagination.locator('[aria-current="page"]')).toHaveText("1");
  await pagination.getByRole("link", { name: "第 2 页", exact: true }).click();
  await page.getByRole("link", { name: "查看房源" }).first().click();
  await page.getByRole("link", { name: "返回房源" }).click();
  await expect(pagination.locator('[aria-current="page"]')).toHaveText("2");
  await page.reload();
  await expect(page.getByRole("searchbox", { name: "区域" })).toHaveValue("高新园区");
  await expect(pagination.locator('[aria-current="page"]')).toHaveText("2");
  await page.goto("/#home?district=%E9%AB%98%E6%96%B0%E5%9B%AD%E5%8C%BA");
  await pagination.getByRole("link", { name: "第 2 页", exact: true }).click();
  await expect(pagination.locator('[aria-current="page"]')).toHaveText("2");
  await page.goBack();
  await expect(pagination.locator('[aria-current="page"]')).toHaveText("1");
  await page.goto("/#home?page=999");
  await expect(pagination.locator('[aria-current="page"]')).toHaveText("11");
  await expect(page).toHaveURL(/page=11$/);
});

test("轮播支持自动切换、暂停及键盘选择", async ({ page }) => {
  await page.clock.install();
  await page.goto("/");
  const hero = page.getByRole("region", { name: "寓见寄语" });
  await expect(hero.getByRole("button", { name: "显示第 1 条标语" })).toHaveAttribute("aria-pressed", "true");
  await page.clock.runFor(6700);
  await expect(hero.getByRole("button", { name: "显示第 2 条标语" })).toHaveAttribute("aria-pressed", "true");
  await hero.getByRole("button", { name: "暂停自动轮播" }).click();
  await expect(hero.getByRole("button", { name: "播放自动轮播" })).toBeVisible();
  const third = hero.getByRole("button", { name: "显示第 3 条标语" });
  await third.focus();
  await page.keyboard.press("Enter");
  await page.clock.runFor(6700);
  await expect(third).toHaveAttribute("aria-pressed", "true");
});

test("窄屏可浏览且减少动态效果时默认暂停", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  for (const width of [320, 768, 1024, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/");
    await expect(page.getByRole("button", { name: "播放自动轮播" })).toBeVisible();
    await expect(page.getByRole("navigation", { name: "房源分页" })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
  }
});
