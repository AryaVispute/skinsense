# SkinSense

AI-powered skincare product recommender (portfolio project). Recommends Sephora skincare
products by **ingredient similarity** and **review sentiment**, groups products with
**clustering**, and explains **what drives ratings** with a gradient boosting model.

The developer is a CS student comfortable with React/TypeScript and newer to ML: briefly
explain the reasoning behind ML decisions (model choice, features, metrics) in plain terms.

## Data
Kaggle dataset `nadyinky/sephora-products-and-skincare-reviews`, downloaded to `data/raw/`:
- `product_info.csv`: one row per Sephora product (~8.5k), all categories
- `reviews_*.csv`: 5 files of reviews (~1.1M rows total), skincare products only

Cleaned outputs (`ml/clean.py`) in `data/processed/`:
- `products_clean.parquet`: 2,420 skincare products. `is_set` flags Value & Gift Sets and
  Mini Size. `is_recommendable` (1,910) = not a set, has ingredients, and not High Tech
  Tools / Wellness: the only products the recommender uses. Parsed `ingredients_list` / `ingredients_text`
  (" | "-joined, for TF-IDF) / `n_ingredients`, and `highlights_list`.
  List columns come back from parquet as numpy arrays, not Python lists.
- `reviews_clean.parquet`: ~1.09M reviews with non-empty text, de-duplicated.
- `product_review_stats.parquet`: per product review_count, avg_rating, pct_recommended,
  plus avg_rating_<skin> / review_count_<skin> for dry, oily, combination, normal.

Ingredient parsing (`parse_ingredients`) is covered by `tests/test_clean.py`; when changing
it, add a test case and re-audit the output (most common and longest tokens).
Known limitations: a few source lists lack commas (tokens merge), and slash-joined
dual names ("pineapple fruit extract/ananas sativus...") are kept as one token.

Similarity artifacts (`ml/similarity.py`) in `data/processed/similarity/`:
`vectorizer.joblib`, `tfidf_matrix.npz` (L2-normalized, rows = products),
`product_index.parquet` (row ↔ product_id + metadata) and `config.json` (weighting settings).
After changing weights, actives or the multiplier, re-run `python ml/similarity.py`. Load with
`SimilarityEngine.load()`; query with `find_similar()` / `find_dupes()`.
Design decisions (see `notebooks/02_similarity.ipynb`):
- one token per ingredient; product-level IDF, `min_df=2`; position weight
  1 for positions 1–10, then 10/position.
- Actives skip position decay (actives sit late in lists but define the product).
  `HERO_ACTIVES` (retinoids, acids, vitamin C, niacinamide, UV filters...) get weight
  `ACTIVE_MULTIPLIER` = 2.5; `SUPPORTING_ACTIVES` (hyaluronic acid, peptides, ceramides,
  centella, panthenol, squalane) get 1.0. Boosting supporting actives too made common
  ones (sodium hyaluronate, peptides) outrank the hero active. 2.5 chosen from a sweep:
  the smallest value where INKEY Retinol Serum's top 5 all contain a retinoid.
  Test `test_retinol_serum_matches_contain_retinoids` guards this.
- Same-brand products share base formulas (~36% of top-10 matches are the same brand), so
  use `max_per_brand` in user-facing results. Brand-level IDF was tried and was worse.
  (The active rule cut same-brand from 36% to 28%.)
- `exclude_variants` (default on) hides other sizes of the query; matches appear once each.
- Eval: % of top-10 in same tertiary_category: 28.9% vs 11.6% random (all products),
  71.5% vs 61.3% random (same secondary category). % of matches sharing the product's key
  hero active: 87.6% (was 32.6% before the active rule).

Sentiment (`ml/sentiment.py`, model `cardiffnlp/twitter-roberta-base-sentiment-latest`, MPS):
- Sample: up to 150 reviews per recommendable product (40% most helpful, 30% most recent,
  30% random, seed 42) = 203,883 reviews, ~72 min on MPS (~47 reviews/s). Input = title + text.
  The run checkpoints to `data/processed/sentiment/` and resumes if re-run with the same N.
