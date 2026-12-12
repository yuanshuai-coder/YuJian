import { expect, test } from "@playwright/test";

test("运营工作台切换七天和三十天，各指标独立绘制且当天无需横向滚动", async ({ page }) => {
  await page.route("**/api/auth/session", route => route.fulfill({ json: { data: { role: "operator" } } }));
  await page.route("**/api/announcements?*", route => route.fulfill({ json: { data: { items: [] } } }));
  await page.route("**/api/ops/business-summary/daily?*", route => {
    const days = Number(new URL(route.request().url()).searchParams.get("days"));
    const data = Array.from({ length: days }, (_, index) => ({
      day: `2026-11-${String(index + 1).padStart(2, "0")}`, listings: 0, appointments: index === days - 3 ? 3 : 0,
      contracts: 0, amount: index === days - 1 ? "500.00" : "0.00",
    }));
    return route.fulfill({ json: { data } });
  });
  await page.goto("/#operations");
  const chart = page.getByRole("region", { name: "每日业务趋势" });
  await expect(page.locator('input[type="date"]')).toHaveCount(0);
  const cards = chart.getByRole("article");
  await expect(cards).toHaveCount(4);
  const appointments = chart.getByRole("article", { name: "新增预约" });
  await expect(appointments.getByRole("button")).toHaveCount(7);
  await expect(cards.first().getByText("所选周期内暂无记录")).toBeVisible();
  await page.getByRole("link", { name: "近 30 天" }).click();
  await expect(appointments.getByRole("button")).toHaveCount(30);
  await expect(appointments.locator(".trend-selected")).toContainText("2026-11-28 · 新增预约 3");
  const selected = appointments.getByRole("button", { name: /2026-11-28/ });
  await expect(selected.locator("time")).toHaveCount(0);
  await expect(selected).toHaveCSS("background-color", "rgba(0, 0, 0, 0)");
  await appointments.getByRole("button").first().hover();
  await expect(appointments.getByRole("button").first()).toHaveCSS("background-color", "rgba(0, 0, 0, 0)");
  for (const width of [1280, 390]) {
    await page.setViewportSize({ width, height: 800 });
    const bar = await appointments.locator(".trend-bars > span").boundingBox();
    expect(bar.height).toBeGreaterThan(10);
    expect(bar.width).toBeGreaterThan(0);
    expect(bar.x + bar.width).toBeLessThan(width);
  }
  await appointments.getByRole("button").first().click();
  await expect(appointments.locator(".trend-selected")).toContainText("2026-11-01 · 新增预约 0");
  await expect(page.getByRole("link", { name: "导出数据" })).toHaveAttribute("href", /days=30$/);
});

