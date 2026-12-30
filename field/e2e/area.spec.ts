import { expect, test } from "@playwright/test";
import { signIn } from "./steps.ts";

// Inside "Old Rail Yard". The digits are easy to find if they ever leave the phone.
const position = { longitude: 10.2718281, latitude: 50.0314159 };

test.use({ geolocation: position, permissions: ["geolocation"] });

test("F08: suggests the area and never sends the position", async ({ page }) => {
  const traffic: string[] = [];
  page.on("request", (request) => {
    traffic.push(request.url(), request.postData() ?? "", JSON.stringify(request.headers()));
  });
  await signIn(page);
  await expect(page.getByLabel("Old Rail Yard")).toBeChecked();
  await expect(page.getByText("The position stays on this phone")).toBeVisible();
  await page.getByRole("button", { name: "Save" }).tap();
  await expect(page.getByRole("status")).toContainText("Everything was sent");

  expect(traffic.length).toBeGreaterThan(0);
  expect(traffic.join("\n")).not.toMatch(/2718281|0314159/);
});

test("a choice made by hand is respected", async ({ page, context }) => {
  await signIn(page);
  await expect(page.getByLabel("Old Rail Yard")).toBeChecked();
  await page.getByText("Harbor").tap();
  await context.setGeolocation(position);
  await page.getByRole("button", { name: "Save" }).tap();
  await expect(page.getByRole("status")).toContainText("Everything was sent");
  await expect(page.getByLabel("Harbor")).toBeChecked();
});