- `review_sentiment.parquet`: review_id (= row number in reviews_clean), product_id, skin_type,
  rating, label, p_negative/p_neutral/p_positive, sentiment = P(pos) − P(neg).
- `product_sentiment.parquet` (1,875 products): sentiment_score, pct_positive, pct_negative,
  n_reviews_scored, the same per skin type (NaN below 10 reviews of that type), and
  top_positive_phrases / top_negative_phrases (2–3 word pros/cons; brand/product-name phrases
  and boilerplate filtered out).
- Vs stars: 86.9% accuracy, 93.4% excluding 3★, balanced 64.7%. The model rarely predicts
  neutral (3★ reviews are mixed, not neutral), so prefer the continuous `sentiment` value.
  Product sentiment vs avg stars r = 0.86.
- Re-ranking in `find_similar`: final = similarity × (1 + w × sentiment), w = `SENTIMENT_WEIGHT`
  = 0.3 (sweep: top-10 sentiment 0.53 → 0.61, similarity −0.9%, 85% of lists unchanged).
  Optional `skin_type` uses that skin type's score, falling back to overall. On automatically
  when `product_sentiment.parquet` sits next to the similarity folder; `sentiment_weight=0` = off.

Clustering (`ml/clustering.py`, see `notebooks/04_clusters_and_ratings.ipynb`):
- Features per recommendable product: 50 TruncatedSVD components of the TF-IDF matrix (33.1% of its
  variance, rows re-normalized), 13 highlight flags (`HIGHLIGHT_FLAGS`), log price, sentiment + avg_rating.
  Each block is scaled to a fixed share of total variance (`BLOCK_WEIGHTS`): ingredients 60%,
  highlights 25%, price 10%, quality 5%. More quality weight creates a "bad products" cluster;
  equal per-column weighting matches subcategories better (NMI 0.20 vs 0.17) but loses price tiers.
- k = 10 (`DEFAULT_K`): silhouette is flat 0.055–0.083 for k = 4..15 and inertia has no elbow
  (products form a continuum), so k was chosen for interpretability. Silhouette 0.071.
- Names come from `NAMING_RULES` (rules on the evidence, not on cluster ids): Sunscreens & SPF, BHA Acne
  & Pore Care, AHA Exfoliants, Vitamin C Antioxidants, Niacinamide Hydrators, Tinted & Illuminating,
  Luxury Anti-Aging ($100), Budget Basics ($12), Clean Plant-Oil Hydrators, Classic Everyday Formulas.
  When changing k or weights, re-read the printed descriptions and update the rules.
  Retinoids don't get their own cluster at k = 10.
- 2D map: t-SNE (seed 42), chosen over PCA by 10-NN cluster agreement (64% vs 37%; 67% in full space).
- Outputs: `product_clusters.parquet` (product_id, cluster_id, x, y), `clusters.json`.

Ratings model (`ml/ratings_model.py`): target = avg_rating, 1,631 products with >= 20 reviews.
- No sentiment / rating-derived features (sentiment alone gives R² 0.74: leakage). cluster_id comes
  from a re-fit without the quality block. `REVIEW_DERIVED` (review count, helpfulness) are kept but
  also evaluated without (helpfulness tracks stars at review level: 0.65 for 1★ vs 0.81 for 5★).
- 5-fold GroupKFold by variant_key. Baseline MAE 0.285; Ridge MAE 0.259, R² 0.17; gradient boosting
  (HistGradientBoostingRegressor) MAE 0.247, R² 0.21 ± 0.08. Product facts only: best R² 0.14.
- Out-of-fold permutation importance (grouped): popularity & value 55%, brand 15%, highlights 12%,
  category 11%, price 7%, ingredients and cluster 0%. Findings in `insights.json` are generated from
  the data (directions are computed, not assumed).

