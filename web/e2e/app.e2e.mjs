// End-to-end check of the whole app on a phone-sized screen, against the local fake API.
//   terminal 1:  python scripts/dev_server.py --fake
//   terminal 2:  cd web && npm run build && npx vite preview --port 4173
//   terminal 3:  cd web && npm i --no-save playwright && npx playwright install chromium && node e2e/app.e2e.mjs
// Screenshots go to e2e/shots/ (gitignored).
import { mkdirSync } from "node:fs";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const require = createRequire(import.meta.url);
const { chromium, devices } = require("playwright");
const APP = process.env.APP_URL || "http://localhost:4173";
const SHOTS = fileURLToPath(new URL("./shots/", import.meta.url));
mkdirSync(SHOTS, { recursive: true });
const scale = Number(process.env.SCALE || 1);

let failures = 0;
async function step(name, fn) {
  try {
    await fn();
    console.log(`✅ ${name}`);
  } catch (e) {
    failures++;
    console.log(`❌ ${name}\n   ${e.message.split("\n")[0]}`);
  }
}

const browser = await chromium.launch();
const ctx = await browser.newContext({ ...devices["Pixel 7"], deviceScaleFactor: scale });
await ctx.addInitScript(() => {
  if (!localStorage.getItem("sr.lang")) localStorage.setItem("sr.lang", "en");
});
const p = await ctx.newPage();
const errors = [];
p.on("pageerror", (e) => errors.push(e.message));
const shot = (n) => p.screenshot({ path: `${SHOTS}${n}.png` });
const tab = (name) => p.locator("nav button", { hasText: name }).click();

await p.goto(APP);

await step("Today: stitching list fills the day", async () => {
  await p.getByText("Stitch today").waitFor();
  await p.getByText("16 of 16 h").waitFor();
  await shot("01-today");
});

await step("Season Pulse: 22 Dec is full, 25 Dec has room", async () => {
  await tab("Calendar");  // runs first, on the untouched demo data
  await p.getByRole("button", { name: /22 Dec.*(Full|Almost full)/ }).click();
  await p.getByText(/Nothing more fits|You can still promise/).waitFor();
  await p.getByRole("button", { name: /25 Dec/ }).click();
  await p.getByText(/you can still promise/i).waitFor();
  await shot("06-pulse");
});

await step("back to Today", async () => {
  await tab("Today");
  await p.getByText("Stitch today").waitFor();
});

await step("Today: morning plan is made in the shop's language (template in fake mode)", async () => {
  await p.getByRole("button", { name: /Make today's plan/ }).click();
  await p.getByText(/శుభోదయం|Good morning/).waitFor({ timeout: 15000 });
  await shot("02-morning");
});

await step("Today: ticking a job sends progress", async () => {
  const box = p.locator('input[type="checkbox"]').first();
  const req = p.waitForRequest((r) => r.url().includes("/progress"));
  await box.check();
  await req;
});

await step("New order: typed message -> red verdict -> offer 25th -> green -> confirm", async () => {
  await tab("New order");
  await p.getByText("Type or paste message").click();
  await p.locator("textarea").fill("Sneha, designer blouse, 22nd");
  await p.getByText("Read this order").click();
  await p.getByText("Not by").waitFor({ timeout: 20000 });
  if (await p.getByText("Reply on WhatsApp").count()) throw new Error("reply offered for an impossible date");
  await shot("03-verdict-no");
  await p.getByRole("button", { name: /Offer/ }).click();
  await p.getByText(/Yes, you can deliver/).waitFor();
  await p.getByText("Reply on WhatsApp").waitFor();
  await shot("04-verdict-yes");
  await p.getByRole("button", { name: /Confirm order/ }).click();
  await p.getByText("Order saved").waitFor();
});

await step("Orders: status change + Notify 'ready' message with WhatsApp link", async () => {
  await tab("Orders");
  await p.getByText("Sneha").first().click();
  await p.getByRole("button", { name: "Ready", exact: true }).click();
  await p.getByRole("button", { name: /Ready msg/ }).click();
  await p.locator("textarea").waitFor();
  const text = await p.locator("textarea").inputValue();
  if (!text.includes("Sneha")) throw new Error(`message: ${text}`);
  const href = await p.getByText("Open in WhatsApp").getAttribute("href");
  if (!href.startsWith("https://wa.me/919876543210?text=")) throw new Error(href);
  await shot("05-notify");
});

await step("Settings: a second helper is saved", async () => {
  await tab("Settings");
  const helpers = p.getByLabel("Helpers");
  await helpers.fill("2");
  await p.getByRole("button", { name: "Save shop settings" }).click();
  await p.getByText("✓ Saved").waitFor();
  await shot("07-settings");
});

await step("Languages: Telugu and Hindi render the Today screen", async () => {
  for (const [name, word] of [["తెలుగు", "ఈరోజు కుట్టాల్సినవి"], ["हिंदी", "आज सिलना है"]]) {
    await p.getByRole("button", { name }).click();
    await p.locator("nav button").first().click();
    await p.getByText(word).waitFor();
    await p.locator("nav button").last().click();
  }
  await p.getByRole("button", { name: "English" }).click();
});

await step("WhatsApp Share: service worker hands a voice note to the app", async () => {
  await p.evaluate(async () => navigator.serviceWorker.ready);
  await p.reload();
  await p.evaluate(async () => navigator.serviceWorker.ready);
  await p.evaluate(async () => {
    const fd = new FormData();
    fd.append("media", new File([new Uint8Array([79, 103, 103, 83])], "PTT-20261218-WA0001.opus", { type: "audio/ogg" }));
    await fetch("/share-target", { method: "POST", body: fd });
  });
  await p.goto(`${APP}/?shared=1`);
  await p.getByText("Listening to the voice note").waitFor({ timeout: 10000 });
  await p.getByText(/Not by|Yes, you can/).waitFor({ timeout: 20000 });
  await shot("08-shared");
});

await step("no JavaScript errors", async () => {
  if (errors.length) throw new Error(errors.join(" | "));
});

await browser.close();
console.log(failures ? `\n${failures} check(s) failed` : "\nAll checks passed");
process.exit(failures ? 1 : 0);
