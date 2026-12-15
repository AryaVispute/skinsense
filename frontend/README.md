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

## Structure

```
src/api/          client.ts (openapi-fetch), hooks.ts (TanStack Query), schema.d.ts (generated)
src/components/   layout/ (navbar, footer, Cmd+K search), product/ (cards), common/, ui/ (shadcn)
                  magic-bento/, masked-heading/ (React Bits), hanging-footnote.tsx (Aceternal)
src/pages/        one file per route; every route except the landing page is lazy-loaded
src/lib/          cluster colours, formatting, saved products (localStorage)
```

## Third-party components

- MagicBento and MaskedHeading: [React Bits](https://reactbits.dev) (MIT + Commons Clause). MagicBento is a
  trimmed TypeScript port; MaskedHeading is unmodified (types in `MaskedHeading.d.ts`). The heading's texture is
  generated in `marble.ts`, not a photo.
- Hanging Footnote: [Aceternal Components](https://components.aceternal.in) (MIT).
- Skin-type avatars: [persona-avatars](https://persona.aceternal.in) (MIT), used only in the quiz.
- GSAP (MaskedHeading animation): GSAP standard no-charge licence.
