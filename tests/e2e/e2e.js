// End-to-end + accessibility checks. Needs a running server (make run) and Chrome/Chromium.
//   cd tests/e2e && npm install && BASE=http://localhost:8000 CHROME=/usr/bin/google-chrome npm test
const fs = require("fs");
const puppeteer = require("puppeteer-core");
const axeSource = fs.readFileSync(require.resolve("axe-core/axe.min.js"), "utf8");

const BASE = process.env.BASE || "http://localhost:8000";
const CHROME = process.env.CHROME || ["/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser",
  "C:/Program Files/Google/Chrome/Application/chrome.exe", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]
  .find((p) => fs.existsSync(p));
let failures = 0;
const check = (ok, msg) => { console.log(`${ok ? "ok  " : "FAIL"} ${msg}`); if (!ok) failures++; };

async function axe(page, label) {
  await new Promise((r) => setTimeout(r, 400)); // let the 220 ms fade-in finish: mid-fade text is semi-transparent
  await page.evaluate(axeSource);
  const res = await page.evaluate(() => axe.run(document, { runOnly: ["wcag2a", "wcag2aa", "wcag21aa", "best-practice"] }));
  const serious = res.violations.filter((v) => ["serious", "critical"].includes(v.impact));
  serious.forEach((v) => console.log(`     ${v.id}: ${v.help} (${v.nodes.length}) e.g. ${v.nodes[0].target} ${v.nodes[0].any?.[0]?.message || ""}`));
  res.violations.filter((v) => !serious.includes(v)).forEach((v) => console.log(`     minor ${v.id}: ${v.help}`));
  check(serious.length === 0, `${label}: no serious accessibility violations`);
}

(async () => {
  const browser = await puppeteer.launch({ executablePath: CHROME, args: ["--no-sandbox"] });
  const page = await browser.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));

  for (const [w, h, label] of [[1366, 900, "desktop"], [390, 844, "phone"], [320, 640, "small phone"]]) {
    await page.setViewport({ width: w, height: h });
    await page.goto(`${BASE}/`, { waitUntil: "networkidle0" });
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
    check(!overflow, `${label}: no horizontal scrolling`);
  }
  await page.setViewport({ width: 1366, height: 900 });
  await page.goto(`${BASE}/`, { waitUntil: "networkidle0" });
  await axe(page, "home");
  check((await page.$$("#sample-list li")).length === 10, "home: 10 samples listed");

  // keyboard: skip link first, then header link; focus ring visible
  await page.keyboard.press("Tab");
  check(await page.evaluate(() => document.activeElement.classList.contains("skip")), "keyboard: skip link is first");
  let reached = false;
  for (let i = 0; i < 20 && !reached; i++) {
    await page.keyboard.press("Tab");
    reached = await page.evaluate(() => document.activeElement?.id === "submit");
  }
  check(reached, "keyboard: Check button reachable with Tab");
  const ring = await page.evaluate(() => { const s = getComputedStyle(document.activeElement); return s.outlineStyle !== "none" && parseFloat(s.outlineWidth) >= 2; });
  check(ring, "keyboard: visible focus ring on the focused button");

  // empty submit shows an error
  await page.click("#submit");
  check(await page.$eval("#error", (e) => !e.hidden && e.textContent.length > 5), "empty submit shows an error");

  // scam sample end to end
  await page.click("#sample-list li:nth-child(1) button");
  await page.click("#submit");
  await page.waitForSelector("#view-result:not([hidden])", { timeout: 20000 });
  const r = await page.evaluate(() => ({
    score: +document.querySelector("#score").firstChild.nodeValue, verdict: document.querySelector("#verdict").textContent,
    flags: document.querySelectorAll(".flag").length, marks: document.querySelectorAll("#offer mark").length,
    steps: document.querySelectorAll("#steps li").length }));
  check(r.score >= 70 && /scam/i.test(r.verdict), `scam sample: ${r.score}/100, ${r.verdict}`);
  check(r.flags >= 2 && r.marks >= 1 && r.steps >= 2, `scam sample: ${r.flags} flags, ${r.marks} highlights, ${r.steps} steps`);
  await axe(page, "result");
  await page.hover(".flag");
  check(await page.$eval("#offer mark", (m) => document.querySelectorAll("#offer mark.is-active").length > 0), "hovering a flag highlights its line");

  // genuine sample
  await page.click("#again");
  await page.click("#sample-list li:nth-child(2) button");
  await page.click("#submit");
  await page.waitForSelector("#view-result:not([hidden])", { timeout: 20000 });
  const g = await page.evaluate(() => ({ score: +document.querySelector("#score").firstChild.nodeValue, verdict: document.querySelector("#verdict").textContent }));
  check(g.score < 35 && /genuine/i.test(g.verdict), `genuine sample: ${g.score}/100, ${g.verdict}`);

  // upload a PDF through the UI
  await page.click("#again");
  await page.click("#tab-file");
  const pdf = `${__dirname}/fixture-offer.pdf`;
  if (fs.existsSync(pdf)) {
    const input = await page.$("#offer-file");
    await input.uploadFile(pdf);
    await page.click("#submit");
    await page.waitForSelector("#view-result:not([hidden])", { timeout: 60000 });
    check(await page.$$eval(".flag", (l) => l.length) >= 1, "PDF upload through the page is analysed");
  }

  for (const p of ["about", "report"]) {
    await page.goto(`${BASE}/${p}`, { waitUntil: "networkidle0" });
    await axe(page, p);
  }
  await page.goto(`${BASE}/about`, { waitUntil: "networkidle0" });
  check(await page.$$eval("#metrics tbody tr", (l) => l.length) >= 3, "about: metrics table filled from /metrics");
  check(errors.length === 0, `no JavaScript errors${errors.length ? ": " + errors.join(" | ") : ""}`);
  await browser.close();
  console.log(failures ? `\n${failures} check(s) failed` : "\nall browser checks passed");
  process.exit(failures ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });
