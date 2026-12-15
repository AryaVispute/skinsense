"""What drives a product's average rating? Gradient boosting + permutation importance.

Usage:  python ml/ratings_model.py

Writes data/processed/insights.json: CV metrics for three models, the top 10
features by permutation importance, importance by feature group, and short
plain-English findings for the UI.

Target and leakage
------------------
Target = product avg_rating (mean stars of its reviews), products with >= 20 reviews.
No feature may be computed from review ratings or review text sentiment: sentiment
is ~the same signal as the stars (r = 0.86), so a model using it would "predict" the
rating from the rating and tell us nothing about *why* products are rated well.
For the same reason cluster_id comes from a re-fit of the clustering *without* its
quality block (sentiment + avg_rating), and Sephora's listed rating and the
"Community Favorite" highlight (awarded from ratings) are left out.

Models
------
* baseline: always predicts the training mean (R² = 0 by definition).
* Ridge: linear regression with an L2 penalty, a simple, readable reference.
* HistGradientBoostingRegressor: an ensemble of small decision trees, each fixing
  the previous ones' errors. It captures non-linear effects (e.g. ratings rising
  with price only up to a point) and interactions that Ridge can't.
5-fold cross-validation, grouped by variant_key so size variants of one product
never sit on both sides of a split.

Importance
----------
Permutation importance: shuffle one feature (or a group of features) in the
held-out fold and measure how much R² drops. Done out-of-fold, so it reflects
what the model *generalizes*, not what it memorized.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import RidgeCV
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

try:
    from ml import clustering
    from ml.similarity import DEFAULT_ARTIFACTS, HERO_ACTIVES, SUPPORTING_ACTIVES, SimilarityEngine
except ModuleNotFoundError:  # pragma: no cover - run as a script
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from ml import clustering
    from ml.similarity import DEFAULT_ARTIFACTS, HERO_ACTIVES, SUPPORTING_ACTIVES, SimilarityEngine

ROOT = Path(__file__).resolve().parent.parent
PROCESSED = ROOT / "data" / "processed"
INSIGHTS_PATH = PROCESSED / "insights.json"

SEED = 42
MIN_REVIEWS = 20
N_SPLITS = 5
N_REPEATS = 10

FLAGS = list(clustering.HIGHLIGHT_FLAGS)
NUMERIC = ["log_price", "log_price_per_ml", "log_loves", "loves_per_dollar", "log_review_count",
           "avg_helpfulness", "n_ingredients", "n_hero_actives", "n_supporting_actives",
           "log_brand_size"] + FLAGS
CATEGORICAL = ["secondary_category", "cluster_id"]
FEATURES = NUMERIC + CATEGORICAL
# Features computed from reviews (but not from their stars). Review helpfulness is
# borderline: at the review level, 5-star reviews get more "helpful" votes (0.81) than
# 1-star ones (0.65). The model is therefore also evaluated without these, as a check
# on how much the label/listing alone explains.
REVIEW_DERIVED = ["log_review_count", "avg_helpfulness"]
PRODUCT_FACTS = [f for f in FEATURES if f not in REVIEW_DERIVED]

FEATURE_GROUPS: dict[str, list[str]] = {
    "price": ["log_price", "log_price_per_ml"],
    "popularity & value": ["log_loves", "loves_per_dollar", "log_review_count", "avg_helpfulness"],
    "ingredients": ["n_ingredients", "n_hero_actives", "n_supporting_actives"],
    "highlights": FLAGS,
    "category": ["secondary_category"],
    "product type (cluster)": ["cluster_id"],
    "brand": ["log_brand_size"],
}
FEATURE_LABELS = {
    "log_price": "Price", "log_price_per_ml": "Price per mL", "log_loves": "Loves (favorites)",
    "loves_per_dollar": "Loves per dollar (value)", "log_review_count": "Number of reviews",
    "avg_helpfulness": "Review helpfulness", "n_ingredients": "Number of ingredients",
    "n_hero_actives": "Key actives (count)", "n_supporting_actives": "Supporting actives (count)",
    "log_brand_size": "Brand size (products)", "secondary_category": "Category",
    "cluster_id": "Product cluster",
    **{f: f"Highlight: {clustering.FLAG_LABELS[f]}" for f in FLAGS},
}


# --------------------------------------------------------------------------
# Data
# --------------------------------------------------------------------------

def leak_free_clusters(engine: SimilarityEngine, table: pd.DataFrame,
                       k: int = clustering.DEFAULT_K) -> np.ndarray:
    """Cluster labels from the clustering pipeline with the quality block removed."""
    weights = {**clustering.BLOCK_WEIGHTS, "quality": 0.0}
    X, _ = clustering.build_features(engine, table, weights=weights)
    return clustering.fit_kmeans(X, k).labels_


def build_dataset(processed: Path = PROCESSED, art_dir: Path = DEFAULT_ARTIFACTS,
                  min_reviews: int = MIN_REVIEWS) -> pd.DataFrame:
    """One row per recommendable product with >= min_reviews reviews: features + target."""
    engine = SimilarityEngine.load(art_dir, sentiment_path=None)
    table = clustering.product_table(engine, processed)
    table["cluster_id"] = leak_free_clusters(engine, table)

    products = pd.read_parquet(processed / "products_clean.parquet")
    p = products.set_index("product_id")
    stats = pd.read_parquet(processed / "product_review_stats.parquet").set_index("product_id")
    helpful = (pd.read_parquet(processed / "reviews_clean.parquet", columns=["product_id", "helpfulness"])
               .groupby("product_id")["helpfulness"].mean())
    brand_size = products["brand_name"].value_counts()

    df = table[["product_id", "product_name", "brand_name", "price_usd", "price_per_ml",
                "secondary_category", "n_ingredients", "cluster_id"]].copy()
    pid = df["product_id"]
    loves = pid.map(p["loves_count"]).astype(float)
    df["log_price"] = np.log(df["price_usd"].clip(lower=1))
    df["log_price_per_ml"] = np.log(df["price_per_ml"].where(df["price_per_ml"] > 0))
    df["log_loves"] = np.log1p(loves)
    df["loves_per_dollar"] = np.log1p(loves / df["price_usd"].clip(lower=1))
    df["review_count"] = pid.map(stats["review_count"]).fillna(0)
    df["log_review_count"] = np.log1p(df["review_count"])
    df["avg_helpfulness"] = pid.map(helpful)
    ings = pid.map(p["ingredients_list"])
    df["n_hero_actives"] = [len(set(i) & HERO_ACTIVES) for i in ings]
    df["n_supporting_actives"] = [len(set(i) & SUPPORTING_ACTIVES) for i in ings]
    df["log_brand_size"] = np.log(df["brand_name"].map(brand_size).astype(float))
    df = pd.concat([df, clustering.highlight_flags(table["highlights_list"])], axis=1)
    df["secondary_category"] = df["secondary_category"].fillna("Other").astype(str)
    df["cluster_id"] = df["cluster_id"].astype(str)
    df["variant_key"] = pid.map(engine.index.set_index("product_id")["variant_key"])
    df["avg_rating"] = pid.map(stats["avg_rating"])

    df = df[df["review_count"] >= min_reviews].reset_index(drop=True)
    return df


# --------------------------------------------------------------------------
# Models
# --------------------------------------------------------------------------

def _preprocessor(features: list[str], scale: bool) -> ColumnTransformer:
    num_steps = [SimpleImputer(strategy="median", add_indicator=True)]
    if scale:
        num_steps.append(StandardScaler())
    return ColumnTransformer([
        ("num", make_pipeline(*num_steps), [f for f in features if f in NUMERIC]),
        ("cat", OneHotEncoder(handle_unknown="ignore", min_frequency=5),
         [f for f in features if f in CATEGORICAL]),
    ])


def make_models(features: list[str] = FEATURES, seed: int = SEED) -> dict[str, Pipeline]:
    return {
        "baseline (mean)": Pipeline([("model", DummyRegressor(strategy="mean"))]),
        "ridge": Pipeline([("prep", _preprocessor(features, scale=True)),
                           ("model", RidgeCV(alphas=np.logspace(-2, 3, 20)))]),
        "gradient boosting": Pipeline([
            ("prep", _preprocessor(features, scale=False)),
            ("model", HistGradientBoostingRegressor(
                learning_rate=0.05, max_iter=300, max_leaf_nodes=15, min_samples_leaf=20,
                l2_regularization=1.0, random_state=seed)),
        ]),
    }


def cv_splits(df: pd.DataFrame, n_splits: int = N_SPLITS, seed: int = SEED):
    return list(GroupKFold(n_splits=n_splits, shuffle=True, random_state=seed)
                .split(df, groups=df["variant_key"].fillna(df["product_id"])))


def permutation_drop(model, X: pd.DataFrame, y: np.ndarray, groups: dict[str, list[str]],
                     n_repeats: int = N_REPEATS, seed: int = SEED) -> dict[str, float]:
    """Mean drop in R² when each group's columns are shuffled together (same row order)."""
    rng = np.random.default_rng(seed)
    base = r2_score(y, model.predict(X))
    out = {}
    for name, cols in groups.items():
        cols = [c for c in cols if c in X.columns]
        if not cols:
            continue
        drops = []
        for _ in range(n_repeats):
            Xp = X.copy()
            perm = rng.permutation(len(X))
            Xp[cols] = X[cols].to_numpy()[perm]
            drops.append(base - r2_score(y, model.predict(Xp)))
        out[name] = float(np.mean(drops))
    return out


