import { test, expect } from "@playwright/test"

test("dashboard loads with map and controls", async ({ page }) => {
  await page.goto("/")
  await expect(page.locator("canvas")).toHaveCount(1)
  await expect(page.locator('input[type="range"]')).toHaveCount(1)
})

test("time scrubber input is present", async ({ page }) => {
  await page.goto("/")
  const timeScrubber = page.locator('input[type="range"]')
  await expect(timeScrubber).toBeVisible()
})
