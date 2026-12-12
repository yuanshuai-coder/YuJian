import { expect, test } from "@playwright/test";

test("数量查询后追问这一套会显示房源卡片，刷新后仍可查看", async ({ page }) => {
  const home = { listing_id: 81, district: "开发区", layout: "1室1厅", rent_monthly: "1400.00", allow_pet: true };
  let context = { session_id: "session", filters: {}, status: "count", reply: "目前有 1 套符合条件的在架房源。" };
  await page.route("**/api/auth/session", route => route.fulfill({ json: { data: { role: "tenant" } } }));
  await page.route("**/api/me/search-context", route => route.fulfill({ json: { data: context } }));
  await page.route("**/api/agent/search/options", route => route.fulfill({ json: { data: { district: [home.district], layout: [home.layout] } } }));
  await page.route("**/api/agent/search", route => {
    expect(route.request().postDataJSON()).toMatchObject({ message: "给我这一套的信息", session_id: "session" });
    context = { ...context, status: "listing_info", reply: "这套房源是开发区 · 1室1厅。", listing_info: home };
    return route.fulfill({ json: { data: context } });
  });
  await page.goto("/#searchAgent");
  await page.getByRole("textbox", { name: "找房需求" }).fill("给我这一套的信息");
  await page.getByRole("button", { name: "发送", exact: true }).click();
  const listing = page.getByRole("link", { name: "开发区 · 1室1厅" });
  await expect(listing).toHaveAttribute("href", "#detail/81");
  await page.reload();
  await expect(listing).toBeVisible();
});

test.use({ viewport: { width: 390, height: 844 } });

test("找房条件草稿在底部确认，刷新后可继续补条件", async ({ page }) => {
  const session = "8d9635a7-15ca-4ddf-80b6-e42bb02378c7";
  const question = {
    id: "799ae678-bdec-4190-8b3f-ca541e1ed65d",
    field: "confirm",
    text: "请确认条件变更：月租 1260–1540 元。",
    choices: [{id: "confirm_search", label: "确认并继续找房"}, {id: "confirm", label: "只确认条件"},
      {id: "cancel", label: "取消"}],
  };
  let context = null;
  await page.route("**/api/auth/session", route => route.fulfill({ json: { data: { role: "tenant" } } }));
  await page.route("**/api/me/search-context", route => route.fulfill({ json: { data: context } }));
  await page.route("**/api/agent/search/options", route =>
    route.fulfill({ json: { data: { district: ["沙河口区"], layout: ["一室一厅"] } } }));
  await page.route("**/api/agent/search", route => {
    const payload = route.request().postDataJSON();
    if (payload.action === "choose") {
      expect(payload).toMatchObject({ session_id: session, question_id: question.id, choice: "confirm_search" });
      context = { session_id: session, filters: context.draft, question: {
        id: "9f0550bf-5cf6-49c0-a5cd-09215c56460a",
        field: "district",
        text: "你想住在哪个区域？",
        choices: [{id: "any", label: "不限"}],
      } };
    } else if (payload.message === "有什么区域可以选择") {
      expect(payload.session_id).toBe(session);
      context = { ...context, status: "options", reply: "按你当前的其他条件，有在架房源的区域包括甘井子区。" };
    } else {
      expect(payload).toMatchObject({ action: "message", message: "帮我找月租1400左右的房子" });
      context = { session_id: session, filters: {}, draft: {budget_min: "1260.00", budget: "1540.00"}, question };
    }
    return route.fulfill({ json: { data: context } });
  });
  await page.goto("/#searchAgent");
  const message = page.getByRole("textbox", {name: "找房需求"});
  await message.fill("帮我找月租1400左右的房子");
  await page.getByRole("button", {name: "发送", exact: true}).click();
  await expect(page.getByRole("button", {name: "只确认条件"})).toBeVisible();
  await page.getByText("找房条件", {exact: true}).click();
  await expect(page.getByLabel("月租下限（元）")).toHaveValue("1260.00");
  await page.getByText("找房条件", {exact: true}).click();
  await expect(message).toBeHidden();
  await expect(page.getByRole("button", {name: "发送", exact: true})).toBeHidden();
  await page.reload();
  await expect(message).toBeHidden();
  await page.getByRole("button", {name: "确认并继续找房"}).click();
  await expect(message).toBeHidden();
  await page.getByRole("button", {name: "其他 · 自填"}).click();
  await expect(message).toBeFocused();
  await expect(page.getByRole("group", {name: "你想住在哪个区域？"})).toBeHidden();
  await page.getByRole("button", {name: "返回选项"}).click();
  await expect(page.getByRole("button", {name: "其他 · 自填"})).toBeFocused();
  await expect(message).toBeHidden();
  await page.setViewportSize({width: 1366, height: 900});
  await page.getByRole("button", {name: "其他 · 自填"}).click();
  await message.fill("有什么区域可以选择");
  await page.getByRole("button", {name: "发送", exact: true}).click();
  await expect(page.getByText("按你当前的其他条件，有在架房源的区域包括甘井子区。")).toBeVisible();
  await expect(page.getByRole("group", {name: "你想住在哪个区域？"})).toBeVisible();
  await expect(message).toBeHidden();
});

test("推荐卡片在后续对话和刷新后仍可展开", async ({ page }) => {
  const listing = {listing_id: 41, district: "沙河口区", layout: "一室一厅", rent_monthly: "1400.00",
    area_sqm: 35, min_lease_months: 6, allow_pet: true};
  const cards = [{listing, reasons: ["月租符合预算。"]}];
  const history = [{user_text: "按已选条件找房", blocks: [
    {type: "text", text: "推荐一套。"}, {type: "recommendations", items: cards},
  ]}];
  let context = {session_id: "session", status: "matched", reply: "推荐一套。", history,
    filters: {budget_min: "1200", budget: "1500"}, candidates: {items: [listing], total: 1, page: 1, page_size: 12},
    recommendations: cards};
  await page.route("**/api/auth/session", route => route.fulfill({json: {data: {role: "tenant"}}}));
  await page.route("**/api/me/search-context", route => route.fulfill({json: {data: context}}));
  await page.route("**/api/agent/search/options", route =>
    route.fulfill({json: {data: {district: [listing.district], layout: [listing.layout]}}}));
  await page.route("**/api/agent/search", route => {
    const body = route.request().postDataJSON();
    expect(body.filters).toEqual({budget: "1450"});
    const reply = "公开押金为 ¥1400.00。";
    context = {session_id: "session", filters: {...context.filters, ...body.filters}, reply,
      history: [...history, {user_text: body.message, blocks: [{type: "text", text: reply}]}]};
    return route.fulfill({json: {data: context}});
  });
  await page.goto("/#searchAgent");
  await expect(page.getByRole("heading", {name: "推荐房源"})).toBeVisible();
  await page.getByText("找房条件", {exact: true}).click();
  await page.getByLabel("月租上限（元）").fill("1450");
  await page.getByRole("textbox", {name: "找房需求"}).fill("这套押金是多少？");
  await page.getByRole("button", {name: "发送", exact: true}).click();
  await expect(page.getByText("公开押金为 ¥1400.00。")).toBeVisible();
  await page.reload();
  const previous = page.getByRole("region", {name: "历史推荐"});
  await expect(previous.getByRole("link", {name: "沙河口区 · 一室一厅"})).toBeVisible();
  await previous.getByText("推荐理由").click();
  await expect(previous.getByText("月租符合预算。")).toBeVisible();
  await expect(previous.getByRole("checkbox")).toHaveCount(0);
});
