import { test, expect } from "@playwright/test"

test("homepage loads with correct title and content", async ({ page }) => {
  await page.goto("/")
  await expect(page).toHaveTitle("Aegis Baltic Analysis")
  await expect(page.locator("h1")).toHaveText("Aegis Baltic Analysis")
  await expect(page.locator("p")).toHaveText(
    "Data science and intelligence application - Next.js App Router frontend",
  )
})
