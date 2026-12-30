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

  await page.reload();
  await expect(page.getByRole("status"), "the queue is intact").toContainText("1 waiting");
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

test("F03: the storage of the phone has nothing readable", async ({ page, context }) => {
  await signIn(page);
  await context.setOffline(true);
  await page.getByText("Harbor").tap();
  await page.getByText("Someone known").tap();
  await page.getByLabel("Name or nickname").fill("Captain Finch");
  await page.getByText("Referral, note, follow-up").tap();
  await page.getByLabel("Note").fill("Sleeps behind the bakery");
  await page.getByRole("button", { name: "Save" }).tap();
  await expect(page.getByRole("status")).toContainText("1 waiting");

  const stored = await page.evaluate(async () => {
    const database = await new Promise<IDBDatabase>((resolve) => {
      const request = indexedDB.open("lantern");
      request.onsuccess = () => resolve(request.result);
    });
    const read = (name: string) =>
      new Promise<unknown[]>((resolve) => {
        const request = database.transaction(name).objectStore(name).getAll();
        request.onsuccess = () => resolve(request.result);
      });
    const stores = await Promise.all([...database.objectStoreNames].map(read));
    return { queue: await read("queue"), text: JSON.stringify([stores, { ...localStorage }]) };
  });
  expect(stored.queue).toHaveLength(1);
  expect(Object.keys(stored.queue[0] as object).sort()).toEqual(
    ["content", "id", "iv", "owner", "wrappedKey"],
  );
  expect(stored.text).not.toMatch(/Captain|Finch|bakery/);
  expect(await page.locator("form").innerText()).not.toMatch(/Captain|bakery/);
});
