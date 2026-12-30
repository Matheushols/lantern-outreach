import { expect, test } from "@playwright/test";
import { signIn } from "./steps.ts";

test("F01: an anonymous encounter takes at most 5 taps and asks no name", async ({ page }) => {
  await signIn(page);
  await expect(page.getByLabel("Anonymous")).toBeChecked();
  await expect(page.getByLabel("Name or nickname")).toBeHidden();

  await page.getByText("Harbor").tap();
  await page.getByRole("button", { name: /^Socks/ }).tap();
  await page.getByRole("button", { name: /^Socks/ }).tap();
  await expect(page.getByRole("button", { name: "Socks × 2", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Food" }).tap();
  await page.getByRole("button", { name: "Save" }).tap();

  await expect(page.getByRole("status")).toContainText("Everything was sent");
  await expect(page.getByLabel("Harbor"), "the area stays for the next person").toBeChecked();
  await expect(page.getByRole("button", { name: "Socks", exact: true })).toBeVisible();
});

test("the area is the only thing that must be chosen", async ({ page }) => {
  await signIn(page);
  await page.getByRole("button", { name: "Save" }).tap();
  await expect(page.getByRole("alert")).toHaveText("Choose an area.");
});

test("every button is large enough for gloves", async ({ page }) => {
  await signIn(page);
  await page.getByRole("button", { name: /^Socks/ }).tap();
  await page.getByText("Referral, note, follow-up").tap();
  const controls = page.locator("button:visible, .choice:visible, summary, select:visible");
  for (const control of await controls.all()) {
    const box = await control.boundingBox();
    expect(box?.height, await control.innerText()).toBeGreaterThanOrEqual(48);
    expect(box?.width).toBeGreaterThanOrEqual(48);
  }
});
