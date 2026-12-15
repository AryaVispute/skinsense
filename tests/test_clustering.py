import json

import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import adjusted_rand_score

from ml import clustering as C
from ml.similarity import SimilarityEngine

BASE = ["water", "glycerin", "butylene glycol", "phenoxyethanol"]
GROUPS = {
    # name: (ingredients, price, highlights)
    "retinol": (BASE + ["retinol", "squalane", "tocopherol"], 80.0, ["Good for: Anti-Aging", "Vegan"]),
    "spf": (["zinc oxide", "titanium dioxide", "water", "silica", "dimethicone"], 35.0, ["SPF"]),
    "bha": (BASE + ["salicylic acid", "sodium cocoyl isethionate", "kaolin"], 20.0,
            ["Good for: Acne/Blemishes", "Good for: Pores", "Oil Free"]),
}
EXTRAS = ["allantoin", "panthenol", "aloe barbadensis leaf juice", "caffeine", "citric acid"]


@pytest.fixture(scope="module")
def synthetic():
    rng = np.random.default_rng(0)
    rows, truth = [], []
    for g, (ings, price, hl) in GROUPS.items():
        for i in range(12):
            extra = list(rng.choice(EXTRAS, size=2, replace=False))
            rows.append({
                "product_id": f"{g}{i}", "product_name": f"{g} product {i}", "brand_name": f"B{i % 5}",
                "price_usd": price * rng.uniform(0.8, 1.2), "size": "1 oz/ 30 mL",
                "secondary_category": g, "tertiary_category": g,
                "ingredients_text": " | ".join(ings + extra),
            })
            truth.append(g)
    products = pd.DataFrame(rows)
    engine = SimilarityEngine.fit(products)
    table = engine.index[["product_id", "product_name", "brand_name", "price_usd", "price_per_ml",
                          "secondary_category", "tertiary_category"]].copy()
    table["highlights_list"] = [np.array(GROUPS[g][2]) for g in truth]
    table["avg_rating"] = rng.uniform(3.5, 4.8, len(table))
    table.loc[0, "avg_rating"] = np.nan           # no reviews -> falls back to Sephora rating
    table["sephora_rating"] = 4.2
    table["sentiment_score"] = rng.uniform(0, 1, len(table))
    table.loc[1, "sentiment_score"] = np.nan      # no sentiment -> median
    table["review_count"] = rng.integers(0, 500, len(table))
    return engine, table, np.array(truth)


def test_highlight_flags_merge_variants_and_handle_missing():
    hl = pd.Series([np.array(["Clean + Planet Positive", "Fragrance Free"]), None,
                    ["Best for Oily Skin", "Good for: Loss of firmness"]])
    f = C.highlight_flags(hl)
    assert list(f.columns) == list(C.HIGHLIGHT_FLAGS)
    assert f.loc[0, "clean"] == 1 and f.loc[0, "fragrance_free"] == 1
    assert f.loc[1].sum() == 0
    assert f.loc[2, "for_oiliness"] == 1 and f.loc[2, "anti_aging"] == 1 and f.loc[2, "vegan"] == 0


def test_scale_block_sets_total_variance():
    block = np.random.default_rng(1).normal(size=(200, 7)) * np.arange(1, 8)
    scaled = C._scale_block(block, 0.3)
    assert scaled.var(axis=0).sum() == pytest.approx(0.3)
    assert np.allclose(scaled.mean(axis=0), 0)


def test_build_features_block_shares(synthetic):
    engine, table, _ = synthetic
    X, info = C.build_features(engine, table, n_svd=5)
    n = info["n_svd"]
    sizes = {"ingredients": n, "highlights": len(C.HIGHLIGHT_FLAGS), "price": 1, "quality": 2}
    assert X.shape == (len(table), sum(sizes.values()))
    assert not np.isnan(X).any()                       # NaN ratings / sentiment imputed
    assert info["n_imputed"] == {"avg_rating": 0, "sentiment_score": 1}
    start = 0
    for name, w in C.BLOCK_WEIGHTS.items():
        block = X[:, start:start + sizes[name]]
        assert block.var(axis=0).sum() == pytest.approx(w, rel=1e-6), name
        start += sizes[name]


