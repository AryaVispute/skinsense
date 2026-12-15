# SkinSense frontend

React 19 + TypeScript + Vite, Tailwind v4 + shadcn/ui, React Router, TanStack Query, Recharts, motion.
Talks to the FastAPI backend in `../backend` through a client typed from its OpenAPI schema.

## Run

```bash
# 1. backend (from the repo root; artifacts must be built first: python ml/build_all.py)
cd backend && ../.venv/bin/uvicorn app.main:app --port 8000

# 2. frontend
cd frontend
npm install
npm run dev            # http://127.0.0.1:5173
```

`VITE_API_URL` sets the API base URL (default `http://127.0.0.1:8000`, see `.env.example`).
`VITE_GITHUB_URL` sets the footer's GitHub link.

## Scripts

| Command | What it does |
| --- | --- |
| `npm run dev` | Dev server on :5173 (the backend's CORS allows this port) |
| `npm run build` | Type-check (`tsc -b`) and production build into `dist/` |
| `npm run gen:api` | Regenerate `src/api/schema.d.ts` from the running backend's `/openapi.json` |
| `npm run lint` | oxlint |
| `npm run demo` | Watchable Playwright walkthrough of the whole site in a visible browser (slowMo 600 ms), with video |
| `npm run demo:headless` | The same walkthrough without a window |

`gen:api` runs openapi-typescript through `npx` with TypeScript 5, because openapi-typescript doesn't support the
TypeScript 7 compiler this app uses. Re-run it whenever the backend schemas change.

## End-to-end checks (Playwright, Python)

With the backend and `npm run dev` running:

```bash
python -m venv .venv-e2e && .venv-e2e/bin/pip install -r e2e/requirements.txt
.venv-e2e/bin/python -m playwright install chromium
.venv-e2e/bin/python e2e/flows.py              # search → product → similar → dupe, quiz, checker, map, saved
.venv-e2e/bin/python e2e/flows.py --mobile
.venv-e2e/bin/python e2e/screenshots.py shots / /products /map   # 1440px + 390px screenshots, console/network errors
```

## Watchable demo (Playwright, Node)

With the backend and `npm run dev` running, `npm run demo` opens Chromium and walks the whole site from a fresh
session, typing real values: intro loader, landing, light/dark toggle, Cmd+K search, every product tab, Explore
filters and saving, the quiz, the ingredient checker, the product map, Insights, How it works, then a 390 px run
with the mobile menu. It fails on any console error, failed request or 4xx/5xx response.
Screenshots go to `test-results/demo/`, videos to `test-results/demo-artifacts/*/video.webm`.
The first time: `npx playwright install chromium`.

## Theme and design

Dark is the default; the navbar toggle switches to light and is remembered (`localStorage`), applied before first
paint by a script in `index.html`. All colours are semantic tokens in `src/index.css` with light and dark values
(rose palette: `#CB7087`, `#EDBECA`, `#FFD6DC`, `#FFF1E4` and a rose 50–950 scale). One font: Inter.

## Structure

```
src/api/          client.ts (openapi-fetch), hooks.ts (TanStack Query), schema.d.ts (generated)
src/components/   layout/ (navbar, footer, Cmd+K search), product/ (cards), common/, ui/ (shadcn)
                  magic-bento/, masked-heading/, holo-mosaic/ (React Bits), hanging-footnote.tsx (Aceternal)
src/pages/        one file per route; every route except the landing page is lazy-loaded
src/lib/          cluster colours, formatting, saved products (localStorage)
```

## Third-party components

- MagicBento, MaskedHeading and HoloMosaic: [React Bits](https://reactbits.dev) (MIT + Commons Clause).
  MagicBento is a trimmed TypeScript port; MaskedHeading and HoloMosaic are the unmodified TS + Tailwind registry
  versions (`reactbits.dev/r/<Name>-TS-TW.json`), recoloured through props (and `RoseMosaic.tsx` for the mosaic).
  The heading's texture is generated in `marble.ts`, not a photo.
- Hanging Footnote: [Aceternal Components](https://components.aceternal.in) (MIT).
- Skin-type avatars: [persona-avatars](https://persona.aceternal.in) (MIT), used only in the quiz.
- GSAP (MaskedHeading animation): GSAP standard no-charge licence.
- Inter: SIL Open Font License, via Fontsource.