Build pipeline: `python ml/build_all.py` runs clean → similarity → (sentiment reused unless
`--rerun-sentiment`) → clustering → ratings → export, verifies artifacts (including that review_sentiment
review_ids still match reviews_clean rows) and writes `data/processed/manifest.json`. `ml/export_api.py`
merges products, review stats, sentiment and clusters into the slim `products_api.parquet` (0.6 MB).
Backend runtime files (`RUNTIME_ARTIFACTS`): products_api.parquet, similarity/ (4 files), clusters.json,
insights.json, manifest.json: ~1.2 MB. Everything else in data/processed/ is build-only.
build_all copies them to `backend/artifacts/`, which IS committed (small, derived, no review text: the
API and Docker image run from a fresh clone). Commit it after a rebuild; `tests/test_backend_artifacts.py`
checks it holds exactly the manifest's files, stays < 5 MB, has no long text and matches data/processed.
When RUNTIME_ARTIFACTS changes, update `REQUIRED_FILES` in `backend/app/services/store.py`.
Scripts that pickle objects must run through the importable module (see the `__main__` block of
`ml/similarity.py`), or the vectorizer pickles as `__main__.split_ingredients` and won't load elsewhere.

Raw and processed data are gitignored. Never commit data, model binaries, or credentials
(the one exception is backend/artifacts/, see above).
The Kaggle token lives at `~/.kaggle/access_token`: never print, copy, or commit it.
Re-download with:
`kaggle datasets download -d nadyinky/sephora-products-and-skincare-reviews -p data/raw --unzip`

