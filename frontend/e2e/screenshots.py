"""Screenshot pages at desktop (1440) and mobile (390) widths and report console
errors / failed requests.

Usage: python e2e/screenshots.py OUT_DIR path [path ...]
Needs the backend on :8000 and `npm run dev` on :5173 (or BASE_URL).
"""
import os
import sys

from playwright.sync_api import sync_playwright

BASE = os.environ.get("BASE_URL", "http://127.0.0.1:5173")
VIEWPORTS = {"desktop": {"width": 1440, "height": 900}, "mobile": {"width": 390, "height": 844}}


def main(out: str, paths: list[str]) -> int:
    os.makedirs(out, exist_ok=True)
    problems = 0
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        for vp_name, vp in VIEWPORTS.items():
            ctx = browser.new_context(viewport=vp, device_scale_factor=2 if vp_name == "mobile" else 1)
            page = ctx.new_page()
            errors: list[str] = []
            page.on("console", lambda m: errors.append(f"console.{m.type}: {m.text}") if m.type in ("error", "warning") else None)
            page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
            page.on("requestfailed", lambda r: errors.append(f"requestfailed: {r.url} {r.failure}"))
            page.on("response", lambda r: errors.append(f"http {r.status}: {r.url}") if r.status >= 400 else None)
            for path in paths:
                errors.clear()
                page.goto(BASE + path)
                page.wait_for_load_state("networkidle")
                page.wait_for_timeout(600)
                name = (path.strip("/").replace("/", "_").replace("?", "_") or "home")
                page.screenshot(path=f"{out}/{name}-{vp_name}.png", full_page=True)
                status = "ok" if not errors else f"{len(errors)} issue(s)"
                print(f"{vp_name:8s} {path:40s} {status}")
                for e in errors:
                    print("    ", e[:300])
                problems += len(errors)
            ctx.close()
        browser.close()
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2:]))
