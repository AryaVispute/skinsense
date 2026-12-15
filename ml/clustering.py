"""Group recommendable products into clusters with K-Means.

Usage:  python ml/clustering.py [--k 8] [--sweep-only]

Reads the similarity artifacts, products_clean, product_review_stats and
product_sentiment from data/processed/, and writes:
    product_clusters.parquet   product_id, cluster_id, x, y (2D map for the frontend)
    clusters.json              per cluster: id, name, description, size, stats, top ingredients

Features (one row per recommendable product)
--------------------------------------------
Four blocks, each scaled so it gets a fixed share of the total variance:

    block         columns                                          share
    ingredients   50 TruncatedSVD components of the TF-IDF matrix    60%
    highlights    13 binary claim flags (fragrance free, vegan...)   25%
    price         log(price)                                          10%
    quality       sentiment_score, avg_rating                          5%

Why weight blocks? K-Means minimizes squared Euclidean distance, so a block's
influence is proportional to its total variance (the sum of its columns'
variances). If every column were simply standardized, the 50 SVD columns would
carry 50/66 of the distance and price (one column) only 1/66. Instead:
  * SVD output rows are re-normalized (standard LSA), components keep their
    *relative* variances (the first ones capture the most structure), and the
    whole block is rescaled to total variance 0.60.
  * The other columns are standardized (mean 0, std 1), then each block is
    rescaled to its share. Sentiment and avg_rating are strongly correlated
    (r = 0.86), so they share one block instead of counting twice.
  * Quality is kept small: at 12.5% K-Means formed a "badly rated products"
    cluster, describing how good products are rather than what they are.

k = 10 and the 2D map method were chosen in notebooks/04_clusters_and_ratings.ipynb:
silhouette is flat (0.055-0.083) for k = 4..15, so k was picked for interpretability.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA, TruncatedSVD
from sklearn.manifold import TSNE
from sklearn.metrics import silhouette_score
from sklearn.neighbors import NearestNeighbors
from sklearn.preprocessing import normalize

try:  # run as `python ml/clustering.py` or imported as ml.clustering
    from ml.similarity import DEFAULT_ARTIFACTS, SimilarityEngine
except ModuleNotFoundError:  # pragma: no cover
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from ml.similarity import DEFAULT_ARTIFACTS, SimilarityEngine

ROOT = Path(__file__).resolve().parent.parent
PROCESSED = ROOT / "data" / "processed"
CLUSTERS_PATH = PROCESSED / "product_clusters.parquet"
CLUSTERS_JSON = PROCESSED / "clusters.json"

SEED = 42
N_SVD = 50
K_RANGE = range(4, 16)
DEFAULT_K = 10
BLOCK_WEIGHTS = {"ingredients": 0.60, "highlights": 0.25, "price": 0.10, "quality": 0.05}

# Flag name -> Sephora highlight strings that set it. Several near-duplicates are
# merged ("Clean at Sephora" / "Clean + Planet Positive").
HIGHLIGHT_FLAGS: dict[str, tuple[str, ...]] = {
    "fragrance_free": ("Fragrance Free",),
    "vegan": ("Vegan",),
    "clean": ("Clean at Sephora", "Clean + Planet Positive"),
    "cruelty_free": ("Cruelty-Free",),
    "hydrating": ("Hydrating", "Plumping", "Hyaluronic Acid"),
    "for_dryness": ("Good for: Dryness", "Best for Dry Skin", "Best for Dry, Combo, Normal Skin"),
    "for_oiliness": ("Best for Oily, Combo, Normal Skin", "Best for Oily Skin", "Oil Free"),
    "for_acne": ("Good for: Acne/Blemishes",),
    "for_pores": ("Good for: Pores",),
    "anti_aging": ("Good for: Anti-Aging", "Good for: Loss of firmness"),
    "brightening": ("Good for: Dullness/Uneven Texture", "Good for: Dark spots"),
    "for_redness": ("Good for: Redness",),
    "spf": ("SPF", "Reef Safe SPF"),
}
FLAG_LABELS = {
    "fragrance_free": "Fragrance free", "vegan": "Vegan", "clean": "Clean at Sephora",
    "cruelty_free": "Cruelty-free", "hydrating": "Hydrating", "for_dryness": "For dryness",
    "for_oiliness": "For oily skin", "for_acne": "For acne", "for_pores": "For pores",
    "anti_aging": "Anti-aging", "brightening": "Brightening", "for_redness": "For redness",
    "spf": "SPF",
}

# --------------------------------------------------------------------------
# Features
# --------------------------------------------------------------------------

def highlight_flags(highlights: pd.Series) -> pd.DataFrame:
    """Binary flag columns from highlights_list (numpy arrays / lists / None)."""
    sets = [set(h) if h is not None else set() for h in highlights]
    return pd.DataFrame(
        {flag: [int(any(s in hs for s in strings)) for hs in sets]
         for flag, strings in HIGHLIGHT_FLAGS.items()},
        index=highlights.index,
    )


def product_table(engine: SimilarityEngine, processed: Path = PROCESSED) -> pd.DataFrame:
    """One row per engine product (same order as engine.X) with the raw inputs."""
    products = pd.read_parquet(processed / "products_clean.parquet").set_index("product_id")
    stats = pd.read_parquet(processed / "product_review_stats.parquet").set_index("product_id")
    sent_path = processed / "product_sentiment.parquet"
    sent = (pd.read_parquet(sent_path).set_index("product_id")
            if sent_path.exists() else pd.DataFrame(columns=["sentiment_score"]))

    t = engine.index[["product_id", "product_name", "brand_name", "price_usd", "price_per_ml",
                      "secondary_category", "tertiary_category"]].copy()
    pid = t["product_id"]
    t["highlights_list"] = pid.map(products["highlights_list"]).values
    t["n_ingredients"] = pid.map(products["n_ingredients"]).values
    t["sephora_rating"] = pid.map(products["rating"]).values
    t["avg_rating"] = pid.map(stats["avg_rating"]).values
    t["review_count"] = pid.map(stats["review_count"]).fillna(0).values
    t["sentiment_score"] = pid.map(sent["sentiment_score"]).values
    return t.reset_index(drop=True)


def _scale_block(block: np.ndarray, weight: float) -> np.ndarray:
    """Rescale so the block's total variance (sum of column variances) == weight."""
    block = block - block.mean(axis=0)
    total = block.var(axis=0).sum()
    return block * np.sqrt(weight / total) if total > 0 else block


