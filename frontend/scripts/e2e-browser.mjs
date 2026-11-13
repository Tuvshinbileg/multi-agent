// Browser e2e for the LOS frontend in API mode (real Chrome).
// BACKEND_PID: if set, the hung-backend check SIGSTOPs it (accepts TCP, never answers) and resumes it after.
import { chromium } from "playwright-core";

const BASE = process.env.BASE ?? "http://localhost:3100";
const PID = process.env.BACKEND_PID ? Number(process.env.BACKEND_PID) : null;
const browser = await chromium.launch({ channel: "chrome", headless: !process.env.HEADED });
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });

const problems = [];
page.on("pageerror", (e) => problems.push("pageerror: " + e.message.split("\n")[0]));
page.on("console", (m) => {
  if (m.type() !== "error") return;
  const t = m.text();
  // 404 on /assessment is the API's "no assessment yet" answer, not a failure.
  if (/status of 404/.test(t)) return;
  problems.push("console.error: " + t.split("\n")[0].slice(0, 200));
});

let failed = 0;
async function check(name, fn) {
  const before = problems.length;
  const t = Date.now();
  try {
    await fn();
    const extra = problems.slice(before);
    if (extra.length) throw new Error(extra.join(" | "));
    console.log(`PASS ${name} (${Date.now() - t}ms)`);
  } catch (e) {
    failed++;
    console.log(`FAIL ${name}: ${e.message.split("\n")[0]}`);
  }
}
const caseTitle = (id) => page.getByText(new RegExp(`#${id} ·`)).first();

await check("dashboard renders", async () => {
  await page.goto(BASE + "/dashboard", { waitUntil: "load" });
  await page.getByRole("link", { name: /Кейсүүд/ }).first().waitFor({ timeout: 15000 }).catch(() => {});
  await page.waitForLoadState("networkidle");
});

let ids = [];
await check("/cases redirects to newest and hydrates", async () => {
  await page.goto(BASE + "/cases", { waitUntil: "load" });
  await page.waitForURL(/\/cases\/\d+$/, { timeout: 15000 });
  const id = page.url().split("/").pop();
  await caseTitle(id).waitFor({ timeout: 15000 });
  await page.waitForLoadState("networkidle");
  ids = await page.locator('a[href^="/cases/"]').evaluateAll((as) => [...new Set(as.map((a) => a.getAttribute("href").split("/").pop()))]);
  if (ids.length < 2) throw new Error("queue has " + ids.length + " cases");
});

await check("client navigation across 5 cases", async () => {
  for (const id of ids.slice(0, 5)) {
    await page.locator(`a[href="/cases/${id}"]`).first().click();
    await page.waitForURL(`**/cases/${id}`, { timeout: 10000 });
    await caseTitle(id).waitFor({ timeout: 10000 });
  }
  await page.waitForLoadState("networkidle");
});

await check("back/forward", async () => {
  await page.goBack();
  await caseTitle(ids[3]).waitFor({ timeout: 10000 });
  await page.goForward();
  await caseTitle(ids[4]).waitFor({ timeout: 10000 });
});

await check("command menu: Ctrl+K, search, Enter opens case", async () => {
  const target = ids[1];
  await page.keyboard.press("Control+k");
  const input = page.getByPlaceholder(/Кейсийн дугаар/);
  await input.waitFor({ timeout: 5000 });
  await input.fill(target);
  await page.getByRole("option").filter({ hasText: `#${target}` }).first().waitFor({ timeout: 10000 });
  await page.keyboard.press("Enter");
  await page.waitForURL(`**/cases/${target}`, { timeout: 10000 });
  await caseTitle(target).waitFor({ timeout: 10000 });
  if (await input.isVisible()) throw new Error("menu still open");
});

await check("command menu: page entry", async () => {
  await page.keyboard.press("Control+k");
  await page.getByPlaceholder(/Кейсийн дугаар/).fill("Dashboard");
  await page.keyboard.press("Enter");
  await page.waitForURL("**/dashboard", { timeout: 10000 });
});

await check("unknown case shows not-found inside the shell", async () => {
  await page.goto(BASE + "/cases/999999", { waitUntil: "load" });
  await page.getByText("Кейс олдсонгүй").waitFor({ timeout: 15000 });
  await page.locator('a[href^="/cases/"]').first().waitFor({ timeout: 10000 }); // queue still there
});

await check("non-numeric case id shows not-found", async () => {
  await page.goto(BASE + "/cases/abc", { waitUntil: "load" });
  await page.getByText("Кейс олдсонгүй").waitFor({ timeout: 15000 });
});

if (PID) {
  // Next dev keeps the shell; the case page must give up within the read timeout instead of spinning forever.
  const id = ids[2];
  process.kill(PID, "SIGSTOP");
  try {
    await check("hung backend: case page shows error state, not endless skeleton", async () => {
      const before = problems.length;
      page.goto(BASE + `/cases/${id}`).catch(() => {});
      await page.getByText("Кейсийг ачаалж чадсангүй").waitFor({ timeout: 40000 });
      problems.length = before; // the error boundary logs the error on purpose
    });
  } finally {
    process.kill(PID, "SIGCONT");
  }
  await check("retry recovers once backend is back", async () => {
    await page.getByRole("button", { name: "Дахин ачаалах" }).click();
    await caseTitle(id).waitFor({ timeout: 20000 });
  });
}

await page.screenshot({ path: process.env.SCREENSHOT ?? "/tmp/los-e2e.png" });
await browser.close();
console.log(failed ? `${failed} FAILED` : "ALL PASSED");
process.exit(failed ? 1 : 0);
