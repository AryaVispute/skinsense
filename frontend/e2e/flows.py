"""End-to-end checks of the main user flows (Playwright, Python).

Needs the backend on :8000 and the frontend on :5173 (or BASE_URL).
Usage: python e2e/flows.py [--mobile]
Exits non-zero if a flow fails or the browser logs errors / failed requests.
"""
import os
import re
import sys

from playwright.sync_api import Page, expect, sync_playwright

BASE = os.environ.get("BASE_URL", "http://127.0.0.1:5173")
MOBILE = "--mobile" in sys.argv


def flow_search_to_dupe(page: Page):
    page.goto(BASE + "/")
    if MOBILE:
        page.get_by_role("button", name="Search products").click()
    else:
        page.keyboard.press("Control+k")
    page.get_by_placeholder("Search by brand or product name").fill("josie maran argan")
    page.get_by_role("option").filter(has_text="Argan Oil").first.click()
    expect(page.get_by_role("heading", level=1)).to_contain_text("Argan")
    page.get_by_role("tab", name="Similar").click()
    expect(page.get_by_text("Ingredient similarity").first).to_be_visible()
    page.get_by_role("radio", name="Dry").click()
    expect(page).to_have_url(re.compile(r"tab=similar"))
    page.get_by_role("tab", name="Dupes").click()
    expect(page.get_by_text(re.compile(r"cheaper (per mL|on price)")).first).to_be_visible()
    first = page.locator("article h3 a").first
    name = first.inner_text()
    first.click()
    expect(page.get_by_role("heading", level=1)).to_contain_text(name[:20])


def flow_quiz(page: Page):
    page.goto(BASE + "/recommend")
    page.get_by_role("radio", name=re.compile(r"^Oily skin")).click()
    page.get_by_role("button", name="Continue").click()
    page.get_by_role("button", name=re.compile("^acne", re.I)).click()
    page.get_by_role("button", name="Continue").click()
    page.get_by_role("button", name="Moisturizers").click()
    page.get_by_role("button", name="Continue").click()
    page.get_by_role("button", name=re.compile("^fragrance fragrance", re.I)).click()
    page.get_by_role("button", name="See my matches").click()
    expect(page.get_by_role("heading", name="Your matches")).to_be_visible()
    expect(page.get_by_text("Why this").first).to_be_visible()
    assert "skin=oily" in page.url and "concerns=acne" in page.url and "avoid=fragrance" in page.url, page.url
    # shareable: reloading the URL gives the same results page
    page.reload()
    expect(page.get_by_role("heading", name="Your matches")).to_be_visible()
    expect(page.get_by_text("Why this").first).to_be_visible()
    assert page.locator("ol li article").count() >= 1


def flow_checker(page: Page):
    page.goto(BASE + "/analyze")
    page.get_by_role("button", name="Retinol night serum").click()
    expect(page.get_by_role("heading", name="Key actives")).to_be_visible()
    expect(page.get_by_text("retinol", exact=True).first).to_be_visible()
    expect(page.get_by_role("heading", name="Closest Sephora products")).to_be_visible()
    assert page.locator("article").count() >= 1


def flow_map(page: Page):
    page.goto(BASE + "/map")
    page.get_by_role("button", name=re.compile("Sunscreens & SPF")).click()
    expect(page).to_have_url(re.compile(r"cluster=\d"))
    page.wait_for_selector(".recharts-scatter-symbol")
    symbols = page.locator(".recharts-scatter .recharts-scatter-symbol")
    symbols.last.click(force=True)
    expect(page).to_have_url(re.compile(r"/products/P\d+"))
    expect(page.get_by_role("heading", level=1)).to_be_visible()


def flow_saved(page: Page):
    page.goto(BASE + "/products")
    page.evaluate("localStorage.removeItem('skinsense:saved')")
    page.reload()
    page.get_by_role("button", name=re.compile("^Save ")).first.click()
    page.goto(BASE + "/saved")
    expect(page.locator("article")).to_have_count(1)


FLOWS = [flow_search_to_dupe, flow_quiz, flow_checker, flow_map, flow_saved]


def main() -> int:
    failures = 0
    with sync_playwright() as p:
        browser = p.chromium.launch()
        vp = {"width": 390, "height": 844} if MOBILE else {"width": 1440, "height": 900}
        for flow in FLOWS:
            ctx = browser.new_context(viewport=vp)
            page = ctx.new_page()
            problems: list[str] = []
            page.on("console", lambda m: problems.append(f"console.{m.type}: {m.text}") if m.type == "error" else None)
            page.on("pageerror", lambda e: problems.append(f"pageerror: {e}"))
            page.on("requestfailed", lambda r: problems.append(f"requestfailed: {r.url}") if "/node_modules/.vite" not in r.url else None)
            try:
                flow(page)
                status = "ok" if not problems else "ok, but " + "; ".join(problems)[:300]
                failures += bool(problems)
            except Exception as e:  # noqa: BLE001
                status = f"FAILED: {(str(e) or repr(e)).splitlines()[0][:200]}"
                page.screenshot(path=f"/tmp/flow-{flow.__name__}.png")
                failures += 1
            print(f"{'mobile' if MOBILE else 'desktop'}  {flow.__name__:22s} {status}")
            ctx.close()
        browser.close()
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
