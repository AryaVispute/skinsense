import numpy as np
import pandas as pd
import pytest

from ml.sentiment import (
    LABELS, MODEL_NAME, _phrase_ok, product_stats, pros_cons, review_input, sample_reviews,
    star_label, validate,
)
from ml.similarity import SimilarityEngine


# --------------------------------------------------------------------------
# Inputs & sampling
# --------------------------------------------------------------------------

def test_review_input():
    assert review_input("Love it", "Great cream") == "Love it. Great cream"
    assert review_input(None, "Great cream") == "Great cream"
    assert review_input(float("nan"), "Great cream") == "Great cream"


def _reviews(n_a=100, n_b=5):
    rng = np.random.default_rng(0)
    rows = []
    for pid, n in [("A", n_a), ("B", n_b)]:
        for i in range(n):
            rows.append({
                "review_id": len(rows), "product_id": pid, "rating": int(rng.integers(1, 6)),
                "helpfulness": rng.random(), "total_feedback_count": int(rng.integers(0, 50)),
                "submission_time": pd.Timestamp("2020-01-01") + pd.Timedelta(days=i),
                "review_text": f"text {i}", "review_title": None, "skin_type": "dry",
                "is_recommended": 1.0,
            })
    return pd.DataFrame(rows)


def test_sample_caps_per_product_and_keeps_small_products():
    s = sample_reviews(_reviews(), ["A", "B"], per_product=20)
    counts = s["product_id"].value_counts()
    assert counts["A"] == 20 and counts["B"] == 5
    assert s["review_id"].is_unique
    assert set(s.loc[s["product_id"] == "B", "sample_reason"]) == {"all"}


def test_sample_mix_and_reproducibility():
    r = _reviews()
    s1 = sample_reviews(r, ["A"], per_product=20, seed=1)
    s2 = sample_reviews(r, ["A"], per_product=20, seed=1)
    pd.testing.assert_frame_equal(s1, s2)
    assert s1["sample_reason"].value_counts().to_dict() == {"helpful": 8, "recent": 6, "random": 6}
    a = r[r["product_id"] == "A"]
    votes = (a["helpfulness"] * a["total_feedback_count"]).round()
    top_helpful = votes.sort_values(ascending=False).iloc[7]
    helpful = s1[s1["sample_reason"] == "helpful"]
    assert (helpful["helpfulness"] * helpful["total_feedback_count"]).round().min() >= top_helpful - 1e-9
    # the 6 "recent" picks are the newest reviews not already taken as helpful
    recent = s1[s1["sample_reason"] == "recent"]["submission_time"]
    others = s1[s1["sample_reason"] == "random"]["submission_time"]
    assert recent.min() > others.max()


# --------------------------------------------------------------------------
# Validation & aggregation
# --------------------------------------------------------------------------

def _scored(rows):
    df = pd.DataFrame(rows, columns=["product_id", "skin_type", "rating", "label", "sentiment"])
    df["p_positive"] = (df["sentiment"].clip(0, 1))
    df["p_negative"] = (-df["sentiment"]).clip(0, 1)
    df["p_neutral"] = 1 - df["p_positive"] - df["p_negative"]
    return df


def test_star_label():
    assert [star_label(r) for r in [1, 2, 3, 4, 5]] == \
        ["negative", "negative", "neutral", "positive", "positive"]


def test_validate():
    df = _scored([("A", "dry", 5, "positive", .9), ("A", "dry", 1, "negative", -.9),
                  ("A", "dry", 3, "positive", .5), ("A", "dry", 4, "negative", -.8)])
    v = validate(df)
    assert v["accuracy"] == 0.5
    assert v["confusion"].loc["positive", "negative"] == 1
    assert list(v["confusion"].index) == LABELS
    assert v["polar_accuracy"] == pytest.approx(2 / 3)


def test_product_stats_skin_type_threshold():
    rows = [("A", "dry", 5, "positive", 1.0)] * 10 + [("A", "oily", 1, "negative", -1.0)] * 9
    stats = product_stats(_scored(rows)).set_index("product_id")
    assert stats.loc["A", "n_reviews_scored"] == 19
    assert stats.loc["A", "pct_positive"] == pytest.approx(10 / 19 * 100, abs=0.01)
    assert stats.loc["A", "sentiment_score_dry"] == 1.0             # 10 reviews: kept
    assert pd.isna(stats.loc["A", "sentiment_score_oily"])          # 9 reviews: empty
    assert stats.loc["A", "n_reviews_scored_oily"] == 9
    assert pd.isna(stats.loc["A", "sentiment_score_normal"])


def test_phrase_filter():
    assert _phrase_ok("broke me out")
    assert _phrase_ok("absorbs quickly")
    assert not _phrase_ok("this product")
    assert not _phrase_ok("my skin")


