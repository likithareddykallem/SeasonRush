// Screenshots for the README, on fresh demo data (restart `dev_server.py --fake` first).
//   NODE_PATH=$(npm root -g) node e2e/docs_shots.mjs   ->  ../docs/screens/*.png
import { mkdirSync } from "node:fs";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const require = createRequire(import.meta.url);
const { chromium, devices } = require("playwright");
const APP = process.env.APP_URL || "http://localhost:4173";
const OUT = fileURLToPath(new URL("../../docs/screens/", import.meta.url));
mkdirSync(OUT, { recursive: true });

const browser = await chromium.launch();
const ctx = await browser.newContext({ ...devices["Pixel 7"], deviceScaleFactor: 2 });
await ctx.addInitScript(() => localStorage.getItem("sr.lang") || localStorage.setItem("sr.lang", "en"));
const p = await ctx.newPage();
const shot = (n) => p.screenshot({ path: `${OUT}${n}.png` });
const tab = (name) => p.locator("nav button", { hasText: name }).click();

await p.goto(APP);
await tab("New order");
await p.getByText("Type or paste message").click();
await p.locator("textarea").fill("Sneha, designer blouse, 22nd");
await p.getByText("Read this order").click();
await p.getByText("Not by").waitFor({ timeout: 20000 });
await shot("1-not-by-22");
await p.getByRole("button", { name: /Offer/ }).click();
await p.getByText(/Yes, you can deliver/).waitFor();
await shot("2-offer-25");
await tab("Calendar");
await p.getByRole("button", { name: /22 Dec/ }).click();
await p.getByText(/Nothing more fits|You can still promise/i).waitFor();
await shot("3-pulse");
await tab("Today");
await p.getByRole("button", { name: /Make today's plan/ }).click();
await p.getByText(/శుభోదయం|Good morning/).waitFor({ timeout: 15000 });
await shot("4-today");
await tab("Orders");
await p.getByText("Zoya").first().click();
await p.getByRole("button", { name: /Trial msg/ }).click();
await p.locator("textarea").waitFor();
await p.getByText("Open in WhatsApp").scrollIntoViewIfNeeded();
await shot("5-notify-hindi");
await browser.close();
console.log("wrote", OUT);
