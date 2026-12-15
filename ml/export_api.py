"""Export the slim, API-ready products table the backend loads at startup.

Usage:  python ml/export_api.py

Merges, for every recommendable product (same rows and order as the similarity
index):
    products_clean.parquet         name, brand, price, size, loves, highlights, parsed ingredients
    product_review_stats.parquet   review count, avg rating, % recommended (overall + per skin type)
    product_sentiment.parquet      sentiment overall + per skin type, pros/cons phrases
    product_clusters.parquet       cluster_id and 2D map x/y
into data/processed/products_api.parquet. The raw `ingredients` / `highlights` strings,
ingredients_text and other build-only columns are dropped, so the backend never needs
the four source files.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
PROCESSED = ROOT / "data" / "processed"
API_PRODUCTS_PATH = PROCESSED / "products_api.parquet"
SKIN_TYPES = ["dry", "oily", "combination", "normal"]

PRODUCT_COLUMNS = ["product_id", "loves_count", "highlights_list", "ingredients_list", "n_ingredients"]
STATS_COLUMNS = (["product_id", "review_count", "avg_rating", "pct_recommended"]
                 + [f"{m}_{s}" for s in SKIN_TYPES for m in ("avg_rating", "review_count")])
SENTIMENT_COLUMNS = (["product_id", "sentiment_score", "pct_positive", "pct_negative", "n_reviews_scored"]
                     + [f"{m}_{s}" for s in SKIN_TYPES
                        for m in ("sentiment_score", "pct_positive", "pct_negative", "n_reviews_scored")]
                     + ["top_positive_phrases", "top_negative_phrases"])


def build_api_products(processed: Path = PROCESSED) -> pd.DataFrame:
    index = (pd.read_parquet(processed / "similarity" / "product_index.parquet")
             .sort_values("row").drop(columns="row"))
    products = pd.read_parquet(processed / "products_clean.parquet", columns=PRODUCT_COLUMNS)
    stats = pd.read_parquet(processed / "product_review_stats.parquet", columns=STATS_COLUMNS)
    sentiment = pd.read_parquet(processed / "product_sentiment.parquet", columns=SENTIMENT_COLUMNS)
    clusters = pd.read_parquet(processed / "product_clusters.parquet")

    df = (index.merge(products, on="product_id", how="left", validate="1:1")
               .merge(stats, on="product_id", how="left", validate="1:1")
               .merge(sentiment, on="product_id", how="left", validate="1:1")
               .merge(clusters, on="product_id", how="left", validate="1:1"))
    df["review_count"] = df["review_count"].fillna(0).astype(int)
    for s in SKIN_TYPES:
        df[f"review_count_{s}"] = df[f"review_count_{s}"].fillna(0).astype(int)
    df["cluster_id"] = df["cluster_id"].astype(int)
    assert len(df) == len(index) and df["product_id"].is_unique
    return df


def main() -> None:
    df = build_api_products()
    df.to_parquet(API_PRODUCTS_PATH, index=False)
    size = API_PRODUCTS_PATH.stat().st_size / 1e6
    print(f"Wrote {API_PRODUCTS_PATH} ({len(df):,} products, {df.shape[1]} columns, {size:.2f} MB)")


if __name__ == "__main__":
    main()
