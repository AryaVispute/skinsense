<div align="center">

<h1>SkinSense</h1>

<p><strong>Find skincare that suits your skin, or the same formula for less,<br>by reading ingredient lists and 200,000+ real reviews with machine learning.</strong></p>

<p>
  <a href="https://skinsense.aryaaa.in"><img alt="Live demo" src="https://img.shields.io/badge/Live_demo-skinsense.aryaaa.in-CB7087?style=for-the-badge&logo=vercel&logoColor=white"></a>
  <a href="https://skinsense-api-2spx.onrender.com/docs"><img alt="API docs" src="https://img.shields.io/badge/API_docs-Swagger-CB7087?style=for-the-badge&logo=swagger&logoColor=white"></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/License-MIT-CB7087?style=for-the-badge"></a>
</p>
<p>
  <img alt="Python 3.12" src="https://img.shields.io/badge/Python-3.12-111111?style=for-the-badge&logo=python&logoColor=white">
  <img alt="scikit-learn" src="https://img.shields.io/badge/scikit--learn-1.10-111111?style=for-the-badge&logo=scikitlearn&logoColor=white">
  <img alt="Hugging Face Transformers" src="https://img.shields.io/badge/Transformers-RoBERTa-111111?style=for-the-badge&logo=huggingface&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-0.168-111111?style=for-the-badge&logo=fastapi&logoColor=white">
  <img alt="React 19" src="https://img.shields.io/badge/React-19-111111?style=for-the-badge&logo=react&logoColor=white">
</p>

<h3>
  <a href="https://skinsense.aryaaa.in">Live Demo</a>
  &nbsp;&nbsp;|&nbsp;&nbsp;
  <a href="https://skinsense-api-2spx.onrender.com/docs">API Docs</a>
  &nbsp;&nbsp;|&nbsp;&nbsp;
  <a href="#how-it-works">How it works</a>
</h3>

<br>

<img src="docs/demo.gif" width="900" alt="SkinSense demo: the landing page, then the Find My Match quiz for oily, acne-prone skin under $35, the ranked results with reasons, a product page and its Dupes tab showing an 80% cheaper alternative">

<p><sub>Hosted on free tier: the first load may take ~50s while the API wakes up.</sub></p>

</div>

## What it does

| Feature | What you get |
| --- | --- |
| **Find My Match** | Four questions (skin type, concerns, budget, ingredients to avoid) return ranked products, each with the reasons it was picked. |
| **Dupes** | For any product, cheaper products with a near-identical formula, with the saving per mL. |
| **Similar products** | Ranked by ingredient similarity, then re-ranked by how reviewers with your skin type felt. |
| **Ingredient checker** | Paste any ingredient list to see its key actives, common irritants and the closest Sephora products. |
| **Product map** | All 1,910 products on one 2D map, grouped into 10 formula families. |
| **Rating insights** | What actually drives star ratings, from a gradient boosting model, in plain English. |

Every number on the site comes from the API: no fake reviews, testimonials or product photos.

## Screenshots

<div align="center">
<table>
  <tr>
    <td width="50%" align="center"><img src="docs/landing.jpg" alt="Landing page in the dark theme: pink 'Know what's in it.' headline, live catalogue stats and a same-formula price comparison"><br><sub><b>Landing page</b></sub></td>
    <td width="50%" align="center"><img src="docs/recommendations.jpg" alt="Find My Match results for oily, acne-prone skin up to $35, each card with a 'Why this' list of reasons"><br><sub><b>Recommendations with reasons</b></sub></td>
  </tr>
  <tr>
    <td width="50%" align="center"><img src="docs/product-detail.jpg" alt="Product page for Glow Recipe Strawberry BHA drops with price, rating, sentiment, a sentiment-by-skin-type chart and review phrases"><br><sub><b>Product detail: reviews by skin type</b></sub></td>
    <td width="50%" align="center"><img src="docs/ingredient-checker.jpg" alt="Ingredient checker showing key actives (niacinamide, zinc PCA, salicylic acid), flagged fragrance and the closest Sephora products"><br><sub><b>Ingredient checker</b></sub></td>
  </tr>
  <tr>
    <td width="50%" align="center"><img src="docs/product-map.jpg" alt="t-SNE product map with the BHA Acne and Pore Care group highlighted and a list of the 10 groups"><br><sub><b>Product map (10 clusters)</b></sub></td>
    <td width="50%" align="center"><img src="docs/insights.jpg" alt="Insights page with feature-importance bar charts and the ratings model compared with a baseline"><br><sub><b>What drives ratings</b></sub></td>
  </tr>