def test_zero_weight_drops_block(synthetic):
    engine, table, _ = synthetic
    X, _ = C.build_features(engine, table, n_svd=5, weights={**C.BLOCK_WEIGHTS, "quality": 0})
    assert X.shape[1] == 5 + len(C.HIGHLIGHT_FLAGS) + 1


def test_kmeans_recovers_obvious_groups(synthetic):
    engine, table, truth = synthetic
    X, _ = C.build_features(engine, table, n_svd=5)
    labels = C.fit_kmeans(X, 3).labels_
    assert adjusted_rand_score(truth, labels) == pytest.approx(1.0)
    assert C.neighbor_agreement(X, labels, k=5) > 0.95


def test_k_sweep(synthetic):
    engine, table, _ = synthetic
    X, _ = C.build_features(engine, table, n_svd=5)
    sw = C.k_sweep(X, ks=range(2, 6))
    assert list(sw["k"]) == [2, 3, 4, 5]
    assert sw["inertia"].is_monotonic_decreasing
    assert sw["silhouette"].between(-1, 1).all()
    assert sw.loc[sw["silhouette"].idxmax(), "k"] == 3


def test_describe_and_name_clusters(synthetic):
    engine, table, truth = synthetic
    X, info = C.build_features(engine, table, n_svd=5)
    labels = C.fit_kmeans(X, 3).labels_
    desc = C.name_clusters(C.describe_clusters(engine, table, info["flags"], labels))
    assert sum(d["size"] for d in desc) == len(table)
    by_group = {truth[labels == d["id"]][0]: d for d in desc}
    assert by_group["retinol"]["top_ingredients"][0]["ingredient"] in {"retinol", "squalane", "tocopherol"}
    assert by_group["bha"]["top_ingredients"][0]["ingredient"] in {"salicylic acid", "sodium cocoyl isethionate",
                                                                   "kaolin"}
    assert by_group["spf"]["name"] == "Sunscreens & SPF"
    assert by_group["bha"]["name"] == "BHA Acne & Pore Care"
    assert by_group["retinol"]["name"] == "Luxury Anti-Aging"      # median price ~$80
    assert len({d["name"] for d in desc}) == 3


def test_naming_rules_are_used_once():
    d = {"top_ingredients": [{"ingredient": "salicylic acid", "share": 0.9, "lift": 5}],
         "top_categories": {}, "top_subcategories": {}, "common_highlights": {},
         "median_price": 30, "pct_no_highlights": 0}
    named = C.name_clusters([dict(d, id=0), dict(d, id=1)])
    assert named[0]["name"] == "BHA Acne & Pore Care"
    assert named[1]["name"] != named[0]["name"]


def test_unmatched_cluster_gets_generic_name():
    d = {"id": 4, "top_ingredients": [], "top_categories": {"Masks": 0.5}, "top_subcategories": {},
         "common_highlights": {}, "median_price": 40, "pct_no_highlights": 0}
    named = C.name_clusters([d])[0]
    assert named["name"] == "Masks (cluster 4)" and "$40" in named["description"]


# --------------------------------------------------------------------------
# Built artifacts (skipped until `python ml/clustering.py` has run)
# --------------------------------------------------------------------------

@pytest.mark.skipif(not C.CLUSTERS_JSON.exists(), reason="clustering artifacts not built")
def test_cluster_artifacts():
    clusters = pd.read_parquet(C.CLUSTERS_PATH)
    meta = json.loads(C.CLUSTERS_JSON.read_text())
    products = pd.read_parquet(C.PROCESSED / "products_clean.parquet")
    assert set(clusters["product_id"]) == set(products.loc[products["is_recommendable"], "product_id"])
    assert clusters["product_id"].is_unique
    assert not clusters[["x", "y"]].isna().any().any()
    assert len(meta["clusters"]) == meta["k"] == clusters["cluster_id"].nunique()
    names = [c["name"] for c in meta["clusters"]]
    assert len(set(names)) == len(names) and all(c["description"] for c in meta["clusters"])
    sizes = clusters["cluster_id"].value_counts()
    assert all(sizes[c["id"]] == c["size"] for c in meta["clusters"])
