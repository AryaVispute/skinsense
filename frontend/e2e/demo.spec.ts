/**
 * Watchable walkthrough of the whole site, from a fresh browser (no saved theme, no
 * session), typing real values. Run with `npm run demo` (headed, slowMo 600 ms).
 * Screenshots: test-results/demo/<viewport>-<nn>-<step>.png. Video: test-results/demo-artifacts.
 * Fails if the browser logs an error, a request fails or the API answers 4xx/5xx.
 */
import { expect, test, type Page } from "@playwright/test"
import fs from "node:fs"

const SHOTS = "test-results/demo"
fs.mkdirSync(SHOTS, { recursive: true })

function watch(page: Page) {
  const problems: string[] = []
  page.on("console", (m) => {
    if (m.type() === "error") problems.push(`console.error: ${m.text()}`)
  })
  page.on("pageerror", (e) => problems.push(`pageerror: ${e.message}`))
  page.on("requestfailed", (r) => problems.push(`request failed: ${r.method()} ${r.url()} (${r.failure()?.errorText})`))
  page.on("response", (r) => {
    if (r.status() >= 400) problems.push(`HTTP ${r.status()}: ${r.url()}`)
  })
  return problems
}

function shooter(page: Page, prefix: string) {
  let n = 0
  return async (step: string, fullPage = false) => {
    n += 1
    const file = `${SHOTS}/${prefix}-${String(n).padStart(2, "0")}-${step}.png`
    await page.screenshot({ path: file, fullPage })
  }
}

/** Scroll down the page in steps so each section comes into view (and its animations run). */
async function scrollThrough(page: Page, stepPx = 500, pauseMs = 450) {
  const height = await page.evaluate(() => document.documentElement.scrollHeight)
  for (let y = 0; y < height; y += stepPx) {
    await page.mouse.wheel(0, stepPx)
    await page.waitForTimeout(pauseMs)
  }
}

async function toTop(page: Page) {
  await page.evaluate(() => window.scrollTo({ top: 0 }))
}

