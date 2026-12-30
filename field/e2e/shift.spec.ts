import { expect, type Page, test } from "@playwright/test";
import { appIsKept, signIn } from "./steps.ts";

const ENCOUNTERS = 38;

async function record(page: Page, number: number): Promise<void> {
  await page.getByText(number % 2 ? "Harbor" : "Old Rail Yard").tap();
  await page.getByRole("button", { name: /^Socks/ }).tap();
  if (number % 3 === 0) {
    await page.getByText("Someone known").tap();
    await page.getByLabel("Name or nickname").fill(`Friend ${number}`);
  }
  await page.getByRole("button", { name: "Save" }).tap();
  await expect(page.getByRole("status")).toContainText(`${number} waiting`);
}

test("E02: a whole shift without a connection, and a sync that fails halfway", async ({
  page,
  context,
}) => {
  await signIn(page);
  await page.goto("/shifts/");
  await page.getByRole("link", { name: /Night Outreach/ }).first().click();
  const shift = page.url();
  const before = await page.locator("tbody a").count();

  await page.goto("/field/");
  await appIsKept(page);
  await context.setOffline(true);
  for (let number = 1; number <= ENCOUNTERS; number++) await record(page, number);
  await page.reload();
  await expect(page.getByRole("status")).toContainText(`${ENCOUNTERS} waiting`);

  // The server saves everything, but its answer is lost on the way.
  let deliveries = 0;
  await context.route("**/api/sync", async (route) => {
    deliveries += 1;
    if (deliveries > 1) return route.continue();
    await route.fetch();
    return route.abort("connectionreset");
  });
  await context.setOffline(false);
  await expect.poll(() => deliveries).toBe(1);
  await expect(page.getByRole("status")).toContainText(`${ENCOUNTERS} waiting`);

  await page.getByRole("button", { name: "Send now" }).tap();
  await expect(page.getByRole("status")).toContainText("Everything was sent");
  expect(deliveries).toBe(2);

  await page.goto(shift);
  await expect(page.locator("tbody a")).toHaveCount(before + ENCOUNTERS);
});

test("two people sharing a phone send only their own records", async ({ page, context }) => {
  await signIn(page);
  await appIsKept(page);
  await context.setOffline(true);
  await record(page, 1);
  await context.clearCookies();
  await context.setOffline(false);

  await signIn(page, "theo");
  await expect(page.getByText("records of another person")).toBeVisible();
  await expect(page.getByRole("status")).toContainText("1 waiting");

  await context.clearCookies();
  await signIn(page, "rosa");
  await expect(page.getByRole("status")).toContainText("Everything was sent");
});
