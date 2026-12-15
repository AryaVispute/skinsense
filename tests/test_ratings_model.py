import json

import numpy as np
import pandas as pd
import pytest
from sklearn.linear_model import LinearRegression

from ml import ratings_model as R


def test_no_rating_derived_features():
    """Guard against target leakage: nothing computed from review stars or sentiment."""
    forbidden = {"rating", "sentiment", "positive", "negative", "recommended", "stars"}
    for f in R.FEATURES:
        assert not forbidden & set(f.split("_")), f
    assert not set(R.REVIEW_DERIVED) & set(R.PRODUCT_FACTS)
    assert set(R.PRODUCT_FACTS) | set(R.REVIEW_DERIVED) == set(R.FEATURES)


def test_every_feature_in_exactly_one_group():
    grouped = [f for cols in R.FEATURE_GROUPS.values() for f in cols]
    assert sorted(grouped) == sorted(R.FEATURES)
    assert all(f in R.FEATURE_LABELS for f in R.FEATURES)


def test_as_percent_clips_negative_and_sums_to_100():
    pct = R.as_percent(pd.Series({"a": 0.3, "b": 0.1, "c": -0.05}))
    assert pct["c"] == 0
    assert pct.sum() == pytest.approx(100)
    assert pct["a"] == pytest.approx(75)


def test_permutation_drop_finds_the_used_feature():
    rng = np.random.default_rng(0)
    X = pd.DataFrame({"a": rng.normal(size=500), "b": rng.normal(size=500), "c": rng.normal(size=500)})
    y = 2 * X["a"].to_numpy() + rng.normal(scale=0.1, size=500)
    model = LinearRegression().fit(X, y)
    drop = R.permutation_drop(model, X, y, {"a": ["a"], "b": ["b"], "bc": ["b", "c"], "zz": ["missing"]},
                              n_repeats=3)
    assert drop["a"] > 1.0
    assert abs(drop["b"]) < 0.01 and abs(drop["bc"]) < 0.01
    assert "zz" not in drop          # groups with no present columns are skipped


@pytest.fixture(scope="module")
def synthetic_df():
    """Rating driven by price (up) and brand size (down); everything else is noise."""
    rng = np.random.default_rng(1)
    n = 400
    df = pd.DataFrame({f: rng.normal(size=n) for f in R.NUMERIC})
    for f in R.FLAGS:
        df[f] = rng.integers(0, 2, n)
    df["secondary_category"] = rng.choice(["Cleansers", "Moisturizers", "Treatments"], n)
    df["cluster_id"] = rng.choice(list("0123"), n)
    df["product_id"] = [f"P{i}" for i in range(n)]
    df["variant_key"] = [f"v{i // 2}" for i in range(n)]      # pairs of size variants
    df["avg_rating"] = (4.2 + 0.25 * df["log_price"] - 0.15 * df["log_brand_size"]
                        + rng.normal(scale=0.05, size=n))
    return df


def test_cv_keeps_variants_together(synthetic_df):
    for train, test in R.cv_splits(synthetic_df):
        assert not set(synthetic_df["variant_key"].iloc[train]) & set(synthetic_df["variant_key"].iloc[test])


def test_evaluate_beats_baseline_and_finds_drivers(synthetic_df):
    res = R.evaluate(synthetic_df, n_repeats=2)
    m = res["metrics"]
    assert set(m) == {"baseline (mean)", "ridge", "gradient boosting"}
    assert m["baseline (mean)"]["r2"] < 0.02
    assert m["ridge"]["r2"] > 0.9 and m["gradient boosting"]["r2"] > 0.7
    assert m["gradient boosting"]["mae"] < m["baseline (mean)"]["mae"]
    assert list(res["feature_importance"].index[:2]) == ["log_price", "log_brand_size"]
    assert res["group_importance"].index[0] == "price"
    assert len(res["oof_pred"]) == len(synthetic_df)


def test_evaluate_feature_subset_without_importance(synthetic_df):
    res = R.evaluate(synthetic_df, R.PRODUCT_FACTS, n_repeats=1, importance=False)
    assert res["feature_importance"] is None
    assert res["metrics"]["ridge"]["r2"] > 0.9


def test_findings_read_direction_from_data(synthetic_df):
    res = R.evaluate(synthetic_df, n_repeats=1)
    text = " ".join(R.findings(synthetic_df, res))
    assert "Pricier products rate higher" in text
    assert "few skincare products rate higher" in text
    flipped = synthetic_df.assign(log_price=-synthetic_df["log_price"])
    assert "Pricier products rate lower" in " ".join(R.findings(flipped, res))


# --------------------------------------------------------------------------
# Built artifact (skipped until `python ml/ratings_model.py` has run)
# --------------------------------------------------------------------------

@pytest.mark.skipif(not R.INSIGHTS_PATH.exists(), reason="insights.json not built")
def test_insights_artifact():
    ins = json.loads(R.INSIGHTS_PATH.read_text())
    assert ins["n_products"] > 1000
    m = ins["metrics"]
    assert m["gradient boosting"]["mae"] < m["baseline (mean)"]["mae"]
    assert m["gradient boosting"]["r2"] > m["baseline (mean)"]["r2"]
    assert len(ins["top_features"]) == 10
    assert sum(g["importance_pct"] for g in ins["group_importance"]) == pytest.approx(100, abs=0.5)
    assert 3 <= len(ins["findings"]) <= 5