def evaluate(df: pd.DataFrame, features: list[str] = FEATURES, seed: int = SEED,
             n_repeats: int = N_REPEATS, importance: bool = True) -> dict:
    """5-fold CV metrics for every model + out-of-fold permutation importance (GB)."""
    X, y = df[features], df["avg_rating"].to_numpy()
    splits = cv_splits(df, seed=seed)
    metrics = {name: {"mae": [], "r2": []} for name in make_models(features, seed)}
    oof = np.zeros(len(df))
    feat_imp, group_imp = [], []
    for train, test in splits:
        for name, model in make_models(features, seed).items():
            model.fit(X.iloc[train], y[train])
            pred = model.predict(X.iloc[test])
            metrics[name]["mae"].append(mean_absolute_error(y[test], pred))
            metrics[name]["r2"].append(r2_score(y[test], pred))
            if name == "gradient boosting":
                oof[test] = pred
                if not importance:
                    continue
                Xt = X.iloc[test].reset_index(drop=True)
                feat_imp.append(permutation_drop(model, Xt, y[test], {f: [f] for f in features},
                                                 n_repeats, seed))
                group_imp.append(permutation_drop(model, Xt, y[test], FEATURE_GROUPS, n_repeats, seed))
    summary = {name: {"mae": float(np.mean(m["mae"])), "mae_std": float(np.std(m["mae"])),
                      "r2": float(np.mean(m["r2"])), "r2_std": float(np.std(m["r2"]))}
               for name, m in metrics.items()}
    return {
        "metrics": summary,
        "feature_importance": (pd.DataFrame(feat_imp).mean().sort_values(ascending=False)
                               if feat_imp else None),
        "group_importance": (pd.DataFrame(group_imp).mean().sort_values(ascending=False)
                             if group_imp else None),
        "oof_pred": oof,
    }


