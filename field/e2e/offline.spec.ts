import { expect, test } from "@playwright/test";
import { appIsKept, signIn } from "./steps.ts";

test("F02: the app opens without a connection", async ({ page, context }) => {
  await signIn(page);
  await appIsKept(page);
  await context.setOffline(true);

  await page.reload();
  await expect(page.getByText("Harbor")).toBeVisible();
  await page.getByText("Harbor").tap();
  await page.getByRole("button", { name: "Save" }).tap();
  await expect(page.getByRole("status")).toContainText("1 waiting");
});

test("nothing that the server answered is kept with the app", async ({ page }) => {
  await signIn(page);
  await appIsKept(page);
  const kept = await page.evaluate(async () => {
    const urls: string[] = [];
    for (const name of await caches.keys()) {
      const requests = await (await caches.open(name)).keys();
      urls.push(...requests.map((request) => new URL(request.url).pathname));
    }
    return urls;
  });
  expect(kept).toContain("/field/");
  expect(kept.filter((url) => url !== "/field/" && !url.startsWith("/static/"))).toEqual([]);
});
