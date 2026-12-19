import { test, expect } from "@playwright/test"

test("dashboard loads with map and controls", async ({ page }) => {
  await page.goto("/", { waitUntil: "domcontentloaded" })
  await expect(page.locator("text=Time:")).toBeVisible()
  await expect(page.locator('button:has-text("Risk tier: all")')).toBeVisible()
  await expect(page.locator('input[type="range"]')).toHaveCount(1)
  await expect(page.locator("text=CC BY 4.0")).toBeVisible()
})

test("time scrubber input is present", async ({ page }) => {
  await page.goto("/", { waitUntil: "domcontentloaded" })
  const timeScrubber = page.locator('input[type="range"]')
  await expect(timeScrubber).toBeVisible()
})

test("vessel dossier is hidden until a vessel is selected", async ({ page }) => {
  await page.goto("/", { waitUntil: "domcontentloaded" })
  await expect(page.locator("text=Vessel Intelligence")).toHaveCount(0)
})