</table>
</div>

## How it works

```mermaid
flowchart LR
    A["Kaggle dataset<br/>8.5k products<br/>1.1M reviews"] --> B["Cleaning<br/>2,420 skincare products<br/>1,910 recommendable"]
    B --> C["TF-IDF ingredients<br/>+ position decay<br/>+ active boost"]
    B --> D["RoBERTa sentiment<br/>203,883 reviews"]
    C --> E["K-Means<br/>10 clusters + t-SNE map"]
    D --> E
    C --> F["Gradient boosting<br/>what drives ratings"]
    E --> F
    C & D & E & F --> G["FastAPI<br/>1.2 MB of artifacts"]
    G --> H["React app"]
```

1. **Clean.** Parse messy ingredient lists into one token per ingredient and keep 2,420 skincare products
   (1,910 recommendable) and 1.09M de-duplicated reviews.
2. **Compare formulas.** Each product becomes a TF-IDF vector over its ingredients. Ingredients are listed by
   concentration, so positions 1–10 count fully and later ones fade (weight 10 / position). Key actives such as
   retinoids, acids, vitamin C and niacinamide work at low doses, so they skip the fade and get a 2.5× boost.
3. **Read the reviews.** A RoBERTa sentiment model scores up to 150 reviews per product. Similar-product lists are
   re-ranked by similarity × (1 + 0.3 × sentiment), using the sentiment of reviewers with your skin type.
4. **Group the shelf.** K-Means on ingredients (60%), Sephora highlights (25%), price (10%) and quality (5%) finds
   10 product families. t-SNE draws them on a 2D map.
5. **Explain ratings.** A gradient boosting model predicts each product's average rating from facts about it, and
   permutation importance shows which facts matter.
6. **Serve it.** FastAPI loads 1.2 MB of prebuilt artifacts (no PyTorch at runtime) and answers every endpoint in
   under 35 ms (median). The React app calls it with types generated from the API's OpenAPI schema.

### Results

| What was measured | Result | Compared with |
| --- | --- | --- |
| Top-10 similar products in the same sub-category | **28.9%** | 11.6% for random products |
| Matches that share the product's key active ingredient | **87.6%** | 32.6% before the active boost |
| Top-10 matches from the same brand | **28%** | 36% before the active boost |
| Sentiment model agrees with the star rating (1–2★ vs 4–5★) | **93.4%** | 86.9% including 3★ reviews |
| Product sentiment vs average star rating | **r = 0.86** | |
| Sentiment re-ranking: average sentiment of the top 10 | **0.61** | 0.53 without it, for −0.9% similarity |
| t-SNE map: 10 nearest neighbours in the same cluster | **64%** | 37% with PCA |
| Ratings model error (MAE, 5-fold grouped CV, 1,631 products) | **0.247 stars** | 0.285 always guessing the average (13% lower) |
| Ratings model R² | **0.21 ± 0.08** | 0.17 for Ridge regression |

What drives ratings: popularity and value account for 55% of the model's importance, brand 15%, highlights 12%,
category 11%, price 7%, and ingredients 0%. What is in the bottle barely predicts the stars.

## Tech stack

| Layer | Tools |
| --- | --- |
| **Data / ML** | Python 3.12, pandas, NumPy, SciPy, scikit-learn (TF-IDF, TruncatedSVD, K-Means, t-SNE, HistGradientBoosting), Hugging Face Transformers + PyTorch on Apple-silicon GPU (MPS), Jupyter |
| **Backend** | FastAPI, Pydantic v2, Uvicorn, pytest |
| **Frontend** | React 19, TypeScript, Vite, Tailwind CSS v4, shadcn/ui, TanStack Query, React Router, Recharts, Motion, openapi-fetch |
| **DevOps** | Docker (multi-stage, non-root), Render (API), Vercel (frontend), Playwright end-to-end tests with video |

## Key engineering decisions

- **Ingredient parsing bugs, each turned into a test.** Raw lists mix synonyms (`Water/Aqua/Eau`), percentages
  (`Zinc Oxide 4.08%`), chemical names whose commas are not separators (`1,2-Hexanediol`), multi-product kits
  (`Day Cream:`) and marketing sentences.
- **Breaking the brand fingerprint.** Brands reuse a base formula, so 36% of top-10 matches came from the same brand.
  The active boost cut that to 28%, and user-facing results cap products per brand (`max_per_brand`). Weighting by
  brand-level rarity was tried and made results worse.
