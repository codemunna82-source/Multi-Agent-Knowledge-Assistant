import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";

const OTP_FILE = process.env.CIVIC_E2E_OTP_FILE ?? "/tmp/civic-e2e-otp.json";

async function codeFor(phone10: string): Promise<string> {
  for (let i = 0; i < 40; i++) {
    const codes = JSON.parse(readFileSync(OTP_FILE, "utf8")) as Record<string, string>;
    const hit = Object.entries(codes).find(([p]) => p.endsWith(phone10));
    if (hit) return hit[1];
    await new Promise((r) => setTimeout(r, 250));
  }
  throw new Error("no code arrived");
}

test("a citizen signs up, posts, downloads their data and erases their account", async ({ page }) => {
  const phone = `9${String(Date.now()).slice(-9)}`;
  const username = `e2e${String(Date.now()).slice(-8)}`;
  const words = `Street light broken near the market ${username}`;

  // Sign in with a phone number and a one-time code
  await page.goto("/login");
  await page.fill("#phone", phone);
  await page.getByRole("button", { name: /send/i }).click();
  await page.fill("#code", await codeFor(phone));
  await page.getByRole("button", { name: "Sign in" }).click();

  // New account: profile, consent, a home place
  await expect(page).toHaveURL(/onboarding/);
  await page.fill("#name", "E2E Citizen");
  await page.fill("#username", username);
  await page.getByRole("combobox").first().selectOption({ label: "Jharkhand (झारखंड)" });
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Finish" }).click();
  await expect(page).toHaveURL(/my-location/);

  // Post something and find it in the public feed
  await page.goto("/");
  await page.getByPlaceholder("What is happening in your area?").fill(words);
  await page.getByRole("button", { name: "Post", exact: true }).click();
  await page.goto("/explore");
  await expect(page.getByText(words)).toBeVisible();

  // Privacy: download a copy, then erase
  await page.goto("/profile");
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download my data" }).click();
  expect((await download).suggestedFilename()).toMatch(/\.json$/);

  await page.getByRole("button", { name: "Delete my account" }).click();
  await page.fill("#del-confirm", "DELETE");
  await page.getByRole("button", { name: "Erase my account now" }).click();
  await expect(page).toHaveURL(/\/$/);

  // The post is gone for everyone, and the old session no longer works
  await page.goto("/explore");
  await expect(page.getByText(words)).toHaveCount(0);
  await page.goto("/profile");
  await expect(page).toHaveURL(/login/);
});