def _standardize(a: np.ndarray) -> np.ndarray:
    sd = a.std(axis=0)
    sd[sd == 0] = 1.0
    return (a - a.mean(axis=0)) / sd


def build_features(engine: SimilarityEngine, table: pd.DataFrame, n_svd: int = N_SVD,
                   weights: dict[str, float] = BLOCK_WEIGHTS, seed: int = SEED):
    """Return (X, info): X is the weighted feature matrix (rows = table rows).

    info holds the fitted SVD, its explained variance, the flag frame and the
    imputation counts, for reporting.
    """
    n_svd = min(n_svd, engine.X.shape[1] - 1, engine.X.shape[0] - 1)
    svd = TruncatedSVD(n_components=n_svd, random_state=seed)
    # Standard LSA step: re-normalize rows after SVD so products are compared by
    # the *direction* of their ingredient profile (like cosine similarity), not by
    # how much of their TF-IDF mass the 50 components happened to capture.
    ing = normalize(svd.fit_transform(engine.X))

    flags = highlight_flags(table["highlights_list"])
    log_price = np.log(table["price_usd"].clip(lower=1)).to_numpy()[:, None]

    # Quality: 35 products have no reviews. Fall back to Sephora's listed rating,
    # then to the median (sentiment only has the median fallback).
    rating = table["avg_rating"].fillna(table["sephora_rating"])
    n_imputed = {"avg_rating": int(rating.isna().sum()),
                 "sentiment_score": int(table["sentiment_score"].isna().sum())}
    rating = rating.fillna(rating.median())
    sentiment = table["sentiment_score"].fillna(table["sentiment_score"].median())
    quality = np.column_stack([rating, sentiment]).astype(float)

    blocks = {
        "ingredients": ing,  # keep relative component variances
        "highlights": _standardize(flags.to_numpy(float)),
        "price": _standardize(log_price),
        "quality": _standardize(quality),
    }
    scaled = [_scale_block(blocks[name], w) for name, w in weights.items() if w > 0]
    X = np.hstack(scaled).astype(np.float64)
    info = {
        "svd": svd,
        "svd_explained_variance": float(svd.explained_variance_ratio_.sum()),
        "n_svd": n_svd,
        "flags": flags,
        "n_imputed": n_imputed,
        "weights": dict(weights),
    }
    return X, info


# --------------------------------------------------------------------------
# Choosing k
# --------------------------------------------------------------------------

def fit_kmeans(X: np.ndarray, k: int, seed: int = SEED) -> KMeans:
    return KMeans(n_clusters=k, n_init=20, random_state=seed).fit(X)