test("运营和系统管理员从房源详情下架房源", async ({ page }) => {
  let role = "operator";
  await page.route("**/api/auth/session", route => route.fulfill({ json: { data: { role } } }));
  await page.route("**/api/announcements?*", route => route.fulfill({ json: { data: { items: [] } } }));
  await page.route("**/api/listings/7", route => route.fulfill({ json: { data: { status: "listed", district: "高新区", layout: "一室一厅" } } }));
  await page.route("**/api/listings/7/reviews", route => route.fulfill({ json: { data: { items: [] } } }));
  await page.route("**/api/listings/options", route => route.fulfill({ json: { data: { district: [], layout: [] } } }));
  await page.route("**/api/listings?*", route => route.fulfill({ json: { data: { items: [], total: 0 } } }));
  await page.route("**/api/ops/listings/7/takedown", route => route.fulfill({ json: { data: { status: "offline" } } }));
  for (const staff of ["operator", "admin"]) {
    role = staff;
    await page.goto("/#detail/7");
    await page.reload();
    await page.getByRole("button", { name: "下架房源" }).click();
    const dialog = page.getByRole("dialog");
    await dialog.getByLabel("填写原因").fill("需重新核对房源信息");
    const submitted = page.waitForRequest("**/api/ops/listings/7/takedown");
    await dialog.getByRole("button", { name: "确认下架" }).click();
    expect((await submitted).postDataJSON()).toEqual({ reason: "需重新核对房源信息" });
    await expect(page).toHaveURL(/#home$/);
  }
});

test("已下架房源可查看，房东可修订而租客没有业务操作", async ({ page }) => {
  let role = "landlord";
  const images = [1, 2, 3].map(i => `listing/42/${String(i).padStart(32, "0")}.jpg`);
  await page.route("**/api/**", route => {
    const path = new URL(route.request().url()).pathname;
    let data = { items: [], total: 0 };
    if (path === "/api/auth/session") data = { role };
    if (path === "/api/me/notifications/unread") data = { unread: 0 };
    if (path === "/api/listings/96") data = { status: "offline", district: "高新区", layout: "一室一厅", area_sqm: 35,
      rent_monthly: "1400.00", deposit_months: 1, service_fee: "0.00", other_fee: "0.00", min_lease_months: 1,
      address_detail: "测试地址", available_time_note: "提前预约", allow_pet: false, can_edit: role === "landlord", can_relist: false,
      audit_reason: role === "landlord" ? "请更新描述" : null, images: images.map(key => `/api/files/${key}`) };
    return route.fulfill({ json: { data } });
  });
  await page.goto("/#detail/96");
  await expect(page.getByText(/原因：请更新描述/)).toBeVisible();
  await expect(page.getByRole("button", { name: "重新上架" })).toHaveCount(0);
  await page.getByRole("button", { name: "修改房源" }).click();
  const form = page.getByRole("dialog");
  await expect(form.getByLabel("详细地址")).toHaveValue("测试地址");
  await form.getByLabel("房源说明").fill("新的房源描述");
  const submitted = page.waitForRequest("**/api/me/listings/96");
  await form.getByRole("button", { name: "提交审核" }).click();
  expect((await submitted).postDataJSON()).toMatchObject({ description: "新的房源描述", images });
  role = "tenant";
  await page.reload();
  await expect(page.getByRole("heading", { name: "高新区 · 一室一厅" })).toBeVisible();
  await expect(page.getByText("房源已下架。当前不可预约或联系房东。")).toBeVisible();
  for (const action of ["修改房源", "申请看房", "提交租赁意向", "收藏", "联系房东"]) {
    await expect(page.getByRole("button", { name: action, exact: true })).toHaveCount(0);
  }
});

test("系统总览每秒刷新真实采样数据，离开后停止请求", async ({ page }) => {
  await page.clock.install();
  let requests = 0;
  await page.route("**/api/auth/session", route => route.fulfill({ json: { data: { role: "admin" } } }));
  await page.route("**/api/admin/system-overview?*", route => route.fulfill({ json: { data: {
    listed_now: 1, appointments: 0, contracts: 0, conversations: 0,
  } } }));
  await page.route("**/api/announcements?*", route => route.fulfill({ json: { data: { items: [] } } }));
  await page.route("**/api/admin/host-metrics", route => {
    requests++;
    const samples = Array.from({ length: requests + 2 }, (_, index) => ({
      sampled_at: (index + 1) * 1000, cpu_percent: (index - 1) * 10, memory_percent: 30, disk_percent: 40,
      disk_read_bps: 1024, disk_write_bps: 2048, network_receive_bps: 512, network_send_bps: 100,
    }));
    return route.fulfill({ json: { data: { samples, stale: false } } });
  });
  await page.goto("/#adminOverview");
  const monitor = page.getByRole("region", { name: "主机资源监控" });
  await expect(page.getByRole("heading", { name: "系统状态", exact: true })).toHaveCount(0);
  await expect(monitor.locator("canvas")).toHaveCount(5);
  await expect(monitor.getByText("10.0%", { exact: true })).toBeVisible();
  for (const width of [1280, 390]) {
    await page.setViewportSize({ width, height: 800 });
    const layout = await monitor.locator(".monitor-chart").evaluateAll(cards => cards.map(card => {
      const { left, right, top, bottom } = card.getBoundingClientRect();
      const chartHeight = card.querySelector("canvas").getBoundingClientRect().height;
      return { left, right, top, bottom, chartHeight };
    }));
    expect(layout.every((card, index) => card.left === layout[0].left && card.right === layout[0].right &&
      card.chartHeight >= 190 && (index === 0 || card.top >= layout[index - 1].bottom))).toBe(true);
  }
  await page.clock.fastForward(1000);
  await expect(monitor.getByText("20.0%", { exact: true })).toBeVisible();
  await page.getByRole("link", { name: "找好房" }).click();
  await expect(monitor).toBeHidden();
  const lastRequestCount = requests;
  await page.clock.fastForward(3000);
  expect(requests).toBe(lastRequestCount);
});