def test_pros_cons_split_by_sentiment():
    pos = ["absorbs quickly and smells amazing", "absorbs quickly, smells amazing too",
           "it absorbs quickly", "smells amazing"]
    neg = ["broke me out badly", "this broke me out", "broke me out, sticky residue",
           "sticky residue everywhere"]
    rows = [{"product_id": "A", "label": "positive", "review_title": "", "review_text": t}
            for t in pos] + \
           [{"product_id": "A", "label": "negative", "review_title": "", "review_text": t}
            for t in neg] + \
           [{"product_id": "B", "label": "positive", "review_title": "", "review_text": "fine"}] * 3
    pc = pros_cons(pd.DataFrame(rows), min_df=1).set_index("product_id")
    pros, cons = pc.loc["A", "top_positive_phrases"], pc.loc["A", "top_negative_phrases"]
    assert "absorbs quickly" in pros and "smells amazing" in pros
    assert "broke me out" in cons and "sticky residue" in cons
    assert not set(pros) & set(cons)
    assert pc.loc["B", "top_negative_phrases"] == []        # no negative reviews


# --------------------------------------------------------------------------
# Sentiment-aware re-ranking in the similarity engine
# --------------------------------------------------------------------------

@pytest.fixture()
def engine():
    base = "water | glycerin | retinol | squalane"
    rows = [
        ("Q", "Query", "A", base + " | ceramide np"),
        ("HI", "Close match, disliked", "B", base + " | ceramide np | allantoin"),
        ("LO", "Slightly less close, loved", "C", base + " | allantoin | bisabolol"),
        ("X", "Unrelated", "D", "zinc oxide | bisabolol | ceramide np"),
    ]
    df = pd.DataFrame(rows, columns=["product_id", "product_name", "brand_name", "ingredients_text"])
    df = df.assign(price_usd=10.0, size=None, secondary_category="T", tertiary_category="S")
    e = SimilarityEngine.fit(df)
    e.attach_sentiment(pd.DataFrame({
        "product_id": ["HI", "LO", "X"],
        "sentiment_score": [-0.6, 0.9, 0.0],
        "sentiment_score_dry": [0.9, -0.9, np.nan],
        "sentiment_score_oily": [np.nan, np.nan, np.nan],
        "sentiment_score_combination": [np.nan] * 3,
        "sentiment_score_normal": [np.nan] * 3,
    }))
    return e


def test_rerank_off_keeps_similarity_order(engine):
    res = engine.find_similar("Q", k=3, sentiment_weight=0)
    assert res["similarity"].is_monotonic_decreasing
    assert "final_score" not in res


def test_rerank_formula_and_order(engine):
    plain = engine.find_similar("Q", k=3, sentiment_weight=0).set_index("product_id")
    assert plain.index[0] == "HI"                             # most similar by ingredients
    res = engine.find_similar("Q", k=3, sentiment_weight=0.5).set_index("product_id")
    assert res.index[0] == "LO"                               # loved product moves up
    for pid in res.index:
        expected = res.loc[pid, "similarity"] * (1 + 0.5 * res.loc[pid, "sentiment"])
        assert res.loc[pid, "final_score"] == pytest.approx(expected, abs=1e-3)
    assert res["final_score"].is_monotonic_decreasing


def test_rerank_by_skin_type_with_fallback(engine):
    res = engine.find_similar("Q", k=3, sentiment_weight=0.5, skin_type="dry").set_index("product_id")
    assert res.index[0] == "HI"                               # dry skin loves HI
    assert res.loc["HI", "sentiment_source"] == "dry"
    assert res.loc["X", "sentiment_source"] == "overall"      # no dry-skin score -> overall
    oily = engine.find_similar("Q", k=3, sentiment_weight=0.5, skin_type="oily")
    assert set(oily["sentiment_source"]) == {"overall"}
    with pytest.raises(ValueError):
        engine.find_similar("Q", skin_type="sensitive")


def test_products_without_sentiment_are_neutral(engine):
    engine.sentiment = engine.sentiment.drop(index="X")
    res = engine.find_similar("Q", k=3, sentiment_weight=0.5).set_index("product_id")
    assert res.loc["X", "sentiment"] == 0 and res.loc["X", "sentiment_source"] == "none"


# --------------------------------------------------------------------------
# The real model (skipped unless it has been downloaded)
# --------------------------------------------------------------------------

def _model_cached() -> bool:
    try:
        from huggingface_hub import try_to_load_from_cache
        return isinstance(try_to_load_from_cache(MODEL_NAME, "config.json"), str)
    except Exception:
        return False


@pytest.mark.skipif(not _model_cached(), reason="sentiment model not downloaded")
def test_model_scores_obvious_reviews():
    from ml.sentiment import load_model, score_texts
    tok, model, device = load_model("cpu")
    texts = ["I love this moisturizer, my skin has never looked better!",
             "Terrible. It broke me out and burned my skin.",
             "It arrived on Tuesday in a white box."]
    probs = score_texts(texts, tok, model, device, batch_size=2)
    assert probs.shape == (3, 3)
    assert np.allclose(probs.sum(1), 1, atol=1e-4)
    assert [LABELS[i] for i in probs.argmax(1)][:2] == ["positive", "negative"]


def test_sentiment_weight_sweep(engine):
    from ml.similarity import sentiment_weight_sweep
    sw = sentiment_weight_sweep(engine, weights=(0, 0.5, 5.0), k=1).set_index("w")
    assert sw.loc[0, "overlap_with_w0_pct"] == 100
    # a bigger weight can only raise the top match's sentiment and lower its similarity
    assert sw.loc[5.0, "mean_sentiment_topk"] >= sw.loc[0, "mean_sentiment_topk"]
    assert sw.loc[5.0, "mean_similarity_topk"] <= sw.loc[0, "mean_similarity_topk"]