def k_sweep(X: np.ndarray, ks=K_RANGE, seed: int = SEED) -> pd.DataFrame:
    """Inertia (elbow) and silhouette score for each k."""
    rows = []
    for k in ks:
        km = fit_kmeans(X, k, seed)
        sizes = np.bincount(km.labels_)
        rows.append({"k": k, "inertia": km.inertia_,
                     "silhouette": silhouette_score(X, km.labels_, random_state=seed),
                     "smallest_cluster": int(sizes.min()), "largest_cluster": int(sizes.max())})
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------
# Describing clusters
# --------------------------------------------------------------------------

def distinctive_ingredients(engine: SimilarityEngine, labels: np.ndarray, cluster: int,
                            top: int = 8, min_share: float = 0.15) -> list[dict]:
    """Ingredients most over-represented in a cluster vs all products.

    lift = share of cluster products containing it / share of all products.
    Only ingredients in at least `min_share` of the cluster count (so a lift of
    20 from 2 products doesn't win). Ranked by share * log(lift).
    """
    present = (engine.X > 0).astype(np.float32).tocsc()
    overall = np.asarray(present.mean(axis=0)).ravel()
    inside = np.asarray(present[labels == cluster].mean(axis=0)).ravel()
    with np.errstate(divide="ignore", invalid="ignore"):
        lift = np.where(overall > 0, inside / overall, 0)
    score = np.where((inside >= min_share) & (lift > 1), inside * np.log(np.maximum(lift, 1e-9)), -np.inf)
    order = np.argsort(-score)[:top]
    return [{"ingredient": str(engine.features[j]), "share": round(float(inside[j]), 3),
             "lift": round(float(lift[j]), 2)} for j in order if np.isfinite(score[j])]


def describe_clusters(engine: SimilarityEngine, table: pd.DataFrame, flags: pd.DataFrame,
                      labels: np.ndarray) -> list[dict]:
    """Evidence per cluster: size, ingredients, categories, price, quality, highlights."""
    overall_flags = flags.mean()
    out = []
    for c in sorted(np.unique(labels)):
        m = labels == c
        t = table[m]
        f = flags[m].mean()
        lift = (f / overall_flags.replace(0, np.nan)).fillna(0)
        common = (f[f >= 0.25].sort_values(ascending=False))
        no_highlights = t["highlights_list"].apply(lambda h: h is None or len(h) == 0).mean()
        out.append({
            "id": int(c),
            "size": int(m.sum()),
            "top_ingredients": distinctive_ingredients(engine, labels, c),
            "top_categories": {k: round(float(v), 3) for k, v in
                               t["secondary_category"].value_counts(normalize=True).head(3).items()},
            "top_subcategories": {k: round(float(v), 3) for k, v in
                                  t["tertiary_category"].value_counts(normalize=True).head(3).items()},
            "median_price": round(float(t["price_usd"].median()), 2),
            "median_price_per_ml": (round(float(t["price_per_ml"].median()), 2)
                                    if t["price_per_ml"].notna().any() else None),
            "avg_sentiment": round(float(t["sentiment_score"].mean()), 3),
            "avg_rating": round(float(t["avg_rating"].mean()), 2),
            "common_highlights": {FLAG_LABELS[k]: round(float(v), 3) for k, v in common.items()},
            "pct_no_highlights": round(float(no_highlights), 3),
            "distinctive_highlights": {FLAG_LABELS[k]: round(float(lift[k]), 2) for k in
                                       lift[(lift >= 1.5) & (f >= 0.1)].sort_values(ascending=False).index[:4]},
            "example_products": [f"{b} — {n}" for b, n in
                                 t.sort_values("review_count", ascending=False)
                                  [["brand_name", "product_name"]].head(4).itertuples(index=False)],
        })
    return out


def print_descriptions(desc: list[dict]) -> None:
    for d in desc:
        print(f"\n--- cluster {d['id']}  ({d['size']} products) "
              f"{d.get('name', '')}")
        print("  ingredients:", ", ".join(f"{i['ingredient']} ({i['share']:.0%}, x{i['lift']})"
                                         for i in d["top_ingredients"]))
        print("  categories: ", ", ".join(f"{k} {v:.0%}" for k, v in d["top_categories"].items()),
              "|", ", ".join(f"{k} {v:.0%}" for k, v in d["top_subcategories"].items()))
        print(f"  median price ${d['median_price']:.0f}  "
              f"(${d['median_price_per_ml']}/mL)  sentiment {d['avg_sentiment']:.2f}  "
              f"rating {d['avg_rating']:.2f}")
        print("  highlights:  ", ", ".join(f"{k} {v:.0%}" for k, v in d["common_highlights"].items()))
        print("  distinctive: ", ", ".join(f"{k} x{v}" for k, v in d["distinctive_highlights"].items()))
        print("  examples:    ", "; ".join(d["example_products"]))


