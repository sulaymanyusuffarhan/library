import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

const runBrowser = process.env.LAYOUT_E2E === "1";

test("responsive layout contract (static stylesheet invariants)", async () => {
  const [webCss, adminCss, livePage] = await Promise.all([
    readFile(new URL("../src/styles.css", import.meta.url), "utf8"),
    readFile(new URL("../../admin/src/styles.css", import.meta.url), "utf8"),
    readFile(new URL("../src/pages/Live.tsx", import.meta.url), "utf8"),
  ]);

  // Public platform: collapses the navigation and widens touch targets on small screens.
  assert.match(webCss, /@media\s*\(max-width:\s*900px\)/);
  assert.match(webCss, /\.nav\s*\{\s*display:\s*none/);
  assert.match(webCss, /\.nav\.open\s*\{[\s\S]*display:\s*flex[\s\S]*position:\s*fixed/);
  assert.match(webCss, /\.menu-btn\s*\{\s*display:\s*inline-flex\s*!important/);
  assert.match(webCss, /@media\s*\(min-width:\s*901px\)[\s\S]*\.menu-btn\s*\{\s*display:\s*none\s*!important/);
  assert.match(webCss, /\.player-frame\s*\{[\s\S]*aspect-ratio:\s*16\/9/);
  // TV guide: horizontally scrollable grid, sticky 132px channel rail, now-line, collapsed settings rows on mobile.
  assert.match(webCss, /\.epg-scroll\s*\{[\s\S]*overflow-x:\s*auto/);
  assert.match(webCss, /\.epg-rail\s*\{[\s\S]*flex:\s*0\s*0\s*132px/);
  assert.match(webCss, /\.epg-now-line\s*\{[\s\S]*width:\s*2px/);
  assert.match(webCss, /@media\s*\(max-width:\s*700px\)\s*\{\s*\.settings-row\s*\{\s*grid-template-columns:\s*1fr/);
  assert.match(livePage, /repeat\(auto-fill,minmax\(260px,1fr\)\)/);

  // Staff portal: tables and dense operational panels must remain usable on phones/tablets.
  assert.match(adminCss, /\.panel/);
  assert.match(adminCss, /@media\s*\(max-width:\s*900px\)[\s\S]*\.layout\s*\{\s*grid-template-columns:\s*1fr/);
  assert.match(adminCss, /\.sidebar\s*\{[\s\S]*flex-wrap:\s*wrap/);

  // No page may rely on fixed 1000px-only widths that force horizontal scroll on mobile.
  for (const [name, css] of [["web", webCss], ["admin", adminCss]]) {
    const fixedViolations = css.match(/(?<!max-)width:\s*1[0-9]{3}px/g) ?? [];
    assert.deepEqual(fixedViolations, [], `${name} stylesheet contains viewport-breaking fixed widths`);
  }
});

if (runBrowser) {
  const { default: sparticuzChromium } = await import("@sparticuz/chromium");
  const { chromium } = await import("playwright-core");
  const WEB = process.env.WEB_BASE_URL || "http://127.0.0.1:5173";
  const ADMIN = process.env.ADMIN_BASE_URL || "http://127.0.0.1:5174";
  const viewports = [
    { name: "mobile", width: 390, height: 844, isMobile: true },
    { name: "tablet", width: 820, height: 1180, isMobile: true },
    { name: "desktop", width: 1440, height: 900, isMobile: false },
  ];

  let browser;
  test.before(async () => {
    browser = await chromium.launch({ args: sparticuzChromium.args, executablePath: await sparticuzChromium.executablePath(), headless: sparticuzChromium.headless });
  });
  test.after(async () => { await browser?.close(); });

  async function assertVisible(page, selector, label) {
    assert.ok(await page.locator(selector).first().isVisible(), `${label} must be visible`);
  }

  for (const viewport of viewports) {
    test(`browser layout: ${viewport.name}`, async () => {
      const context = await browser.newContext({ viewport: { width: viewport.width, height: viewport.height }, isMobile: viewport.isMobile, deviceScaleFactor: viewport.isMobile ? 2 : 1 });
      const page = await context.newPage();
      for (const route of ["/", "/live/tv", "/live/radio", "/login", "/tv-guide", "/account"]) {
        await page.goto(`${WEB}${route}`, { waitUntil: "domcontentloaded", timeout: 20000 });
        await page.waitForTimeout(350);
        const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
        assert.ok(overflow <= 1, `${route} overflow ${overflow}px at ${viewport.width}px`);
        await assertVisible(page, ".brand", `${route} brand`);
        await assertVisible(page, ".search-box input", `${route} search`);
      }
      await page.goto(ADMIN, { waitUntil: "domcontentloaded", timeout: 20000 });
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
      assert.ok(overflow <= 1, `staff portal overflow ${overflow}px at ${viewport.width}px`);
      await assertVisible(page, ".login-card h1", "staff portal heading");
      await context.close();
    });
  }
}
