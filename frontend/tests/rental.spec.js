import { randomInt, randomBytes } from "node:crypto";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { expect, test } from "@playwright/test";

const root = fileURLToPath(new URL("../../", import.meta.url));
const file = name => fileURLToPath(new URL(`../public/assets/${name}`, import.meta.url));
const phone = () => `19${String(randomInt(1e9)).padStart(9, "0")}`;
const password = randomBytes(20).toString("hex");
const future = days => new Date(Date.now() + days * 86400000).toISOString().slice(0, 10);
const localDateTime = (day, hour) => `${future(day)}T${hour}:00`;

async function open(page, route = "") {
  await page.goto(`/${route}`);
  await expect(page.locator(".home-slide.is-shown")).toBeVisible();
}

async function register(page, userPhone, role) {
  await open(page);
  await page.getByRole("button", { name: "登录 / 注册" }).click();
  await page.getByRole("button", { name: "创建租客或房东账号" }).click();
  const dialog = page.locator("dialog");
  await dialog.locator('[name="phone"]').fill(userPhone);
  await dialog.locator('[name="role"]').selectOption(role);
  await dialog.getByRole("button", { name: "获取验证码" }).click();
  await expect(dialog.locator('[name="code"]')).toHaveValue(/^\d{6}$/);
  await dialog.locator('[name="password"]').fill(password);
  await dialog.getByRole("button", { name: "注册并登录" }).click();
  await expect(dialog).toBeHidden();
}

async function login(page, userPhone) {
  await open(page);
  await page.getByRole("button", { name: "登录 / 注册" }).click();
  const dialog = page.locator("dialog");
  await dialog.locator('[name="phone"]').fill(userPhone);
  await dialog.locator('[name="password"]').fill(password);
  await dialog.getByRole("button", { name: "登录", exact: true }).click();
  await expect(dialog).toBeHidden();
}

async function submit(page, title, input = {}, files = {}) {
  const dialog = page.locator("dialog");
  await expect(dialog.locator("#dialog-title")).toHaveText(title);
  for (const [name,value] of Object.entries(input)) await dialog.locator(`[name="${name}"]`).fill(value);
  for (const [name,value] of Object.entries(files)) await dialog.locator(`[name="${name}"]`).setInputFiles(value);
  await dialog.locator('button[type="submit"]').click();
  await expect(dialog, (await dialog.locator(".error").textContent()) || title).toBeHidden({ timeout: 12000 });
}

async function nav(page, title) {
  const primary = page.getByRole("navigation", {name:"业务导航"}).getByRole("link", {name:title, exact:true});
  if (await primary.count()) return primary.click();
  const avatar = page.getByRole("button", {name:/^(租客|房东)个人菜单$/});
  const isTenant = await avatar.getAttribute("aria-label") === "租客个人菜单";
  await avatar.click();
  const label = (isTenant && {"看房预约":"我的预约", "意向与合同":"我的合同"}[title]) || title;
  return page.getByRole("navigation", {name:/^(租客|房东)个人菜单$/}).getByRole("link", {name:label, exact:true}).click();
}
const button = (page, name) => page.locator("#main").getByRole("button", { name, exact: true });