test("desktop walkthrough", async ({ page }) => {
  const problems = watch(page)
  const shot = shooter(page, "desktop")

  await test.step("a) intro loader, then the landing page", async () => {
    await page.goto("/")
    await expect(page.getByTestId("intro-loader")).toBeVisible()
    await shot("intro-loader")
    await expect(page.getByTestId("intro-loader")).toBeHidden({ timeout: 4000 })
    await expect(page.locator("html")).toHaveClass(/dark/) // dark is the default
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible()
    await page.waitForTimeout(1500) // let the heading reveal finish
    await shot("landing-hero")
    await page.mouse.move(400, 750) // light up the holo mosaic card
    await scrollThrough(page)
    await shot("landing-bottom")
    await toTop(page)
  })

  await test.step("b) light theme, then back to dark", async () => {
    await page.getByTestId("theme-toggle").click()
    await expect(page.locator("html")).not.toHaveClass(/dark/)
    await page.waitForTimeout(800)
    await shot("landing-light")
    await page.getByTestId("theme-toggle").click()
    await expect(page.locator("html")).toHaveClass(/dark/)
    expect(await page.evaluate(() => localStorage.getItem("skinsense:theme"))).toBe("dark")
  })

  await test.step("c) Cmd/Ctrl+K search for retinol", async () => {
    await page.keyboard.press("ControlOrMeta+k")
    const box = page.getByPlaceholder("Search by brand or product name")
    await box.pressSequentially("retinol", { delay: 140 })
    const option = page.getByRole("option").filter({ hasNotText: /See all/ }).first()
    await expect(option).toBeVisible()
    await shot("search-retinol")
    await option.click()
    await expect(page).toHaveURL(/\/products\/P\d+/)
  })

  await test.step("d) every product tab, Similar for oily skin", async () => {
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible()
    for (const tab of ["Overview", "Ingredients", "Reviews insight", "Similar", "Dupes"]) {
      await page.getByRole("tab", { name: tab }).click()
      await expect(page).toHaveURL(tab === "Overview" ? /\/products\/P\d+/ : new RegExp(`tab=${tab.split(" ")[0].toLowerCase()}`))
      await page.waitForTimeout(500)
      if (tab === "Similar") {
        await page.getByRole("radio", { name: "Oily" }).click()
        await expect(page.getByRole("radio", { name: "Oily" })).toHaveAttribute("aria-checked", "true")
        await expect(page.getByText("Ingredient similarity").first()).toBeVisible()
      }
      await shot(`product-${tab.toLowerCase().replace(/ /g, "-")}`)
    }
  })

  await test.step("e) Explore filters, open a product, save it", async () => {
    await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Explore" }).click()
    const filters = page.getByRole("complementary", { name: "Filters" })
    await filters.getByLabel("Category").selectOption("Moisturizers")
    await expect(page).toHaveURL(/category=Moisturizers/)
    // price: the upper thumb from $425 down to $40 (PageDown = 10 steps of $5)
    const upper = filters.getByRole("slider").nth(1)
    await upper.focus()
    for (let i = 0; i < 7; i++) await upper.press("PageDown")
    for (let i = 0; i < 7; i++) await upper.press("ArrowLeft")
    await expect(page).toHaveURL(/max=40\b/)
    await filters.getByRole("checkbox", { name: /^Fragrance free/ }).click()
    await expect(page).toHaveURL(/highlight=fragrance_free/)
    await page.getByLabel("Sort").selectOption("sentiment")
    await expect(page).toHaveURL(/sort=sentiment/)
    // all four filters together (each change must keep the earlier ones)
    await expect(page).toHaveURL(/category=Moisturizers/)
    await expect(page).toHaveURL(/max=40\b/)
    await expect(page).toHaveURL(/highlight=fragrance_free/)
    await expect(filters.getByRole("checkbox", { name: /^Fragrance free/ })).toBeChecked()
    await expect(page.getByLabel("Sort")).toHaveValue("sentiment")
    await expect(page.locator("article").first()).toBeVisible()
    await shot("explore-filtered")
    const first = page.locator("article h3 a").first()
    const name = (await first.innerText()).trim()
    await first.click()
    await expect(page.getByRole("heading", { level: 1 })).toContainText(name.slice(0, 15))
    await page.evaluate(() => localStorage.removeItem("skinsense:saved"))
    await page.getByRole("button", { name: /^Save / }).first().click()
    await expect(page.getByRole("button", { name: /^Remove .* from saved/ }).first()).toBeVisible()
    await page.getByRole("link", { name: /Saved products \(1\)/ }).click()
    await expect(page).toHaveURL(/\/saved/)
    await expect(page.locator("article")).toHaveCount(1)
    await shot("saved")
  })

  await test.step("f) Find my match quiz", async () => {
    await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Find my match" }).click()
    await page.getByRole("radio", { name: /^Oily skin/ }).click()
    await page.getByRole("button", { name: "Continue" }).click()
    await page.getByRole("button", { name: /^acne/i }).click()
    await page.getByRole("button", { name: /^oiliness/i }).click()
    await shot("quiz-concerns")
    await page.getByRole("button", { name: "Continue" }).click()
    await page.getByRole("button", { name: "Treatments", exact: true }).click()
    await expect(page).toHaveURL(/category=Treatments/)
    const budget = page.getByRole("slider")
    await budget.focus()
    await budget.press("Home") // $10
    for (let i = 0; i < 5; i++) await budget.press("ArrowRight") // +$5 each = $35
    await expect(page.getByText("up to $35")).toBeVisible()
    await expect(page).toHaveURL(/category=Treatments.*max=35/)
    await shot("quiz-budget")
    await page.getByRole("button", { name: "Continue" }).click()
    await page.getByRole("button", { name: /^fragrance fragrance/i }).click()
    await page.getByRole("button", { name: "See my matches" }).click()
    await expect(page.getByRole("heading", { name: "Your matches" })).toBeVisible()
    await expect(page.getByText("Why this").first()).toBeVisible()
    const url = page.url()
    for (const part of ["skin=oily", "concerns=acne", "oiliness", "category=Treatments", "max=35", "avoid=fragrance"]) {
      expect(url).toContain(part)
    }
    await shot("quiz-results")
    await scrollThrough(page, 600, 350)
    await toTop(page)
  })

  await test.step("g) Ingredient checker: example, then a custom list", async () => {
    await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Ingredient checker" }).click()
    await page.getByRole("button", { name: "Retinol night serum" }).click()
    await expect(page.getByRole("heading", { name: "Key actives" })).toBeVisible()
    await shot("checker-example")
    const box = page.locator("#ingredients")
    await box.fill("")
    await box.pressSequentially("Water, Niacinamide, Zinc PCA, Glycerin, Salicylic Acid, Fragrance", { delay: 35 })
    await page.getByRole("button", { name: "Check ingredients" }).click()
    const results = page.getByRole("region", { name: "Results" })
    await expect(results.getByText("niacinamide", { exact: true }).first()).toBeVisible()
    await expect(results.getByText("salicylic acid", { exact: true }).first()).toBeVisible()
    await expect(results.getByText(/fragrance/i).first()).toBeVisible()
    await shot("checker-custom", true)
  })

  await test.step("h) Product map: hover, filter a group, open a product", async () => {
    await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Product map" }).click()
    await page.waitForSelector(".recharts-scatter-symbol")
    const symbols = page.locator(".recharts-scatter .recharts-scatter-symbol")
    const count = await symbols.count()
    for (const f of [0.15, 0.45, 0.8]) {
      await symbols.nth(Math.floor(count * f)).hover({ force: true })
      await page.waitForTimeout(400)
    }
    await shot("map-hover")
    await page.getByRole("button", { name: /BHA Acne & Pore Care/ }).click()
    await expect(page).toHaveURL(/cluster=\d/)
    await page.waitForTimeout(600)
    await shot("map-filtered")
    await symbols.last().click({ force: true })
    await expect(page).toHaveURL(/\/products\/P\d+/)
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible()
  })

  await test.step("i) Insights and How it works", async () => {
    await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Insights" }).click()
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible()
    await shot("insights")
    await scrollThrough(page)
    await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "How it works" }).click()
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible()
    await shot("how-it-works")
    await scrollThrough(page)
  })

  expect(problems, problems.join("\n")).toEqual([])
})

