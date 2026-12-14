"""Quick overview of the raw Sephora dataset.

Usage:  python ml/inspect_data.py [path/to/data/raw]
"""
import sys
from pathlib import Path

import pandas as pd

DEFAULT_RAW = Path(__file__).resolve().parent.parent / "data" / "raw"


def section(title: str) -> None:
    print(f"\n{'=' * 70}\n{title}\n{'=' * 70}")


def describe(df: pd.DataFrame, name: str) -> None:
    section(f"{name}: {len(df):,} rows x {df.shape[1]} columns")
    nulls = df.isna().sum()
    info = pd.DataFrame({
        "dtype": df.dtypes.astype(str),
        "nulls": nulls,
        "null_%": (nulls / len(df) * 100).round(1),
    })
    print(info.to_string())


def main(raw_dir: Path) -> None:
    pd.set_option("display.width", 120)

    # --- Products ---
    products = pd.read_csv(raw_dir / "product_info.csv")
    describe(products, "product_info.csv")

    section("primary_category counts")
    print(products["primary_category"].value_counts(dropna=False).to_string())
    skincare = products[products["primary_category"] == "Skincare"]
    print(f"\nSkincare products: {len(skincare):,} of {len(products):,}")

    section("Skincare secondary_category counts")
    print(skincare["secondary_category"].value_counts(dropna=False).to_string())
    print(f"\nSkincare products with ingredients: {skincare['ingredients'].notna().sum():,}")

    # --- Reviews ---
    review_files = sorted(raw_dir.glob("reviews_*.csv"))
    section("Review files")
    frames = []
    for f in review_files:
        df = pd.read_csv(f, low_memory=False)
        print(f"{f.name:<28} {len(df):>10,} rows")
        frames.append(df)
    reviews = pd.concat(frames, ignore_index=True)
    describe(reviews, "reviews (all files combined)")

    section("Review summary")
    print(f"Unique products reviewed: {reviews['product_id'].nunique():,}")
    print(f"Reviewed products that are Skincare: "
          f"{reviews['product_id'].drop_duplicates().isin(skincare['product_id']).sum():,}")
    print(f"Unique authors: {reviews['author_id'].nunique():,}")
    print("\nRating distribution:")
    print(reviews["rating"].value_counts().sort_index().to_string())
    if "submission_time" in reviews:
        t = pd.to_datetime(reviews["submission_time"], errors="coerce")
        print(f"\nReview dates: {t.min().date()} to {t.max().date()}")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_RAW)
