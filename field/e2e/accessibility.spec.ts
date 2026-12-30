import { AxeBuilder } from "@axe-core/playwright";
import { expect, type Page, test } from "@playwright/test";
import { createHmac } from "node:crypto";
import { appIsKept, PASSWORD } from "./steps.ts";

test.use({ baseURL: "http://localhost:8766" });

const RULES = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];
const WIDE = { width: 1280, height: 800 };
const PHONE = { width: 390, height: 844 };

/** The screens that each role reaches by following links from the first page. */
const SCREENS: Record<string, string[]> = {
  rosa: ["/clients/", "/clients/#/", "/dashboard/", "/encounters/#/", "/reports/", "/shifts/"],
  ines: ["/cases/#/", "/clients/named/", "/clients/new/", "/my-day/", "/notes/#/", "/targets/"],
  paul: [
    "/access-log/",
    "/cases/",
    "/clients/duplicates/",
    "/clients/duplicates/#/",
    "/clients/without-consent/",
    "/clients/without-consent/#/",
    "/encounters/#/correct/",
    "/imports/",
    "/imports/#/",
    "/measures/new/",
    "/phones/",
    "/records-to-review/",
    "/records-to-review/#/",
    "/reports/frozen/",
    "/reports/frozen/#/",
    "/targets/new/",
  ],
  helen: ["/dashboard/", "/reports/"],
  sam: ["/administration/", "/administration/areas/", "/administration/users/#/"],
};

async function check(page: Page, where: string): Promise<void> {
  const { violations } = await new AxeBuilder({ page }).withTags(RULES).analyze();
  const found = violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.html).join(" | ")}`);
  expect.soft(found, where).toEqual([]);
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect.soft(overflow, `${where} scrolls sideways`).toBeLessThanOrEqual(0);
  if (process.env["SCREENSHOTS"]) {
    const name = where.replaceAll(/[^a-z0-9#]+/gi, "-").replaceAll("#", "id");
    await page.screenshot({ path: `${process.env["SCREENSHOTS"]}/${name}.png`, fullPage: true });
  }
}

/** The same code that an authenticator app shows. */
function codeFor(key: string): string {
  const letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
  const bits = [...key].map((c) => letters.indexOf(c).toString(2).padStart(5, "0")).join("");
  const bytes = bits.match(/.{8}/g)?.map((byte) => Number.parseInt(byte, 2)) ?? [];
  const step = Buffer.alloc(8);
  step.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 30_000)));
  const digest = createHmac("sha1", Buffer.from(bytes)).update(step).digest();
  const start = digest.readUInt8(19) & 15;
  const number = (digest.readUInt32BE(start) & 0x7fffffff) % 1_000_000;
  return String(number).padStart(6, "0");
}

async function enter(page: Page, username: string): Promise<void> {
  await page.goto("/sign-in/");
  await check(page, `${username} sign-in`);
  await page.getByLabel("Username").fill(username);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  if (username !== "rosa") {
    await check(page, `${username} second factor`);
    const key = await page.locator("code").innerText();
    await page.getByLabel(/code/i).fill(codeFor(key));
    await page.getByRole("button", { name: "Continue" }).click();
  }
  await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();
}

const kindOf = (path: string): string =>
  path.replaceAll(/\/([0-9]+|[0-9a-f]{8}-[0-9a-f-]{27})(?=\/)/g, "/#");

for (const [username, expected] of Object.entries(SCREENS)) {
  test(`E03: every screen that ${username} can open`, async ({ page }) => {
    test.setTimeout(120_000);
    await page.setViewportSize(WIDE);
    await enter(page, username);

    const seen = new Set<string>();
    const waiting = [new URL(page.url()).pathname, "/change-password/"];
    for (let path = waiting.shift(); path; path = waiting.shift()) {
      const kind = kindOf(path);
      if (seen.has(kind) || kind.startsWith("/field/") || kind.startsWith("/reports/export/")) {
        continue;
      }
      seen.add(kind);
      const answer = await page.goto(path, { waitUntil: "networkidle" });
      expect.soft(answer?.status(), path).toBe(200);
      await check(page, `${username} ${kind}`);
      await page.setViewportSize(PHONE);
      await check(page, `${username} ${kind} on a phone`);
      await page.setViewportSize(WIDE);
      const links = await page
        .locator("a[href]")
        .evaluateAll((all) => all.map((link) => new URL((link as HTMLAnchorElement).href).pathname));
      waiting.push(...links);
    }
    expect([...seen]).toEqual(expect.arrayContaining(expected));
  });
}

test("E03: a report with its figures", async ({ page }) => {
  await enter(page, "rosa");
  await page.goto("/reports/?kind=encounters&group_1=area&group_2=service&period=this_year");
  await expect(page.getByRole("heading", { name: "Export" })).toBeVisible();
  await check(page, "report with figures");
});

test("E03: the field app", async ({ page }) => {
  await page.goto("/field/");
  await expect(page.getByRole("link", { name: "Sign in" })).toBeVisible();
  await check(page, "field signed out");
  await enter(page, "rosa");
  await page.goto("/field/");
  await appIsKept(page);
  await page.getByText("Referral, note, follow-up").tap();
  await page.getByText("Known", { exact: false }).first().tap();
  await check(page, "field form");
  await page.getByRole("button", { name: "Save" }).tap();
  await check(page, "field form with a problem");
  await page.getByText("Harbor").tap();
  await page.getByRole("button", { name: "Save" }).tap();
  await expect(page.getByRole("status")).toContainText("Everything was sent");
  await check(page, "field after saving");
});
