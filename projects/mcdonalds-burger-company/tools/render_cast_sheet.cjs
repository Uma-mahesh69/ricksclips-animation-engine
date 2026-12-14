const { chromium } = require("playwright");

const [url, output] = process.argv.slice(2);
if (!url || !output) {
  console.error("usage: node render_cast_sheet.cjs <url> <output.png>");
  process.exit(2);
}

(async () => {
  const browser = await chromium.launch({
    headless: true,
    args: ["--no-sandbox", "--disable-dev-shm-usage"],
  });
  try {
    const page = await browser.newPage({ viewport: { width: 1200, height: 900 } });
    page.on("pageerror", (error) => console.error(error.message));
    await page.goto(url, { waitUntil: "load" });
    await page.waitForFunction(() => window.sheetReady === true, null, { timeout: 30000 });
    await page.screenshot({ path: output, fullPage: true });
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exit(1);
});