# --------------------------------------------------------------------------
# Naming: rules over the evidence, so names survive re-runs that permute ids
# --------------------------------------------------------------------------

def _has(d: dict, *ingredients: str, min_share: float = 0.3) -> bool:
    shares = {i["ingredient"]: i["share"] for i in d["top_ingredients"]}
    return any(shares.get(i, 0) >= min_share for i in ingredients)


def _cat(d: dict, name: str, min_share: float = 0.4) -> bool:
    return d["top_categories"].get(name, 0) >= min_share or d["top_subcategories"].get(name, 0) >= min_share


VITAMIN_C = ("tetrahexyldecyl ascorbate", "ascorbic acid", "l-ascorbic acid", "3-o-ethyl ascorbic acid",
             "ethyl ascorbic acid", "ascorbyl glucoside", "magnesium ascorbyl phosphate",
             "sodium ascorbyl phosphate")
PLANT_OILS = ("helianthus annuus seed oil", "simmondsia chinensis seed oil", "squalane", "shea butter")

# (name, description, rule). Written after reading describe_clusters() output for
# k = 10 (notebooks/04_clusters_and_ratings.ipynb). Rules test the evidence, not the
# cluster id, so names stay attached to the right group if ids get permuted.
# Order matters: specific actives first, then price tiers, then the broad groups.
NAMING_RULES: list[tuple[str, str, callable]] = [
    ("Sunscreens & SPF",
     "Face and body sunscreens plus SPF moisturizers, built on chemical and mineral UV filters.",
     lambda d: d["common_highlights"].get("SPF", 0) >= 0.5 or _cat(d, "Sunscreen", 0.5)),
    ("BHA Acne & Pore Care",
     "Salicylic-acid cleansers, toners and spot treatments for oily, acne-prone skin and pores.",
     lambda d: _has(d, "salicylic acid", min_share=0.5)),
    ("AHA Exfoliants",
     "Lactic and glycolic acid peels, serums and pads for brightness and smoother texture.",
     lambda d: _has(d, "lactic acid", "glycolic acid", min_share=0.5)),
    ("Vitamin C Antioxidants",
     "Vitamin C (mostly tetrahexyldecyl ascorbate) serums, eye creams and moisturizers with antioxidants.",
     lambda d: _has(d, *VITAMIN_C, min_share=0.5)),
    ("Niacinamide Hydrators",
     "Serums and moisturizers built around niacinamide, often with panthenol and hyaluronic acid.",
     lambda d: _has(d, "niacinamide", min_share=0.7)),
    ("Tinted & Illuminating",
     "Formulas with titanium dioxide, mica and iron oxides: tinted, color-correcting or glow-giving.",
     lambda d: _has(d, "titanium dioxide", min_share=0.6) and _has(d, "mica", "iron oxides")),
    ("Luxury Anti-Aging",
     "Premium creams, serums and essences (median around $100) focused on firmness and wrinkles.",
     lambda d: d["median_price"] >= 80),
    ("Budget Basics",
     "Low-cost serums, cleansers, masks and balms (median around $12), e.g. The Ordinary.",
     lambda d: d["median_price"] <= 20),
    ("Clean Plant-Oil Hydrators",
     "Clean, often vegan moisturizers, oils and cleansing balms rich in plant oils, for dry skin.",
     lambda d: d["common_highlights"].get("Clean at Sephora", 0) >= 0.6
     and _has(d, *PLANT_OILS, min_share=0.15)),
    ("Classic Everyday Formulas",
     "Mainstream cleansers and moisturizers with few listed claims and the most mixed reviews.",
     lambda d: d["pct_no_highlights"] >= 0.3),
]


def name_clusters(desc: list[dict]) -> list[dict]:
    """Attach name + description using NAMING_RULES (first matching rule wins,
    each rule used once). Unmatched clusters get a generic name from their top
    category, so a re-run with different data never crashes."""
    used = set()
    for d in desc:
        for name, text, rule in NAMING_RULES:
            if name not in used and rule(d):
                d["name"], d["description"] = name, text
                used.add(name)
                break
        else:
            cat = next(iter(d["top_categories"]), "Mixed")
            d["name"] = f"{cat} (cluster {d['id']})"
            d["description"] = f"Mostly {cat.lower()}; median price ${d['median_price']:.0f}."
    return desc


