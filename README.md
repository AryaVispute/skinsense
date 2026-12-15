# SkinSense

**Find skincare that suits your skin, or the same formula for less, by reading ingredient lists and 200,000+ real reviews.**

[![CI](https://github.com/AryaVispute/skinsense/actions/workflows/ci.yml/badge.svg)](https://github.com/AryaVispute/skinsense/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![React 19](https://img.shields.io/badge/React-19-149ECA?logo=react&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.168-009688?logo=fastapi&logoColor=white)
[![License: MIT](https://img.shields.io/badge/License-MIT-CB7087.svg)](LICENSE)

**Live demo:** _coming soon_ (Vercel)  
**API docs:** _coming soon_ (Render, `/docs`)

![SkinSense walkthrough: landing page, theme toggle, search, product tabs, filters, the quiz and the product map](docs/demo.gif)

<table>
  <tr>
    <td><img src="docs/landing-dark.jpg" alt="Landing page, dark theme"></td>
    <td><img src="docs/landing-light.jpg" alt="Landing page, light theme"></td>
  </tr>
  <tr>
    <td><img src="docs/quiz-results.jpg" alt="Find my match results with reasons"></td>
    <td><img src="docs/product-map.jpg" alt="Product map of 10 clusters"></td>
  </tr>
</table>

## What it does

- **Find my match:** four questions (skin type, concerns, category and budget, ingredients to avoid) return ranked
  products, each with the reasons it was picked. Answers live in the URL, so results can be shared.
- **Dupes:** for any product, the cheapest products with a near-identical ingredient list, with the saving per mL.
- **Similar products:** ranked by ingredient similarity, re-ranked by how reviewers with your skin type felt.
- **Ingredient checker:** paste any ingredient list to see its key actives, common irritants and the closest
  Sephora products.
- **Product map:** all 1,910 products on one 2D map, grouped into 10 formula families.
- **Insights:** what actually drives star ratings, from a gradient boosting model, explained in plain English.

Every number on the site comes from the API: no fake reviews, testimonials or product photos.

## How it works

```mermaid
flowchart LR
    A["Kaggle: Sephora products<br/>8.5k products, 1.1M reviews"] --> B["Clean + parse<br/>2,420 skincare products<br/>1,910 recommendable"]
    B --> C["Ingredient similarity<br/>TF-IDF + position decay<br/>+ active boost"]
    B --> D["Review sentiment<br/>RoBERTa on 203,883 reviews"]
    C --> E["Clustering<br/>K-Means, k = 10<br/>t-SNE map"]
    D --> E
    B --> F["Ratings model<br/>gradient boosting<br/>1,631 products"]
    E --> F
    C & D & E & F --> G["Runtime artifacts<br/>1.2 MB"]
    G --> H["FastAPI<br/>all endpoints < 35 ms"]
    H --> I["React frontend"]
```

1. **Data.** The [Sephora Products and Skincare Reviews](https://www.kaggle.com/datasets/nadyinky/sephora-products-and-skincare-reviews)
   dataset: ~8,500 products and ~1.1M reviews. Cleaning keeps 2,420 skincare products and 1.09M non-empty, de-duplicated
   reviews. 1,910 products are recommendable (not a set or mini, has an ingredient list, not a tool).
2. **Ingredient similarity.** Each product becomes a TF-IDF vector with one token per ingredient. Ingredient lists
   are ordered by concentration, so positions 1–10 count fully and later ones decay (weight 10 / position). Active
   ingredients (retinoids, acids, vitamin C, niacinamide, UV filters) work at low doses and sit late in the list, so
   they skip the decay and get a 2.5× boost. Cosine similarity then finds matches.
   - Matches that share the product's key active: **87.6%** (32.6% before the active boost).
   - Top-10 matches in the same sub-category: **28.9%** vs 11.6% for random products.
3. **Review sentiment.** A RoBERTa model (`cardiffnlp/twitter-roberta-base-sentiment-latest`) scored a sample of
   **203,883 reviews** (up to 150 per product) on Apple-silicon GPU in ~72 minutes.
   - Agreement with the star rating: **93.4%** on clear 1–2★ vs 4–5★ reviews, 86.9% overall.
   - Product sentiment vs average stars: r = 0.86.
   - Similar-product lists are re-ranked by similarity × (1 + 0.3 × sentiment): average sentiment of the top 10
     rose from 0.53 to 0.61 for a 0.9% drop in similarity.
4. **Clustering.** K-Means groups the 1,910 products into **10 families** (Sunscreens & SPF, BHA Acne & Pore Care,
   Luxury Anti-Aging, Budget Basics...). Features: 50 SVD components of the ingredient matrix, 13 Sephora highlight
   flags, log price and quality, each block scaled to a fixed share of the variance (60/25/10/5). The silhouette
   score is flat (0.055–0.083 for k = 4..15) because products form a continuum, so k was chosen for readable groups.
   The 2D map uses t-SNE, which kept 64% of each product's 10 nearest neighbours in the same cluster, vs 37% for PCA.
5. **What drives ratings.** A gradient boosting model predicts the average rating of 1,631 products with 20+ reviews,
   evaluated with 5-fold cross-validation grouped by product variant:

   | Model | Typical error (MAE, stars) | R² |
   | --- | --- | --- |
   | Always guess the average | 0.285 | 0.00 |
   | Ridge regression | 0.259 | 0.17 |
   | **Gradient boosting** | **0.247** (13% lower) | **0.21** |

   Popularity and value explain 55% of what the model uses, brand 15%, highlights 12%, category 11%, price 7%,
   and ingredients 0%: what's in the bottle barely predicts the stars.
6. **Recommendations.** `/recommend` scores each product as 0.5 × concern match (which actives and claims target your
   concerns) + 0.3 × sentiment from reviewers with your skin type + 0.2 × a Bayesian-adjusted rating, after hard
   filters for category, budget and ingredients you avoid.

## Tech stack

| Layer | Tools |
| --- | --- |
| Data and ML | Python 3.12, pandas, NumPy, scikit-learn (TF-IDF, TruncatedSVD, K-Means, t-SNE, HistGradientBoosting), Hugging Face Transformers + PyTorch (MPS), Jupyter |
| Backend | FastAPI, Pydantic v2, Uvicorn, Docker |
| Frontend | React 19, TypeScript, Vite, Tailwind CSS v4, shadcn/ui, TanStack Query, React Router, Recharts, Motion, openapi-fetch (types generated from the API's OpenAPI schema) |
| Testing | pytest (unit, API, timing), Playwright (user flows, a watchable demo with video), GitHub Actions |
| Hosting | Render (API, Docker), Vercel (frontend) |

## Key decisions and lessons

- **Ingredient parsing was the real work.** Raw lists mix synonyms (`Water/Aqua/Eau`), percentages (`Zinc Oxide 4.08%`),
  chemical names whose commas aren't separators (`1,2-Hexanediol`), multi-product kits (`Day Cream:`) and marketing
  sentences. Each bug found became a unit test before it was fixed.
- **Fixing the brand fingerprint.** Products from the same brand share a base formula, so 36% of top-10 matches came
  from the same brand. The active-ingredient boost cut that to 28%, and results show at most a few products per
  brand. Weighting by brand-level rarity was tried and made results worse.
- **Boosting actives, carefully.** Without it, The INKEY List's retinol serum (retinol is ingredient #23 of 31)
  matched products with no retinol. Boosting supporting ingredients too (hyaluronic acid, peptides) made those
  outrank the active, so only "hero" actives get the 2.5× weight: the smallest value where that serum's top 5 all
  contain a retinoid. A test guards it.
- **Avoiding leakage in the ratings model.** Review sentiment alone predicts ratings with R² 0.74, because it's
  another way of measuring the same thing. It's excluded, the clusters are re-fit without the quality features, and
  cross-validation is grouped so different sizes of one product never sit in both training and test data.
- **Honest numbers.** Silhouette scores showed no natural cluster count, so the README says so instead of claiming
  one. The sentiment model rarely predicts "neutral" (3★ reviews are mixed, not neutral), so the app uses its
  continuous score.
- **Small, fast runtime.** The API loads 1.2 MB of prebuilt artifacts (no PyTorch at runtime), starts in ~2 s and
  answers every endpoint in under 35 ms (median).

## Run locally

Needs Python 3.12 and Node 20+.

```bash
# Backend: runs from the committed artifacts in backend/artifacts/
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements.txt
cd backend && uvicorn app.main:app --reload         # http://127.0.0.1:8000/docs

# Frontend (second terminal)
cd frontend && npm install && npm run dev           # http://127.0.0.1:5173
```

Rebuild the whole pipeline from the raw data (needs a [Kaggle API token](https://www.kaggle.com/docs/api)):

```bash
pip install -r requirements.txt                     # adds PyTorch, Transformers, Jupyter
kaggle datasets download -d nadyinky/sephora-products-and-skincare-reviews -p data/raw --unzip
python ml/build_all.py                              # ~35 s; reuses saved sentiment scores
python ml/sentiment.py run --per-product 150        # only to re-score reviews (~72 min on Apple silicon)
pytest                                              # 140+ tests
```

Watch the end-to-end demo (opens a browser and clicks through the whole site, with backend and frontend running):

```bash
cd frontend && npx playwright install chromium && npm run demo
```

Docker (the same image Render builds):

```bash
docker build -f backend/Dockerfile -t skinsense-api .
docker run -p 8000:8000 skinsense-api
```

## Project structure

```
ml/                 data pipeline: clean, similarity, sentiment, clustering, ratings model, build_all
notebooks/          EDA and the reasoning behind each modelling choice (01–04)
tests/              pytest for the pipeline
backend/app/        FastAPI app        backend/artifacts/  runtime artifacts (committed, 1.2 MB)
backend/tests/      API, recommendation and timing tests
frontend/src/       React app          frontend/e2e/       Playwright flows and the demo
docs/               README images
render.yaml         Render blueprint   frontend/vercel.json  Vercel config
```

## Limitations

- **Snapshot data.** Products, prices and reviews are a Kaggle snapshot, not live Sephora data.
- **Ingredient lists are imperfect.** A few source lists lack commas, so some ingredients merge. Dual names like
  `pineapple fruit extract/ananas sativus` stay as one token.
- **Ingredient similarity is not efficacy.** Two products with the same ingredient list can still differ in
  concentration, texture and stability.
- **Sentiment is sampled.** Scores come from up to 150 reviews per product. Skin-type scores need at least 10 reviews
  of that type.
- **Ratings are hard to predict.** The ratings model explains 21% of the differences between products.
- **Cold starts.** The free hosting tier sleeps when idle, so the first request can take up to a minute. The app
  shows a "waking up" state and retries.

## Data credit

Data: [Sephora Products and Skincare Reviews](https://www.kaggle.com/datasets/nadyinky/sephora-products-and-skincare-reviews)
by Nady Inky on Kaggle. Raw data is not included in this repo. SkinSense is not affiliated with Sephora.

**Not medical advice.** SkinSense is a portfolio project. Patch-test new products, and see a dermatologist for skin
conditions.

## License

[MIT](LICENSE) © 2026 Arya Vispute. Third-party UI components keep their own licences (see `frontend/README.md`).
