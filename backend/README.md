# SkinSense API

FastAPI app that serves SkinSense's precomputed ML artifacts: ingredient similarity,
review sentiment, product clusters and the ratings model. Nothing is trained at runtime;
everything is loaded into memory once at startup (~2 s, ~1.2 MB of files).

## Run

```bash
# from the repo root, once: build the artifacts (see CLAUDE.md)
source .venv/bin/activate
python ml/build_all.py

cd backend
uvicorn app.main:app --reload          # http://127.0.0.1:8000/docs
```

Settings (environment variables):

| variable | default | meaning |
|---|---|---|
| `SKINSENSE_DATA_DIR` | `backend/artifacts` | folder with the runtime artifacts (committed; refreshed by `python ml/build_all.py`) |
| `FRONTEND_URL` | (none) | production frontend origin(s) for CORS, comma-separated, no trailing slash (`SKINSENSE_FRONTEND_URL` also works). `http://localhost:5173` (Vite) is always allowed. |
| `PORT` | `8000` (image) | port the Docker image listens on; Render sets it |

Tests (from the repo root): `pytest backend/tests`. Response times:
`pytest backend/tests/test_api_timing.py -s`.

## Endpoints

| method | path | what |
|---|---|---|
| GET | `/health` | status + artifact build date |
| GET | `/meta` | filter values: categories, brands, price range, skin types, concerns, highlights, avoid groups, clusters |
| GET | `/products` | search (`q`), filters (`category`, `brand`, `min_price`, `max_price`, `cluster_id`, `highlight`), `sort` (rating, sentiment, price, popularity), `page`, `limit` |
| GET | `/products/{id}` | detail: ingredients with key actives and irritants marked, highlights, review stats, sentiment per skin type, pros/cons, cluster, map x/y |
| GET | `/products/{id}/similar` | ingredient-similar products (`k`, `same_category`, `max_price`, `skin_type`, `max_per_brand`) |
| GET | `/products/{id}/dupes` | cheaper alternatives with % savings (per mL when sizes are known) |
| POST | `/recommend` | personalized ranking with reasons (see below) |
| POST | `/analyze-ingredients` | parse a pasted ingredient list, flag it, find similar products |
| GET | `/clusters` | the 10 product clusters with stats |
| GET | `/clusters/map` | x/y, cluster and price of every product (one big scatter) |
| GET | `/clusters/{id}` | cluster detail, top products and its map points |
| GET | `/insights` | ratings model metrics, feature importance, findings |

Interactive docs with examples: `/docs`. Errors: 404 for unknown product/cluster ids,
422 for invalid input; both bodies have `detail` and a one-line `message`.
Every response carries an `X-Process-Time-Ms` header.

Only the 1,910 *recommendable* products (not sets, have ingredients, not tools) are served.

## How `/recommend` scores

1. **Hard filters**: `category`, `max_price`, `avoid_ingredients`. A product with *any*
   matching ingredient is never returned. Avoid terms are either ingredient names (whole-word
   match: `lanolin` also excludes `lanolin alcohol`) or groups: `fragrance`, `essential oils`,
   `alcohol` (drying alcohols only; fatty alcohols like cetyl alcohol are moisturizing),
   `fragrance allergens`, `parabens`, `sulfates`, `silicones`, `mineral oil`. The response says
   how each term was interpreted.
2. **Concern match** (0-1). Each concern maps to active-ingredient classes and Sephora
   highlights with a weight (acne: BHA 1.0, benzoyl peroxide 1.0, azelaic acid 0.7,
   niacinamide 0.6, "For acne" tag 0.7...). Evidence combines as a *noisy OR*,
   `1 − ∏(1 − w)`, so more evidence helps with diminishing returns. Sensitivity subtracts
   penalties for fragrance (0.5), drying alcohol (0.4), essential oils (0.3) and, lightly,
   strong actives (retinoids 0.2, acids 0.1-0.15). Averaged over the requested concerns.
   Products matching none of them are dropped.
3. **Sentiment** (0-1). Review sentiment from people with the user's skin type when the
   product has ≥ 10 of them, else all reviews. Shrunk toward neutral when based on few
   reviews: `0.5 + (s01 − 0.5) · n / (n + 20)`.
4. **Rating** (0-1). Percentile of the Bayesian rating `(n·avg + 50·mean) / (n + 50)`:
   more reviews = more trust in the stars.
5. `score = 0.5 · concern + 0.3 · sentiment + 0.2 · rating`
   (without concerns: `0.6 · sentiment + 0.4 · rating`), then one size per product and at
   most `max_per_brand` (default 2) per brand.

Every result has `reasons` ("Contains salicylic acid, a BHA exfoliant (targets acne)",
"88% positive among oily-skin reviewers (16 reviews scored)", "Rated 4.8★ from 165 reviews")
and `warnings` (irritants, when sensitivity is a concern).

## Docker

Build from the repo root; the root `.dockerignore` lets in only the API code, four `ml`
modules and `backend/artifacts/`. Multi-stage build on `python:3.12-slim` (~700 MB), runs as a
non-root user, listens on `$PORT`, with a `/health` HEALTHCHECK:

```bash
docker build -f backend/Dockerfile -t skinsense-api .
docker run -p 8000:8000 -e FRONTEND_URL=https://your-frontend.vercel.app skinsense-api
```

Deployed on Render from `render.yaml` (free Docker web service, health check `/health`).

## Layout

```
app/main.py            app, lifespan (loads artifacts once), CORS, timing header, error handlers
app/config.py          settings from env vars
app/schemas.py         Pydantic request/response models
app/deps.py            store dependency, 404/422 helpers
app/routers/           products, recommend (+ analyze), clusters, system (health, meta, insights)
app/services/store.py  loads artifacts, precomputes concern matches, Bayesian ratings
app/services/ingredients.py  active classes, concerns, irritant flags, avoid rules, paste parser
app/services/catalog.py      search, detail, similar, dupes, clusters, meta
app/services/recommender.py  /recommend scoring
app/services/analyzer.py     /analyze-ingredients
tests/                 TestClient tests for every endpoint + timing
```