test.describe("mobile @mobile", () => {
  // viewport and video size come from the "mobile" project in playwright.config.ts
  test("j) mobile walkthrough", async ({ page }) => {
    const problems = watch(page)
    const shot = shooter(page, "mobile")
    await page.goto("/")
    await page.getByTestId("intro-loader").click() // skip the intro by clicking
    await expect(page.getByTestId("intro-loader")).toBeHidden()
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible()
    await shot("landing")
    await scrollThrough(page, 600, 350)
    await toTop(page)

    for (const [label, path] of [["Explore", "/products"], ["Find my match", "/recommend"], ["Product map", "/map"]] as const) {
      await page.getByRole("button", { name: "Open menu" }).click()
      const menu = page.getByRole("navigation", { name: "Mobile" })
      await expect(menu).toBeVisible()
      if (label === "Explore") await shot("menu-open")
      await menu.getByRole("link", { name: label }).click()
      await expect(page).toHaveURL(new RegExp(path))
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible()
      await page.waitForTimeout(600)
      await shot(path.slice(1))
    }

    await page.getByRole("button", { name: "Search products" }).click()
    await page.getByPlaceholder("Search by brand or product name").pressSequentially("vitamin c", { delay: 120 })
    await page.getByRole("option").filter({ hasNotText: /See all/ }).first().click()
    await expect(page).toHaveURL(/\/products\/P\d+/)
    await page.getByRole("tab", { name: "Dupes" }).click()
    await shot("product-dupes")

    expect(problems, problems.join("\n")).toEqual([])
  })
})
