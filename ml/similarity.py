"""Ingredient-based product similarity: TF-IDF + position weights + cosine similarity.

Usage:  python ml/similarity.py [--products data/processed/products_clean.parquet]
                                [--out data/processed/similarity]

Builds the artifacts, prints an evaluation and example recommendations.
Load the artifacts later (e.g. in the backend) with:

    from ml.similarity import SimilarityEngine
    engine = SimilarityEngine.load("data/processed/similarity")
    engine.find_similar("P469502", k=10)

How it works
------------
1. Each product's ingredient list becomes a vector with one dimension per
   ingredient (the full name, e.g. "sodium hyaluronate", is one token).
2. Each entry = TF-IDF weight x position weight:
   * IDF (inverse document frequency) = ln((1 + N) / (1 + df)) + 1, where df is
     how many products contain the ingredient. Water is in ~90% of products, so
     its IDF is ~1.1; an ingredient in only a few products gets ~7. Common base
     ingredients therefore count little, distinctive actives count a lot.
   * Position weight: ingredient lists are ordered by concentration, so
         w(position) = 1             for positions 1-10
                     = 10 / position for later positions (20th -> 0.5, 40th -> 0.25)
3. Vectors are L2-normalized, so cosine similarity = dot product, in [0, 1].
   Because it's a dot product, each shared ingredient contributes
   x_a[i] * x_b[i] to the score: those contributions are the explanation.
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from scipy import sparse
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PRODUCTS = ROOT / "data" / "processed" / "products_clean.parquet"
DEFAULT_ARTIFACTS = ROOT / "data" / "processed" / "similarity"

SEPARATOR = " | "
FULL_WEIGHT_POSITIONS = 10
ML_PER_FL_OZ = 29.5735
INDEX_COLUMNS = [
    "product_id", "product_name", "brand_name", "price_usd", "size", "size_ml",
    "price_per_ml", "secondary_category", "tertiary_category", "variant_key",
]

# Products used to sanity-check the engine (well-known, one per product type).
EXAMPLE_PRODUCTS = {
    "Retinol serum": "P443842",       # The INKEY List Retinol Anti-Aging Serum
    "Vitamin C serum": "P400259",     # Drunk Elephant C-Firma Fresh Vitamin-C Day Serum
    "BHA exfoliant": "P469502",       # Paula's Choice Skin Perfecting 2% BHA Liquid Exfoliant
    "Basic moisturizer": "P381030",   # CLINIQUE Dramatically Different Moisturizing Lotion+
    "Sunscreen": "P454380",           # Supergoop! Unseen Sunscreen SPF 40
}


# --------------------------------------------------------------------------
# Feature helpers
# --------------------------------------------------------------------------

def split_ingredients(text: str) -> list[str]:
    """Tokenizer: one token per full ingredient name ("a | b c" -> ["a", "b c"])."""
    if not isinstance(text, str):
        return []
    return [t.strip() for t in text.split("|") if t.strip()]


def position_weight(position: int) -> float:
    """Weight for an ingredient at 1-indexed `position` in the list."""
    if position <= FULL_WEIGHT_POSITIONS:
        return 1.0
    return FULL_WEIGHT_POSITIONS / position


def parse_size_ml(size) -> float | None:
    """Parse "1.7 oz/ 50 mL" -> 50.0. Grams are treated as ≈ mL (fine for
    comparing similar products); a lone "oz" is converted from fluid ounces."""
    if not isinstance(size, str):
        return None
    s = size.lower()
    m = re.search(r"(\d*\.?\d+)\s*(ml|g)\b", s)
    if m:
        value = float(m.group(1))
    else:
        m = re.search(r"(\d*\.?\d+)\s*(fl\.?\s*)?oz\b", s)
        if not m:
            return None
        value = float(m.group(1)) * ML_PER_FL_OZ
    return value if value > 0 else None


def variant_key(brand: str, name: str) -> str:
    """Key shared by size variants of one product ("Mini C.E.O. Cream" == "C.E.O. Cream")."""
    text = f"{brand} {name}".lower()
    text = re.sub(r"\b(mini|travel size|jumbo|refill)\b", " ", text)
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def make_vectorizer() -> TfidfVectorizer:
    return TfidfVectorizer(
        tokenizer=split_ingredients,
        lowercase=False,      # already normalized in ml/clean.py
        token_pattern=None,   # silence the "tokenizer given" warning
        min_df=2,             # ignore ingredients found in only one product
        sublinear_tf=True,    # 1 + log(tf); see note in fit()
        norm=None,            # normalize after applying position weights
        dtype=np.float32,
    )


def weighted_tfidf(vectorizer: TfidfVectorizer, texts, use_position: bool = True) -> sparse.csr_matrix:
    """TF-IDF x position weight, L2-normalized rows."""
    X = vectorizer.transform(texts).tocsr()
    if use_position:
        vocab = vectorizer.vocabulary_
        rows, cols, vals = [], [], []
        for i, text in enumerate(texts):
            # Position counts ALL ingredients (also ones dropped by min_df),
            # because position reflects concentration in the real product.
            for pos, ing in enumerate(split_ingredients(text), start=1):
                j = vocab.get(ing)
                if j is not None:
                    rows.append(i); cols.append(j); vals.append(position_weight(pos))
        P = sparse.csr_matrix((vals, (rows, cols)), shape=X.shape, dtype=np.float32)
        # Ingredients are de-duplicated per product, so each (i, j) appears once.
        X = X.multiply(P).tocsr()
    return normalize(X, norm="l2", copy=False).astype(np.float32)


def build_index(products: pd.DataFrame) -> pd.DataFrame:
    idx = products.reset_index(drop=True).copy()
    idx["size_ml"] = idx["size"].apply(parse_size_ml)
    idx["price_per_ml"] = idx["price_usd"] / idx["size_ml"]
    idx["variant_key"] = [variant_key(b, n) for b, n in zip(idx["brand_name"], idx["product_name"])]
    return idx[INDEX_COLUMNS]


# --------------------------------------------------------------------------
# Engine
# --------------------------------------------------------------------------

class SimilarityEngine:
    """Ingredient similarity over a fixed set of products (one row each)."""

    def __init__(self, vectorizer: TfidfVectorizer, matrix: sparse.csr_matrix, index: pd.DataFrame):
        self.vectorizer = vectorizer
        self.X = matrix.tocsr()
        self.index = index.reset_index(drop=True)
        self.features = np.asarray(vectorizer.get_feature_names_out())
        self._row = {pid: i for i, pid in enumerate(self.index["product_id"])}

    # ---- construction / persistence ----

    @classmethod
    def fit(cls, products: pd.DataFrame, use_position: bool = True) -> "SimilarityEngine":
        """Fit on recommendable products (needs product_id, ingredients_text, ...).

        Note: ingredients are de-duplicated per product, so every term frequency
        is 1 and sublinear_tf (1 + log tf) leaves it at 1. It's kept so the
        vectorizer stays well-behaved if a list ever repeats an ingredient.
        """
        products = products.reset_index(drop=True)
        texts = products["ingredients_text"].tolist()
        vec = make_vectorizer().fit(texts)
        X = weighted_tfidf(vec, texts, use_position=use_position)
        return cls(vec, X, build_index(products))

    def save(self, out_dir: Path | str) -> None:
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        joblib.dump(self.vectorizer, out / "vectorizer.joblib")
        sparse.save_npz(out / "tfidf_matrix.npz", self.X)
        self.index.rename_axis("row").reset_index().to_parquet(out / "product_index.parquet", index=False)

    @classmethod
    def load(cls, art_dir: Path | str = DEFAULT_ARTIFACTS) -> "SimilarityEngine":
        art = Path(art_dir)
        vec = joblib.load(art / "vectorizer.joblib")
        X = sparse.load_npz(art / "tfidf_matrix.npz")
        index = pd.read_parquet(art / "product_index.parquet").sort_values("row").drop(columns="row")
        return cls(vec, X, index)

    # ---- queries ----

    def row_of(self, product_id: str) -> int:
        try:
            return self._row[product_id]
        except KeyError:
            raise KeyError(f"{product_id!r} is not a recommendable product") from None

    def similarities(self, product_id: str) -> np.ndarray:
        """Cosine similarity of one product to every product (aligned with self.index)."""
        r = self.row_of(product_id)
        return (self.X @ self.X[r].T).toarray().ravel()

    def shared_ingredients(self, a: int, b: int, top: int = 5) -> list[str]:
        """Shared ingredients ranked by their contribution x_a[i] * x_b[i] to the score."""
        contrib = self.X[a].multiply(self.X[b]).tocoo()
        order = np.argsort(-contrib.data)[:top]
        return self.features[contrib.col[order]].tolist()

    def _candidates(self, product_id: str, exclude_variants: bool) -> tuple[int, pd.DataFrame]:
        r = self.row_of(product_id)
        cand = self.index.copy()
        cand["similarity"] = self.similarities(product_id)
        cand["_row"] = np.arange(len(cand))
        mask = cand["_row"] != r
        if exclude_variants:
            mask &= cand["variant_key"] != self.index.at[r, "variant_key"]
        return r, cand[mask]

    def _finish(self, r: int, top: pd.DataFrame, extra_cols: list[str]) -> pd.DataFrame:
        top = top.copy()
        top["shared_ingredients"] = [self.shared_ingredients(r, c) for c in top["_row"]]
        cols = ["product_id", "product_name", "brand_name", "price_usd", "similarity",
                "shared_ingredients", "secondary_category", "tertiary_category", *extra_cols]
        out = top[cols].reset_index(drop=True)
        out["similarity"] = out["similarity"].round(4)
        return out

    def find_similar(self, product_id: str, k: int = 10, same_category: bool = False,
                     max_price: float | None = None, exclude_variants: bool = True,
                     max_per_brand: int | None = None) -> pd.DataFrame:
        """Top-k most similar products, with the 5 shared ingredients that matter most.

        exclude_variants drops other sizes of the same product (e.g. the mini).
        max_per_brand caps results per brand: products of one brand often share a
        base formula, so without a cap one brand can fill the whole list.
        """
        r, cand = self._candidates(product_id, exclude_variants)
        if same_category:
            cand = cand[cand["secondary_category"] == self.index.at[r, "secondary_category"]]
        if max_price is not None:
            cand = cand[cand["price_usd"] <= max_price]
        cand = cand.sort_values("similarity", ascending=False)
        if max_per_brand is not None:
            cand = cand[cand.groupby("brand_name").cumcount() < max_per_brand]
        return self._finish(r, cand.head(k), [])

    def find_dupes(self, product_id: str, k: int = 5, min_similarity: float = 0.2) -> pd.DataFrame:
        """Similar, cheaper products in the same secondary category.

        "Cheaper" compares price per mL when both sizes parse, otherwise the
        sticker price. Only matches with similarity >= min_similarity count,
        so a dupe is never just "something cheaper in the same aisle". The 0.2
        default is about the similarity of a typical product's 10th-best match.
        """
        r, cand = self._candidates(product_id, exclude_variants=True)
        me = self.index.loc[r]
        cand = cand[(cand["secondary_category"] == me["secondary_category"])
                    & (cand["similarity"] >= min_similarity)].copy()

        by_ml = cand["price_per_ml"].notna() & pd.notna(me["price_per_ml"])
        cand["compared_by"] = np.where(by_ml, "price_per_ml", "price")
        my_value = np.where(by_ml, me["price_per_ml"], me["price_usd"])
        their_value = np.where(by_ml, cand["price_per_ml"], cand["price_usd"])
        cand["savings_pct"] = (1 - their_value / my_value) * 100
        cand = cand[cand["savings_pct"] > 0]

        out = self._finish(r, cand.nlargest(k, "similarity"),
                           ["size", "price_per_ml", "compared_by", "savings_pct"])
        out["price_per_ml"] = out["price_per_ml"].round(3)
        out["savings_pct"] = out["savings_pct"].round(1)
        return out


# --------------------------------------------------------------------------
# Evaluation
# --------------------------------------------------------------------------

def category_match_rate(engine: SimilarityEngine, k: int = 10, same_category: bool = False) -> dict:
    """Proxy metric: share of each product's top-k matches with the same tertiary_category.

    same_category=True restricts matches to the product's secondary_category
    (like find_similar(same_category=True)); compare that with random_same_category.

    Baselines (exact expected values, no sampling):
      random_all:          k random other products from the whole pool
      random_same_category: k random others from the same secondary category
                            (a harder baseline: "just recommend another moisturizer")
    """
    idx = engine.index
    S = (engine.X @ engine.X.T).toarray()
    np.fill_diagonal(S, -np.inf)
    vk = idx["variant_key"].to_numpy()
    S[vk[:, None] == vk[None, :]] = -np.inf          # exclude size variants (and self)

    tert = idx["tertiary_category"].to_numpy(dtype=object)
    sec = idx["secondary_category"].to_numpy(dtype=object)
    if same_category:
        S[sec[:, None] != sec[None, :]] = -np.inf
    has_tert = pd.notna(idx["tertiary_category"]).to_numpy()
    topk = np.argpartition(-S, k, axis=1)[:, :k]

    model, rand_all, rand_sec = [], [], []
    n = len(idx)
    tert_counts = idx["tertiary_category"].value_counts()
    sec_counts = idx["secondary_category"].value_counts()
    pair_counts = idx.groupby(["secondary_category", "tertiary_category"]).size()
    for i in np.where(has_tert)[0]:
        model.append(np.mean(tert[topk[i]] == tert[i]))
        rand_all.append((tert_counts[tert[i]] - 1) / (n - 1))
        rand_sec.append((pair_counts[(sec[i], tert[i])] - 1) / max(sec_counts[sec[i]] - 1, 1))
    return {
        "products_evaluated": int(has_tert.sum()),
        "model": float(np.mean(model)),
        "random_all": float(np.mean(rand_all)),
        "random_same_category": float(np.mean(rand_sec)),
    }


# --------------------------------------------------------------------------
# Script
# --------------------------------------------------------------------------

def recommendable_products(path: Path | str = DEFAULT_PRODUCTS) -> pd.DataFrame:
    products = pd.read_parquet(path)
    return products[products["is_recommendable"]].reset_index(drop=True)


def print_examples(engine: SimilarityEngine, k: int = 5) -> None:
    """Top-k matches (max 2 per brand) and up to 3 dupes for each example product."""
    for label, pid in EXAMPLE_PRODUCTS.items():
        me = engine.index.loc[engine.row_of(pid)]
        print(f"\n{'=' * 78}\n{label}: {me['brand_name']} — {me['product_name']} (${me['price_usd']:.2f})")
        print("=" * 78)
        for _, m in engine.find_similar(pid, k=k, max_per_brand=2).iterrows():
            print(f"  {m['similarity']:.3f}  {m['brand_name']} — {m['product_name']} (${m['price_usd']:.2f})")
            print(f"         shared: {', '.join(m['shared_ingredients'])}")
        dupes = engine.find_dupes(pid, k=3)
        print("  Dupes (cheaper, same category):" + ("" if len(dupes) else " none above threshold"))
        for _, d in dupes.iterrows():
            print(f"    {d['similarity']:.3f}  {d['brand_name']} — {d['product_name']} "
                  f"(${d['price_usd']:.2f}, {d['savings_pct']:.0f}% cheaper by {d['compared_by']})")


def evaluation_table(engine: SimilarityEngine, plain: SimilarityEngine | None = None) -> pd.DataFrame:
    """Tertiary-category match rate of top-10 matches: engine vs random, both search modes."""
    rows = []
    for same in (False, True):
        res = category_match_rate(engine, same_category=same)
        scope = "same secondary category" if same else "all products"
        rows.append((scope, "TF-IDF + position weight", res["model"]))
        if plain is not None:
            rows.append((scope, "TF-IDF only (no position)",
                         category_match_rate(plain, same_category=same)["model"]))
        rows.append((scope, "random baseline",
                     res["random_same_category"] if same else res["random_all"]))
    return pd.DataFrame(rows, columns=["search_scope", "method", "tertiary_match_rate"])


def print_evaluation(engine: SimilarityEngine, plain: SimilarityEngine | None = None) -> None:
    n = category_match_rate(engine)["products_evaluated"]
    print(f"\nShare of top-10 matches with the same tertiary_category ({n:,} products):")
    for scope, grp in evaluation_table(engine, plain).groupby("search_scope", sort=False):
        print(f"  searching {scope}:")
        for _, row in grp.iterrows():
            print(f"    {row['method']:28s} {row['tertiary_match_rate']:.1%}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--products", type=Path, default=DEFAULT_PRODUCTS)
    ap.add_argument("--out", type=Path, default=DEFAULT_ARTIFACTS)
    args = ap.parse_args()

    products = recommendable_products(args.products)
    engine = SimilarityEngine.fit(products)
    engine.save(args.out)
    print(f"Recommendable products: {len(products):,}")
    print(f"Ingredient vocabulary (min_df=2): {len(engine.features):,} ingredients")
    print(f"Sizes parsed to mL: {engine.index['size_ml'].notna().sum():,} / {len(engine.index):,}")
    print(f"Saved artifacts to {args.out}")

    plain = SimilarityEngine.fit(products, use_position=False)
    print_evaluation(engine, plain)

    print_examples(engine)


if __name__ == "__main__":
    main()