## Run the backend
```
pip install -r backend/requirements.txt      # runtime deps only (pinned; scikit-learn must match the pickle)
cd backend && uvicorn app.main:app --reload  # http://127.0.0.1:8000/docs, loads backend/artifacts/
```
- FastAPI app in `backend/app/` (see `backend/README.md` for endpoints and the /recommend scoring).
  It imports `ml.clean`, `ml.similarity` and `ml.clustering` (never `ml.sentiment`: no torch at runtime);
  `app/__init__.py` puts the repo root (or the image's /app) on sys.path.
- Env vars: `SKINSENSE_DATA_DIR` (default backend/artifacts), `FRONTEND_URL` (or the older
  `SKINSENSE_FRONTEND_URL`; CORS, comma-separated, no trailing slash; localhost:5173 always allowed).
- Serves only the 1,910 recommendable products. Startup ~2 s; all endpoints < 35 ms median
  (`pytest backend/tests/test_api_timing.py -s`).
- `/recommend` score = 0.5 concern match (noisy-OR over active classes + highlights, sensitivity
  penalties) + 0.3 skin-type sentiment (shrunk by n/(n+20)) + 0.2 Bayesian-rating percentile
  (prior 50 reviews). avoid_ingredients is a hard filter; group words (fragrance, alcohol = drying
  alcohols only, essential oils, parabens, silicones...) live in `AVOID_GROUPS`.
- Docker: `docker build -f backend/Dockerfile -t skinsense-api .` from the repo root (context needs
  four ml/ modules; the root `.dockerignore` admits only backend/ and those). Multi-stage, python:3.12-slim,
  venv with tests/headers stripped (703 MB), non-root uid 10001, listens on `$PORT`, HEALTHCHECK on /health.
  Local Docker = Colima (`colima start`). Verified: /health, /recommend, CORS, healthy status.
- Deploy: Render Blueprint `render.yaml` (free Docker web service, health check /health, env `FRONTEND_URL`);
  frontend on Vercel with root `frontend/` (`frontend/vercel.json`: SPA rewrite, immutable /assets cache)
  and env `VITE_API_URL` = the Render URL.
- CI: `.github/workflows/ci.yml` runs pytest with backend/requirements.txt only (no torch; pipeline-output
  tests skip themselves) and frontend `npm ci && npm run lint && npm run build`.

## Run the frontend
```
# terminal 1: backend (artifacts must exist: python ml/build_all.py)
cd backend && ../.venv/bin/uvicorn app.main:app --port 8000
# terminal 2: frontend
cd frontend && npm install && npm run dev    # http://127.0.0.1:5173
npm run build                                # tsc -b + production build (must have no TS errors)
npm run gen:api                              # regenerate src/api/schema.d.ts after backend schema changes
```
- `frontend/` (see `frontend/README.md`): Vite + React 19 + TypeScript 7, Tailwind v4 + shadcn/ui (radix-nova),
  React Router (lazy routes), TanStack Query, Recharts, motion, openapi-fetch typed from the backend's OpenAPI.
  `VITE_API_URL` = API base URL (default http://127.0.0.1:8000). Keep the dev server on :5173 (backend CORS).
- openapi-typescript needs TypeScript 5, so `gen:api` runs it via `npx -p typescript@5`; don't add it as a
  devDependency (npm ERESOLVE with TS 7). TS 7 rejects `baseUrl` in tsconfig.
- Themes: dark is the default (class `dark` on `<html>`); an inline script in `index.html` applies the saved
  choice (`localStorage["skinsense:theme"]`) before first paint, `src/lib/theme.ts` + `ThemeToggle` change it.
  Every colour is a semantic token with a light and a dark value in `src/index.css` (`text-ink`, `text-graphite`,
  `bg-card`, `bg-section`, `bg-tint`, `text-accent-ink`, `bg-primary`, `--chart-*` for Recharts fills): use those,
  not raw `bg-white`/`text-black`/`rose-700` text, or one theme breaks. All text pairs are ≥ 4.5:1 in both themes.
- Palette (colorhunt): rose `#CB7087` = `rose-500` in an OKLCH 50–950 scale, petal `#EDBECA`, blush `#FFD6DC`,
  cream `#FFF1E4`. Dark: near-black + rose-400 primary + soft pink glows (`card-glow`, `rose-wash`); light: white
  + cream sections + blush cards + rose-600 primary. rose-500 is 3.4:1 on white: fills, marks and large text only.
- Font: Inter only (`@fontsource-variable/inter`), hierarchy from weight and size; it has tabular figures (`num`).
  No ALL-CAPS eyebrows, middle-dot meta strings, sparkle icons or emoji. Cluster colours (`src/lib/clusters.ts`)
  are keyed by cluster name; the map also labels groups directly because 10 hues can't all be CVD-safe.
- Honesty rules: every number shown comes from the API (`/meta` has a `stats` block for the landing page);
  no fake testimonials/logos; review phrases are labelled "from Sephora reviews"; no product photos
  (the hero heading texture is generated in `masked-heading/marble.ts`).
- Third-party: MagicBento, MaskedHeading (TS + Tailwind, the demo's "Duotone"/tinted preset with tint `#cb7087`) and
  HoloMosaic (WebGL2, React Bits), Hanging Footnote (Aceternal), persona-avatars (quiz only), gsap.
  Quiz step 1 uses `components/quiz/PersonaCard.tsx`: card hover/keyboard focus pops the avatar (spring scale + lift,
  head breaks out via a clip-path dome, `.persona-pop` in index.css) and drives the library's own expression (brows,
  smile, nod, eye-tracking CSS vars, no head rotation). `headTop` per persona is measured from the SVG; reduced motion = border only. See the
  frontend README for licences. HoloMosaic is wrapped by `holo-mosaic/RoseMosaic.tsx` (pink recolour, lazy chunk,
  static gradient without WebGL2 or with reduced motion) and used by the intro loader (`layout/IntroLoader.tsx`:
  ≤ 1.5 s, once per session, click/key skips, never with reduced motion) and the landing hero card.
- Cold starts (Render free tier sleeps): `src/api/server-status.ts` wraps fetch; a request pending > 3 s shows
  `ServerWaking` (pink mosaic card, "Waking up the server..."), any non-502/503/504 response clears it.
  Queries and mutations retry network/gateway errors ~1.5 min (`shouldRetry` in main.tsx); ErrorState shows
  `friendlyError()` text, never raw messages. `e2e/flows.py` flow_cold_start simulates it.
- Router navigations commit in a transition, so URL-state setters (Explore `update`, quiz `set`) build from
  `window.location.search`, not the render's params: otherwise a quick second change drops the first.
- E2E (Python Playwright, separate venv, `frontend/e2e/requirements.txt`): `e2e/flows.py [--mobile]` runs
  search → product → similar → dupe, the quiz, the ingredient checker example, map click-through and saving;
  `e2e/screenshots.py OUT /path ...` takes 1440/390 screenshots and reports console errors / failed requests.
- Watchable demo (Node `@playwright/test`, `e2e/demo.spec.ts` + `playwright.config.ts`): `npm run demo` opens a visible
  Chromium (slowMo 600 ms) and walks the whole site from a fresh session (intro, both themes, Cmd+K, every product
  tab, Explore filters + save, the quiz, the checker, the map, Insights, How it works, then 390 px with the menu).
  Fails on console errors, failed requests or 4xx/5xx. Screenshots: `frontend/test-results/demo/`, videos:
  `frontend/test-results/demo-artifacts/*/video.webm` (gitignored). `npm run demo:headless` = same, no window.

## Folder structure
```
data/raw/         downloaded CSVs (gitignored)
data/processed/   cleaned data and exported artifacts (gitignored)
notebooks/        exploration / EDA notebooks
ml/               reusable Python pipeline code (a package)
tests/            pytest tests for ml/
backend/          FastAPI app (app/, tests/, artifacts/ (committed runtime files), Dockerfile, README.md)
frontend/         React app (src/, e2e/, README.md)
docs/             README images (demo.gif from the Playwright demo video, screenshots)
.github/          CI workflow
render.yaml       Render blueprint for the API
requirements.txt  Python dependencies (full pipeline; backend/requirements.txt = API runtime only)
```

## Tech stack
- **ML / data:** Python 3.12 (`.venv`, Homebrew), pandas, numpy, scikit-learn, pyarrow, matplotlib,
  Hugging Face transformers + torch
- **Backend:** FastAPI + uvicorn
- **Frontend:** React 19 + TypeScript 7 + Vite + Tailwind v4 + shadcn/ui + Recharts + TanStack Query
- **Tests:** pytest; Playwright (Python) for frontend flows, Playwright Test (Node) for the watchable demo

## Commands
```
/opt/homebrew/bin/python3.12 -m venv .venv   # first time only
source .venv/bin/activate
pip install -r requirements.txt
python ml/inspect_data.py        # raw data overview
python ml/clean.py               # raw CSVs -> data/processed/*.parquet (~10s)
python ml/similarity.py          # build similarity artifacts + eval + examples (~5s)
python ml/sentiment.py benchmark # reviews/s on this machine
python ml/sentiment.py run --per-product 150   # ~72 min on MPS, resumable
python ml/sentiment.py analyze   # validation + product_sentiment.parquet (~20s)
python ml/clustering.py          # k sweep + clusters + 2D map (~10s; --no-sweep, --k N)
python ml/ratings_model.py       # CV + permutation importance -> insights.json (~15s)
python ml/build_all.py           # everything above except sentiment + verify + manifest (~35s)
python ml/export_api.py          # products_api.parquet for the backend (~1s)
pytest                           # unit tests (tests/ and backend/tests/)
```

## Build phases
1. **Setup**: env, data download, repo structure, inspection ✅
2. **Data cleaning**: filter to skincare, parse ingredients, join reviews → `data/processed/` ✅
   EDA in `notebooks/01_eda.ipynb`
3. **Ingredient similarity**: TF-IDF on ingredient lists + cosine similarity ✅
   `ml/similarity.py`, `notebooks/02_similarity.ipynb`
4. **Review sentiment**: Hugging Face transformer scores per review, aggregated per product ✅
   `ml/sentiment.py`, `notebooks/03_sentiment.ipynb`; sentiment re-ranking in `find_similar`
5. **Clustering**: K-Means over product features ✅ `ml/clustering.py`
6. **Ratings model**: gradient boosting + feature importance (what drives ratings) ✅
   `ml/ratings_model.py`; both in `notebooks/04_clusters_and_ratings.ipynb`
7. **Export artifacts**: one-command build + manifest ✅ `ml/build_all.py`
8. **FastAPI**: serve recommendations and insights from the artifacts ✅ `backend/`
9. **React frontend**: search, recommendations, charts (Recharts) ✅ `frontend/`
10. **Deploy**: live at https://skinsense.aryaaa.in (Vercel) + https://skinsense-api-2spx.onrender.com (Render). CI workflow kept on local branch `ci-workflow` until the PAT has the `workflow` scope
