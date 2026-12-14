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
  Mini Size (exclude from recommendations). Parsed `ingredients_list` / `ingredients_text`
  (" | "-joined, for TF-IDF) / `n_ingredients`, and `highlights_list`.
  List columns come back from parquet as numpy arrays, not Python lists.
- `reviews_clean.parquet`: ~1.09M reviews with non-empty text, de-duplicated.
- `product_review_stats.parquet`: per product review_count, avg_rating, pct_recommended,
  plus avg_rating_<skin> / review_count_<skin> for dry, oily, combination, normal.

Ingredient parsing (`parse_ingredients`) is covered by `tests/test_clean.py`; when changing
it, add a test case and re-audit the output (most common and longest tokens).
Known limitations: a few source lists lack commas (tokens merge), and slash-joined
dual names ("pineapple fruit extract/ananas sativus...") are kept as one token.

Raw and processed data are gitignored. Never commit data, model binaries, or credentials.
The Kaggle token lives at `~/.kaggle/access_token`: never print, copy, or commit it.
Re-download with:
`kaggle datasets download -d nadyinky/sephora-products-and-skincare-reviews -p data/raw --unzip`

## Folder structure
```
data/raw/         downloaded CSVs (gitignored)
data/processed/   cleaned data and exported artifacts (gitignored)
notebooks/        exploration / EDA notebooks
ml/               reusable Python pipeline code (a package)
tests/            pytest tests for ml/
backend/          FastAPI app
frontend/         React app
requirements.txt  Python dependencies
```

## Tech stack
- **ML / data:** Python 3.12 (`.venv`, Homebrew), pandas, numpy, scikit-learn, pyarrow, matplotlib,
  Hugging Face transformers + torch
- **Backend:** FastAPI + uvicorn
- **Frontend:** React + TypeScript + Tailwind + shadcn/ui + Recharts
- **Tests:** pytest

## Commands
```
/opt/homebrew/bin/python3.12 -m venv .venv   # first time only
source .venv/bin/activate
pip install -r requirements.txt
python ml/inspect_data.py        # raw data overview
python ml/clean.py               # raw CSVs -> data/processed/*.parquet (~10s)
pytest                           # unit tests (tests/)
```

## Build phases
1. **Setup**: env, data download, repo structure, inspection ✅
2. **Data cleaning**: filter to skincare, parse ingredients, join reviews → `data/processed/` ✅
   EDA in `notebooks/01_eda.ipynb`
3. **Ingredient similarity**: TF-IDF on ingredient lists + cosine similarity
4. **Review sentiment**: Hugging Face transformer scores per review, aggregated per product
5. **Clustering**: K-Means over product features
6. **Ratings model**: gradient boosting + feature importance (what drives ratings)
7. **Export artifacts**: precomputed similarity, sentiment, clusters, and model outputs
8. **FastAPI**: serve recommendations and insights from the artifacts
9. **React frontend**: search, recommendations, charts (Recharts)
10. **Deploy**