def as_percent(imp: pd.Series) -> pd.Series:
    """Share of the total positive R² drop (negative = noise, counted as 0)."""
    pos = imp.clip(lower=0)
    return (pos / pos.sum() * 100) if pos.sum() > 0 else pos


# --------------------------------------------------------------------------
# Findings: facts computed from the data, so the text stays true after re-runs
# --------------------------------------------------------------------------

def _quartile_means(df: pd.DataFrame, col: str) -> pd.Series:
    q = pd.qcut(df[col].rank(method="first"), 4, labels=["Q1", "Q2", "Q3", "Q4"])
    return df.groupby(q, observed=True)["avg_rating"].mean()


def _hi_lo(a: float, b: float) -> str:
    return "higher" if a > b else "lower"


def flag_effects(df: pd.DataFrame, min_n: int = 50) -> pd.Series:
    """Mean rating with the highlight minus without it (flags on >= min_n products)."""
    eff = {f: df.loc[df[f] == 1, "avg_rating"].mean() - df.loc[df[f] == 0, "avg_rating"].mean()
           for f in FLAGS if df[f].sum() >= min_n}
    return pd.Series(eff).sort_values(ascending=False)


def findings(df: pd.DataFrame, res: dict, facts_only: dict | None = None) -> list[str]:
    """3-5 plain-English sentences. Directions are read from the data, never assumed."""
    m = res["metrics"]
    gb, base = m["gradient boosting"], m["baseline (mean)"]
    groups = as_percent(res["group_importance"])
    out = [
        f"Ratings are hard to predict: the gradient boosting model explains "
        f"{gb['r2']:.0%} of the differences between products (typical error {gb['mae']:.2f} stars, vs "
        f"{base['mae']:.2f} when always guessing the average). Most of what makes a product "
        f"well loved isn't visible on the listing."
    ]
    drivers = (f"The strongest signals are {groups.index[0]} ({groups.iloc[0]:.0f}% of importance) "
               f"and {groups.index[1]} ({groups.iloc[1]:.0f}%)")
    rc = _quartile_means(df, "log_review_count")
    if groups.index[0] == "popularity & value":
        drivers += (f"; mostly because products with few reviews rate lower "
                    f"({rc['Q1']:.2f}★ for the least-reviewed quarter vs {rc[['Q2', 'Q3', 'Q4']].mean():.2f}★ "
                    f"for the rest)")
    if facts_only is not None:
        best = max(r["r2"] for r in facts_only.values())
        drivers += (f". Using only label and listing facts (no review-based features) the best "
                    f"model explains {best:.0%}")
    out.append(drivers + ".")

    price = _quartile_means(df, "log_price")
    out.append(f"Pricier products rate {_hi_lo(price['Q4'], price['Q1'])}: the most expensive quarter "
               f"averages {price['Q4']:.2f}★ vs {price['Q1']:.2f}★ for the cheapest.")
    brand = _quartile_means(df, "log_brand_size")
    out.append(f"Products from brands with few skincare products rate {_hi_lo(brand['Q1'], brand['Q4'])} "
               f"({brand['Q1']:.2f}★) than those from the biggest brands ({brand['Q4']:.2f}★).")
    cat = df.groupby("secondary_category")["avg_rating"].agg(["mean", "size"])
    cat = cat[cat["size"] >= 30].sort_values("mean")
    eff = flag_effects(df)
    out.append(f"{cat.index[-1]} rate highest ({cat['mean'].iloc[-1]:.2f}★) and {cat.index[0]} lowest "
               f"({cat['mean'].iloc[0]:.2f}★). Products tagged "
               f"\"{clustering.FLAG_LABELS[eff.index[0]]}\" average {eff.iloc[0]:+.2f}★ vs untagged ones, "
               f"\"{clustering.FLAG_LABELS[eff.index[-1]]}\" {eff.iloc[-1]:+.2f}★.")
    return out


