import { expect, type Page } from "@playwright/test";

export const PASSWORD = "a warm cup of tea";

export async function signIn(page: Page, username = "rosa"): Promise<void> {
  await page.goto("/field/");
  await page.getByRole("link", { name: "Sign in" }).click();
  await page.getByLabel("Username").fill(username);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("button", { name: "Save" })).toBeVisible();
}

/** Waits until the phone has its own copy of the app. */
export async function appIsKept(page: Page): Promise<void> {
  await page.evaluate(async () => {
    await navigator.serviceWorker.ready;
  });
  await expect
    .poll(() => page.evaluate(() => navigator.serviceWorker.controller !== null))
    .toBe(true);
}
