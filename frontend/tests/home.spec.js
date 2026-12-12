import { expect, test } from "@playwright/test";

test.beforeEach(async ({ page }) => {
  await page.route("**/api/auth/session", route => route.fulfill({ json: { data: null } }));
  await page.route("**/api/announcements?*", route => route.fulfill({ json: { data: { items: [] } } }));
  await page.route("**/api/listings/options", route => route.fulfill({
    json: { data: { district: ["高新园区"], layout: ["一室一厅"] } },
  }));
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

test("入站公告可手动关闭，新入站时 3 秒自动关闭", async ({ page }) => {
  await page.clock.install();
  await page.route("**/api/announcements?*", route => route.fulfill({
    json: { data: { items: [{ title: "维护通知", content: "系统今晚维护" }], total: 1 } },
  }));
  await page.goto("/#detail/7");
  const popup = page.getByRole("complementary", { name: "平台公告" });
  await expect(popup).toContainText("维护通知");
  await popup.getByRole("button", { name: "关闭平台公告" }).click();
  await expect(popup).toBeHidden();
  await page.goto("/");
  await page.reload();
  await expect(popup).toContainText("系统今晚维护");
  await page.clock.fastForward(3000);
  await expect(popup).toBeHidden();
  await expect(page.getByRole("heading", { name: "在架房源" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "平台公告" })).toHaveCount(0);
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
  await page.getByRole("combobox", { name: "区域" }).selectOption("高新园区");
  await page.getByRole("combobox", { name: "户型" }).selectOption("一室一厅");
  await page.getByLabel("月租下限（元）").fill("1200");
  await page.getByLabel("月租上限（元）").fill("1500");
  await page.getByLabel("预计租期（月）").fill("6");
  await page.getByRole("combobox", { name: "宠物要求" }).selectOption("true");
  await page.getByRole("button", { name: "搜索房源" }).click();
  await expect(page).toHaveURL(/budget_min=1200&budget=1500&lease_months=6&allow_pet=true/);
  await expect(pagination.locator('[aria-current="page"]')).toHaveText("1");
  await pagination.getByRole("link", { name: "第 2 页", exact: true }).click();
  await page.getByRole("link", { name: "查看房源" }).first().click();
  await page.getByRole("link", { name: "返回房源" }).click();
  await expect(pagination.locator('[aria-current="page"]')).toHaveText("2");
  await page.reload();
  await expect(page.getByRole("combobox", { name: "区域" })).toHaveValue("高新园区");
  await expect(page.getByRole("combobox", { name: "户型" })).toHaveValue("一室一厅");
  await expect(page.getByLabel("月租下限（元）")).toHaveValue("1200");
  await expect(page.getByRole("combobox", { name: "宠物要求" })).toHaveValue("true");
  await expect(pagination.locator('[aria-current="page"]')).toHaveText("2");
  await page.getByRole("button", { name: "清空筛选" }).click();
  await expect(page.getByRole("combobox", { name: "区域" })).toHaveValue("");
  await expect(page.getByLabel("月租上限（元）")).toHaveValue("");
  await page.goto("/#home?district=%E9%AB%98%E6%96%B0%E5%9B%AD%E5%8C%BA");
  await pagination.getByRole("link", { name: "第 2 页", exact: true }).click();
  await expect(pagination.locator('[aria-current="page"]')).toHaveText("2");
  await page.goBack();
  await expect(pagination.locator('[aria-current="page"]')).toHaveText("1");
  await page.goto("/#home?page=999");
  await expect(pagination.locator('[aria-current="page"]')).toHaveText("11");
  await expect(page).toHaveURL(/page=11$/);
});

test("三张标语自动循环且不显示手动控件", async ({ page }) => {
  await page.clock.install();
  await page.goto("/");
  const hero = page.getByRole("region", { name: "寓见寄语" });
  const active = hero.locator(".home-slide.is-shown");
  await expect(active).toContainText("在这座城");
  await expect(hero.getByRole("button")).toHaveCount(0);
  for (const title of ["把日子", "搬一次家", "在这座城"]) {
    await page.clock.runFor(6500);
    await expect(active).toContainText(title);
  }
});

test("窄屏可浏览且减少动态效果时默认暂停", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  for (const width of [320, 768, 1024, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/");
    await expect(page.locator(".home-slide.is-shown")).toContainText("在这座城");
    await expect(page.getByRole("navigation", { name: "房源分页" })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
  }
});