# --------------------------------------------------------------------------
# 2D map
# --------------------------------------------------------------------------

def project_2d(X: np.ndarray, method: str = "tsne", seed: int = SEED) -> np.ndarray:
    if method == "pca":
        return PCA(n_components=2, random_state=seed).fit_transform(X)
    return TSNE(n_components=2, perplexity=30, init="pca", random_state=seed).fit_transform(X)


def neighbor_agreement(xy: np.ndarray, labels: np.ndarray, k: int = 10) -> float:
    """Share of each product's k nearest neighbours (on the map) in its own cluster.

    Better than a 2D silhouette for judging a map: t-SNE keeps neighbourhoods but
    distorts global distances, which silhouette punishes.
    """
    nn = NearestNeighbors(n_neighbors=k + 1).fit(xy)
    _, idx = nn.kneighbors(xy)
    return float((labels[idx[:, 1:]] == labels[:, None]).mean())


# --------------------------------------------------------------------------
# Script
# --------------------------------------------------------------------------

def run(k: int = DEFAULT_K, processed: Path = PROCESSED, art_dir: Path = DEFAULT_ARTIFACTS,
        sweep: bool = True, map_method: str = "auto") -> dict:
    engine = SimilarityEngine.load(art_dir, sentiment_path=None)
    table = product_table(engine, processed)
    X, info = build_features(engine, table)
    print(f"Products: {len(table):,}   features: {X.shape[1]}")
    print(f"TruncatedSVD: {info['n_svd']} components explain "
          f"{info['svd_explained_variance']:.1%} of TF-IDF variance")
    print(f"Imputed: {info['n_imputed']}   block weights: {info['weights']}")

    result = {"info": info, "table": table, "X": X}
    if sweep:
        sw = k_sweep(X)
        print("\nk sweep:\n" + sw.to_string(index=False, float_format=lambda v: f"{v:.3f}"))
        result["sweep"] = sw

    km = fit_kmeans(X, k)
    labels = km.labels_
    desc = name_clusters(describe_clusters(engine, table, info["flags"], labels))
    print_descriptions(desc)

    maps = {}
    print(f"\n10-NN cluster agreement in the full feature space: {neighbor_agreement(X, labels):.1%}")
    for method in (["pca", "tsne"] if map_method == "auto" else [map_method]):
        xy = project_2d(X, method)
        maps[method] = (xy, neighbor_agreement(xy, labels))
        print(f"2D map {method}: 10-NN cluster agreement = {maps[method][1]:.1%}")
    # PCA is simpler and keeps global distances, so use t-SNE only if it keeps
    # clusters together clearly better (+10 points of neighbour agreement).
    chosen = map_method if map_method != "auto" else (
        "tsne" if maps["tsne"][1] > maps["pca"][1] + 0.10 else "pca")
    xy = maps[chosen][0]
    print(f"Using {chosen} for the map")

    out = pd.DataFrame({"product_id": table["product_id"], "cluster_id": labels.astype(int),
                        "x": xy[:, 0].astype(np.float32), "y": xy[:, 1].astype(np.float32)})
    out.to_parquet(processed / CLUSTERS_PATH.name, index=False)
    payload = {
        "k": k,
        "map_method": chosen,
        "n_products": int(len(out)),
        "features": {
            "svd_components": info["n_svd"],
            "svd_explained_variance": round(info["svd_explained_variance"], 4),
            "block_weights": info["weights"],
            "highlight_flags": list(HIGHLIGHT_FLAGS),
        },
        "silhouette": round(float(silhouette_score(X, labels, random_state=SEED)), 4),
        "map_neighbor_agreement": round(maps[chosen][1], 4),
        "clusters": desc,
    }
    (processed / CLUSTERS_JSON.name).write_text(json.dumps(payload, indent=2, ensure_ascii=False))
    print(f"\nWrote {processed / CLUSTERS_PATH.name} and {processed / CLUSTERS_JSON.name}")
    result.update(labels=labels, desc=desc, xy=xy, maps=maps, map_method=chosen, kmeans=km)
    return result


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--k", type=int, default=DEFAULT_K)
    ap.add_argument("--no-sweep", action="store_true", help="skip the k = 4..15 sweep")
    ap.add_argument("--map", choices=["auto", "pca", "tsne"], default="auto")
    args = ap.parse_args()
    run(k=args.k, sweep=not args.no_sweep, map_method=args.map)


if __name__ == "__main__":
    main()