test("四种身份通过真实接口访问业务页面并完成租赁流程", async ({ browser, baseURL }) => {
  if (!(process.env.MYSQL_DATABASE || "").startsWith("house_rental_test")) {
    throw new Error("请先配置隔离测试数据库 house_rental_test*");
  }
  const staff = phone();
  const admin = phone();
  execFileSync(process.env.HOUSE_PYTHON || (process.platform==="win32" ? ".venv/Scripts/python.exe" : ".venv/bin/python"), [
    "-c", "import os; from backend.core.security import hasher; from backend.infrastructure.database import engine,run; db=engine().connect(); digest=hasher.hash(os.environ['E2E_PASSWORD']); run(db,\"INSERT INTO sys_user(phone,password_hash,role_code) VALUES (:staff,:digest,'operator'),(:admin,:digest,'admin')\",staff=os.environ['E2E_PHONE'],admin=os.environ['E2E_ADMIN'],digest=digest); db.commit(); db.close()",
  ], { cwd:root, env:{...process.env,E2E_PHONE:staff,E2E_ADMIN:admin,E2E_PASSWORD:password} });
  const tenant = await browser.newPage({ baseURL, viewport:{width:390,height:844} });
  const owner = await browser.newPage({ baseURL });
  const ops = await browser.newPage({ baseURL });
  const adminPage = await browser.newPage({ baseURL, viewport: { width:390, height:844 } });
  const errors = [];
  for (const page of [tenant, owner, ops, adminPage]) page.on("pageerror", error => errors.push(error.message));
  const who = `演示房东${randomInt(1e7)}`;
  const district = `联调区${randomInt(1e7)}`;
  await register(tenant, phone(), "tenant");
  await register(owner, phone(), "landlord");
  await login(ops, staff);
  await login(adminPage, admin);
  await expect(adminPage.getByRole("heading", { name:"系统总览", exact:true })).toBeVisible();
  await expect(adminPage.getByText("业务数据库")).toBeVisible();
  await expect(adminPage.locator(".system-status .badge").filter({hasText:"正常"})).toHaveCount(2);
  expect(await adminPage.evaluate(() => document.documentElement.scrollWidth)).toBe(390);

  await nav(owner,"我的房源");
  await button(owner,"提交房东认证").click();
  await submit(owner,"房东认证",{real_name:who,id_no_mask:"99******11"},{material:file("bright.jpg")});
  await nav(ops,"审核待办");
  await ops.locator("article").filter({hasText:who}).getByRole("button",{name:"通过",exact:true}).click();
  await submit(ops,"通过认证");
  await nav(owner,"找好房");
  await nav(owner,"我的房源");
  await button(owner,"发布房源").click();
  await submit(owner,"提交房源审核",{district,address_detail:"虚构路 1 号",layout:"一室一厅",area_sqm:"60",rent_monthly:"1000",service_fee:"10",available_time_note:"提前预约"},
    {images:["bright.jpg","living.jpg","warm.jpg"].map(file)});
  await nav(ops,"运营工作台");
  await nav(ops,"审核待办");
  await ops.locator("article").filter({hasText:district}).getByRole("button",{name:"通过",exact:true}).click();
  await submit(ops,"通过房源");
  await nav(ops,"审核历史");
  await expect(ops.getByRole("heading", { name:"审核历史", exact:true })).toBeVisible();
  await nav(ops,"资金流水");
  await expect(ops.getByRole("heading", { name:"资金流水", exact:true })).toBeVisible();

  await nav(tenant,"智能找房");
  await tenant.getByText("找房条件", {exact:true}).click();
  await tenant.getByLabel("区域", {exact:true}).selectOption(district);
  await tenant.getByLabel("月租上限（元）").fill("1050");
  await button(tenant,"按现有条件找房").click();
  await expect(tenant.getByRole("heading", {name:"推荐房源"})).toBeVisible();
  await expect(tenant.locator(".agent-user .agent-bubble")).toHaveText("按已选条件找房");
  await expect(tenant.locator(".agent-assistant .agent-bubble").first()).toBeVisible();
  await tenant.getByText("推荐理由", {exact:true}).first().click();
  await expect(tenant.getByText(/月租 ¥1000.00，符合 ¥1050.00/)).toBeVisible();
  await tenant.reload();
  await tenant.getByText("找房条件", {exact:true}).click();
  await expect(tenant.getByLabel("区域", {exact:true})).toHaveValue(district);
  await expect(tenant.getByRole("heading", {name:"推荐房源"})).toBeVisible();
  await button(tenant,"清空条件").click();
  await expect(tenant.getByLabel("区域", {exact:true})).toHaveValue("");
  await nav(tenant,"找好房");

  await tenant.getByRole("combobox", {name: "区域", exact: true}).selectOption(district);
  await button(tenant,"搜索房源").click();
  await expect.poll(() => tenant.locator(".home-grid .listing-photo img").evaluate(img => img.complete && img.naturalWidth > 1)).toBe(true);
  await tenant.getByRole("link",{name:"查看房源"}).click();
  await expect(tenant.getByRole("heading",{name:"租金与费用"})).toBeVisible();
  await expect.poll(() => tenant.locator(".listing-detail img").evaluate(img=>img.complete && img.naturalWidth>0)).toBe(true);
  await expect.poll(() => tenant.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
  await button(tenant,"联系房东").click();
  await tenant.getByRole("textbox", {name:"输入消息"}).fill(`咨询 ${district}`);
  await button(tenant,"发送").click();
  await expect(tenant.getByText(`咨询 ${district}`, {exact:true}).last()).toBeVisible();
  await nav(owner,"聊一聊");
  await owner.locator("#room-threads a").filter({hasText:district}).click();
  await owner.getByRole("textbox", {name:"输入消息"}).fill("您好，可以继续沟通看房时间。");
  await button(owner,"发送").click();
  await expect(tenant.locator("#room-messages").getByText("您好，可以继续沟通看房时间。")).toBeVisible();
  await tenant.locator("#room-title a").click();
  await button(tenant,"举报").click();
  await submit(tenant,"举报房源",{report_type:"测试举报",content:district});
  await nav(ops,"举报处理");
  await ops.locator("article").filter({hasText:district}).getByRole("button",{name:"处理举报"}).click();
  const reportDecision = `核对完成，保留在架：${district}`;
  await submit(ops,"处理举报",{content:reportDecision});
  await expect(ops.getByText(reportDecision,{exact:true})).toBeVisible();
  await nav(ops,"公告管理");
  await button(ops,"发布公告").click();
  await submit(ops,"发布公告",{title:district,content:"联调公告"});
  await expect(ops.getByRole("heading",{name:district})).toBeVisible();
  await ops.locator("article").filter({hasText:district}).getByRole("button",{name:"撤下公告"}).click();
  await submit(ops,"撤下公告");
  await button(tenant,"收藏").click();
  await submit(tenant,"建立求租档案",{budget_max:"2000",district});
  await button(tenant,"收藏").click();
  await expect(tenant.locator("#toast")).toHaveText("操作已完成");
  const detailLocation = new URL(tenant.url()).hash;
  await nav(tenant,"我的收藏");
  await expect(tenant.getByRole("heading", {name:"我的收藏", exact:true})).toBeVisible();
  await tenant.evaluate(hash => { location.hash=hash; }, detailLocation);
  await button(tenant,"申请看房").click();
  await submit(tenant,"申请看房",{start_time:localDateTime(2,10),end_time:localDateTime(2,11),note:district});
  await nav(owner,"聊一聊");
  await owner.locator("#room-threads a").filter({hasText:district}).click();
  await owner.getByRole("region",{name:"看房申请"}).filter({hasText:district}).getByRole("button",{name:"接受看房"}).click();
  await submit(owner,"接受看房");
  const detailHash = new URL(tenant.url()).hash;
  await nav(tenant,"看房预约");
  await expect(tenant.getByText("已预约",{exact:true})).toBeVisible();
  await tenant.reload();
  await expect(tenant.locator("#identity")).toHaveText("租客");
  await expect(tenant.getByText("已预约",{exact:true})).toBeVisible();
  await tenant.evaluate(hash => { location.hash=hash; }, detailHash);
  await button(tenant,"提交租赁意向").click();
  await submit(tenant,"提交租赁意向",{move_in_date:future(3),lease_months:"2"});
  await nav(owner,"意向与合同");
  await button(owner,"接受意向").click();
  await submit(owner,"接受意向");
  await button(owner,"确认合同").click();
  await submit(owner,"确认合同");
  await nav(tenant,"意向与合同");
  await button(tenant,"确认合同").click();
  await submit(tenant,"确认合同");
  await nav(tenant,"账单与退租");
  await expect(tenant.getByText(/3,010\.00/)).toBeVisible();
  await button(tenant,"确认付款").click();
  await submit(tenant,"确认付款");
  await nav(tenant,"意向与合同");
  await button(tenant,"办理入住交割").click();
  await submit(tenant,"入住交割",{checklist:"钥匙两把，设施完好"});
  await nav(owner,"账单与退租");
  await nav(owner,"意向与合同");
  await button(owner,"办理入住交割").click();
  await submit(owner,"入住交割");
  await nav(tenant,"账单与退租");
  await nav(tenant,"意向与合同");
  await button(tenant,"申请退租").click();
  await submit(tenant,"申请退租",{requested_date:future(5),reason:"联调退租"});
  await nav(owner,"账单与退租");
  await button(owner,"退租验收").click();
  await submit(owner,"退租验收",{inspection_note:"核对钥匙",deduction_amount:"100",deduction_reason:"演示清洁费"});
  await nav(tenant,"账单与退租");
  await expect(tenant.getByText(/应退 ¥900\.00/)).toBeVisible();
  await button(tenant,"确认结算").click();
  await submit(tenant,"确认结算");
  await nav(owner,"意向与合同");
  await nav(owner,"账单与退租");
  await button(owner,"确认退款").click();
  await submit(owner,"确认退款");
  await nav(tenant,"意向与合同");
  await button(tenant,"评价房源").click();
  await submit(tenant,"评价房源",{content:"联调评价"});
  await nav(tenant,"客服工单");
  await button(tenant,"新建工单").click();
  await submit(tenant,"新建客服工单",{subject:district,content:"联调咨询"});
  await nav(ops,"客服工单");
  await ops.locator("article").filter({hasText:district}).getByRole("button",{name:"回复工单"}).click();
  await submit(ops,"回复客服工单",{content:"已回复"});
  await tenant.getByRole("button",{name:"租客个人菜单"}).click();
  await tenant.getByRole("button",{name:"退出登录"}).click();
  await expect(tenant.locator("#identity")).toHaveText("访客");
  await tenant.reload();
  await expect(tenant.locator("#identity")).toHaveText("访客");
  expect(errors).toEqual([]);
});