# --------------------------------------------------------------------------
# Script
# --------------------------------------------------------------------------

def build_insights(df: pd.DataFrame, res: dict, facts_only: dict | None = None) -> dict:
    feat_pct = as_percent(res["feature_importance"])
    group_pct = as_percent(res["group_importance"])
    return {
        "target": "avg_rating",
        "min_reviews": MIN_REVIEWS,
        "n_products": int(len(df)),
        "target_mean": round(float(df["avg_rating"].mean()), 3),
        "target_std": round(float(df["avg_rating"].std()), 3),
        "cv": f"{N_SPLITS}-fold GroupKFold by product variant",
        "metrics": {k: {kk: round(vv, 4) for kk, vv in v.items()} for k, v in res["metrics"].items()},
        "metrics_product_facts_only": ({k: {kk: round(vv, 4) for kk, vv in v.items()}
                                        for k, v in facts_only.items()} if facts_only else None),
        "review_derived_features": REVIEW_DERIVED,
        "top_features": [
            {"feature": f, "label": FEATURE_LABELS[f], "importance_pct": round(float(feat_pct[f]), 1),
             "r2_drop": round(float(res["feature_importance"][f]), 4)}
            for f in feat_pct.sort_values(ascending=False).index[:10]
        ],
        "group_importance": [
            {"group": g, "importance_pct": round(float(group_pct[g]), 1),
             "r2_drop": round(float(res["group_importance"][g]), 4)}
            for g in group_pct.sort_values(ascending=False).index
        ],
        "highlight_effects": {f: round(float(v), 3) for f, v in flag_effects(df).items()},
        "findings": findings(df, res, facts_only),
    }


def run(processed: Path = PROCESSED, art_dir: Path = DEFAULT_ARTIFACTS) -> dict:
    df = build_dataset(processed, art_dir)
    print(f"Products with >= {MIN_REVIEWS} reviews: {len(df):,}  "
          f"(avg_rating mean {df['avg_rating'].mean():.2f}, std {df['avg_rating'].std():.2f})")
    res = evaluate(df)
    facts = evaluate(df, PRODUCT_FACTS, importance=False)["metrics"]
    for title, metrics in (("all features", res["metrics"]),
                           (f"product facts only, without {REVIEW_DERIVED}", facts)):
        print(f"\n5-fold CV, grouped by product variant ({title}):")
        for name, m in metrics.items():
            print(f"  {name:18s} MAE {m['mae']:.3f} ± {m['mae_std']:.3f}   "
                  f"R² {m['r2']:.3f} ± {m['r2_std']:.3f}")
    insights = build_insights(df, res, facts)
    print("\nTop features (permutation importance, gradient boosting, out-of-fold):")
    for f in insights["top_features"]:
        print(f"  {f['label']:32s} {f['importance_pct']:5.1f}%  (R² drop {f['r2_drop']:.4f})")
    print("\nGrouped importance:")
    for g in insights["group_importance"]:
        print(f"  {g['group']:24s} {g['importance_pct']:5.1f}%  (R² drop {g['r2_drop']:.4f})")
    print("\nFindings:")
    for s in insights["findings"]:
        print("  -", s)
    (processed / INSIGHTS_PATH.name).write_text(json.dumps(insights, indent=2, ensure_ascii=False))
    print(f"\nWrote {processed / INSIGHTS_PATH.name}")
    return {"df": df, "res": res, "insights": insights}


def main() -> None:
    argparse.ArgumentParser(description=__doc__,
                            formatter_class=argparse.RawDescriptionHelpFormatter).parse_args()
    run()


if __name__ == "__main__":
    main()
