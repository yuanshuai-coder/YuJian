const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const path = require("node:path");
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || "playwright");

async function main() {
  const browser = await chromium.launch({
    executablePath: process.env.CHROME_PATH || undefined, headless: true,
    args: ["--no-proxy-server"],
  });
  try {
    for (const width of [1366, 390]) {
      const page = await browser.newPage({ viewport: { width, height: 900 } });
      const errors = [];
      page.on("pageerror", error => errors.push(error.message));
      const fixture = process.env.WEB_FIXTURE === "1";
      const url = fixture ? "http://yujian.test/" : process.env.WEB_URL || "http://127.0.0.1:18081/";
      if (fixture) {
        const root = path.resolve(__dirname, "../frontend/dist");
        const sample = { listing_id: 1, district: "高新园区", layout: "一室一厅", area_sqm: "55.00",
          min_lease_months: 2, rent_monthly: "1500.00", deposit_amount: "1500.00", service_fee: "0.00", other_fee: "0.00" };
        const types = { ".html": "text/html", ".css": "text/css", ".js": "text/javascript", ".jpg": "image/jpeg", ".svg": "image/svg+xml" };
        await page.route("http://yujian.test/**", async route => {
          const pathname = new URL(route.request().url()).pathname;
          if (pathname.startsWith("/api/")) {
            const data = pathname === "/api/listings" ? { total: 1, items: [sample] }
              : pathname === "/api/listings/1" ? sample : { items: [] };
            await route.fulfill({ json: { code: 200, data } });
            return;
          }
          const asset = path.resolve(root, "." + (pathname === "/" ? "/index.html" : pathname));
          if (!asset.startsWith(root + path.sep)) return route.abort();
          try { await route.fulfill({ body: await fs.readFile(asset), contentType: types[path.extname(asset)] }); }
          catch { await route.fulfill({ status: 404 }); }
        });
      }
      const response = await page.goto(url);
      assert.equal(response.status(), 200);
      await page.locator(".home-slide.is-shown").waitFor();
      assert.equal(await page.getByRole("navigation", { name: "业务导航" }).count(), 1);
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
      if (process.env.EXPECT_API === "1") {
        assert.equal(await page.getByRole("heading", { name: "在架房源" }).count(), 1);
        const detailsLink = page.getByRole("link", { name: "查看房源" }).first();
        if (await detailsLink.count()) {
          await detailsLink.click();
          await page.getByRole("heading", { name: "租金与费用" }).waitFor();
          await page.getByRole("link", { name: "返回房源" }).click();
          await page.getByRole("heading", { name: "在架房源" }).waitFor();
        }
      }
      assert.deepEqual(errors, []);
      if (process.env.SCREENSHOT_DIR) await page.screenshot({ path: `${process.env.SCREENSHOT_DIR}/yujian-${width}.png` });
      console.log(`Browser OK (${width}px)`);
      await page.close();
    }
  } finally { await browser.close(); }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