- **Boosting actives, but only the hero ones.** Actives like retinol work at low doses and sit late in ingredient
  lists, so plain TF-IDF matched on fillers. Hero actives skip the position fade and get 2.5×, the smallest weight at
  which The INKEY List's retinol serum gets 5 retinoid matches in its top 5 (a test guards it). Boosting supporting
  ingredients too let sodium hyaluronate and peptides outrank the retinoid.
- **Avoiding target leakage.** Review sentiment alone predicts ratings with R² 0.74 because it measures the same
  thing, so it is excluded. Clusters are re-fit without quality features, and cross-validation is grouped so sizes
  of one product never sit in both training and test data.
- **200k reviews on a laptop GPU.** A stratified sample (most helpful, most recent and random reviews, up to 150 per
  product) scored at ~47 reviews/s on Apple silicon in ~72 minutes, with checkpoints so the run can resume.
- **Cold-start UX on free hosting.** The API sleeps when idle. If a request takes over 3 s, the app shows a
  "waking up the server" card and retries for up to ~1.5 minutes instead of showing an error. A Playwright test
  simulates it.

## Run locally

<details>
<summary><b>Backend (FastAPI)</b></summary>

Runs from the artifacts committed in `backend/artifacts/`.

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements.txt
cd backend && uvicorn app.main:app --reload     # http://127.0.0.1:8000/docs
```

Or with Docker, the same image Render runs:

```bash
docker build -f backend/Dockerfile -t skinsense-api .
docker run -p 8000:8000 skinsense-api
```

</details>

<details>
<summary><b>Frontend (React)</b></summary>

```bash
cd frontend
npm install
npm run dev                                     # http://127.0.0.1:5173, uses the local API
```

Set `VITE_API_URL` (see `frontend/.env.example`) to point at another API.

</details>

<details>
<summary><b>Rebuild the ML pipeline</b></summary>

Needs a [Kaggle API token](https://www.kaggle.com/docs/api).

```bash
pip install -r requirements.txt                 # adds PyTorch, Transformers, Jupyter
kaggle datasets download -d nadyinky/sephora-products-and-skincare-reviews -p data/raw --unzip
python ml/build_all.py                          # ~35 s; reuses the saved sentiment scores
python ml/sentiment.py run --per-product 150    # only to re-score reviews (~72 min on Apple silicon)
```

`build_all.py` verifies every artifact and refreshes `backend/artifacts/`.

</details>

<details>
<summary><b>Run the tests</b></summary>

```bash
pytest                                          # pipeline, API, recommendation and timing tests
cd frontend && npm run lint && npm run build
```

</details>

<details>
<summary><b>Watch the Playwright demo</b></summary>

With the backend and frontend running, this opens a browser and clicks through the whole site, failing on any
console error or failed request:

```bash
cd frontend
npx playwright install chromium
npm run demo                                    # video and screenshots in frontend/test-results/
```

</details>

## Project structure

```
ml/                 pipeline: clean, similarity, sentiment, clustering, ratings model, build_all
notebooks/          EDA and the reasoning behind each modelling choice (01–04)
tests/              pipeline tests
backend/            FastAPI app, tests, committed runtime artifacts, Dockerfile
frontend/           React app, Playwright flows and demo, vercel.json
docs/               README images
render.yaml         Render blueprint for the API
```

## Limitations

- **Snapshot data.** Products, prices and reviews come from a Kaggle snapshot, not live Sephora data.
- **Imperfect ingredient lists.** A few source lists lack commas, so some ingredients merge, and dual names like
  `pineapple fruit extract/ananas sativus` stay as one token.
- **Same formula is not same result.** Similar ingredient lists can still differ in concentration and texture.
- **Sampled sentiment.** Scores use up to 150 reviews per product. Skin-type scores need at least 10 reviews of that type.
- **Ratings are hard to predict.** The model explains about a fifth of the differences between products (R² 0.21).

## Data credit

Data from [Sephora Products and Skincare Reviews](https://www.kaggle.com/datasets/nadyinky/sephora-products-and-skincare-reviews)
by Nady Inky on Kaggle. The raw data is not included in this repository. SkinSense is not affiliated with Sephora.

> **Not medical advice.** SkinSense is a portfolio project. Patch-test new products, and see a dermatologist for
> skin conditions.

## Author

**Built by Arya Vispute**

[GitHub](https://github.com/AryaVispute)
<!-- TODO: LinkedIn: add a link like [LinkedIn](https://www.linkedin.com/in/your-handle) -->
<!-- TODO: Portfolio: add a link like [Portfolio](https://your-portfolio.example) -->

Released under the [MIT License](LICENSE). Third-party UI components keep their own licences (see `frontend/README.md`).
