import numpy as np
import pandas as pd
import pytest

from ml.similarity import (
    SimilarityEngine, category_match_rate, parse_size_ml, position_weight, split_ingredients,
)

BASE = ["water", "glycerin", "butylene glycol", "phenoxyethanol"]


def _product(pid, name, brand, price, size, sec, tert, ingredients):
    return {
        "product_id": pid, "product_name": name, "brand_name": brand, "price_usd": price,
        "size": size, "secondary_category": sec, "tertiary_category": tert,
        "ingredients_text": " | ".join(ingredients),
    }


@pytest.fixture(scope="module")
def products() -> pd.DataFrame:
    rows = [
        _product("R1", "Retinol Serum", "A", 80.0, "1 oz/ 30 mL", "Treatments", "Face Serums",
                 BASE + ["retinol", "squalane", "hyaluronic acid"]),
        _product("R2", "Retinol Night Serum", "B", 20.0, "1 oz/ 30 mL", "Treatments", "Face Serums",
                 BASE + ["retinol", "squalane", "hyaluronic acid", "niacinamide"]),
        _product("R3", "Retinol Cream", "C", 60.0, "1.7 oz/ 50 mL", "Moisturizers", "Moisturizers",
                 BASE + ["retinol", "shea butter", "hyaluronic acid"]),
        _product("R4", "Mini Retinol Serum", "A", 30.0, "0.3 oz/ 10 mL", "Treatments", "Face Serums",
                 BASE + ["retinol", "squalane", "hyaluronic acid"]),  # size variant of R1
        _product("S1", "Sunscreen SPF 50", "D", 30.0, "1.7 oz/ 50 mL", "Sunscreen", "Face Sunscreen",
                 ["zinc oxide", "water", "titanium dioxide", "squalane"]),
        _product("S2", "Mineral Sunscreen", "E", 25.0, None, "Sunscreen", "Face Sunscreen",
                 ["zinc oxide", "titanium dioxide", "water", "shea butter"]),
        _product("C1", "Gentle Cleanser", "F", 15.0, "5 oz/ 150 mL", "Cleansers", "Face Wash & Cleansers",
                 BASE + ["sodium cocoyl isethionate", "niacinamide"]),
        _product("C2", "Foaming Cleanser", "G", 95.0, "5 oz/ 150 mL", "Cleansers", "Face Wash & Cleansers",
                 BASE + ["sodium cocoyl isethionate", "shea butter"]),
        _product("X1", "Unique Product", "H", 10.0, "1 oz/ 30 mL", "Treatments", "Face Serums",
                 ["one-off ingredient"]),
    ]
    return pd.DataFrame(rows)


@pytest.fixture(scope="module")
def engine(products) -> SimilarityEngine:
    return SimilarityEngine.fit(products)


def test_tokenizer_keeps_full_ingredient_names():
    assert split_ingredients("water | hyaluronic acid | 1,2-hexanediol") == \
        ["water", "hyaluronic acid", "1,2-hexanediol"]
    assert split_ingredients("") == []
    assert split_ingredients(None) == []


def test_vocabulary_is_ingredients_with_min_df_2(engine):
    vocab = set(engine.features)
    assert "hyaluronic acid" in vocab          # one token, not "hyaluronic" + "acid"
    assert "hyaluronic" not in vocab
    assert "one-off ingredient" not in vocab   # appears in only one product


def test_position_weight():
    assert position_weight(1) == position_weight(10) == 1.0
    assert position_weight(20) == 0.5
    assert position_weight(40) == 0.25


def test_parse_size_ml():
    assert parse_size_ml("1.7 oz/ 50 mL") == 50.0
    assert parse_size_ml("4 oz/ 113 g") == 113.0
    assert parse_size_ml("1 oz") == pytest.approx(29.57, abs=0.01)
    assert parse_size_ml(None) is None


def test_rows_are_unit_length(engine):
    norms = np.sqrt(engine.X.multiply(engine.X).sum(axis=1)).A.ravel()
    nonzero = norms > 0
    assert np.allclose(norms[nonzero], 1.0, atol=1e-5)


@pytest.mark.parametrize("k", [1, 3, 5])
def test_find_similar_returns_k_and_never_self(engine, k):
    res = engine.find_similar("R1", k=k, exclude_variants=False)
    assert len(res) == k
    assert "R1" not in set(res["product_id"])
    assert res["similarity"].is_monotonic_decreasing


def test_find_similar_excludes_size_variants_by_default(engine):
    assert "R4" not in set(engine.find_similar("R1", k=8)["product_id"])
    assert "R4" in set(engine.find_similar("R1", k=8, exclude_variants=False)["product_id"])


def test_find_similar_ranks_and_explains(engine):
    res = engine.find_similar("R1", k=3)
    assert res.iloc[0]["product_id"] == "R2"
    assert "retinol" in res.iloc[0]["shared_ingredients"]
    assert len(res.iloc[0]["shared_ingredients"]) <= 5


def test_find_similar_filters(engine):
    same = engine.find_similar("R1", k=10, same_category=True)
    assert set(same["secondary_category"]) == {"Treatments"}
    cheap = engine.find_similar("R1", k=10, max_price=25)
    assert (cheap["price_usd"] <= 25).all()
    capped = engine.find_similar("C1", k=10, max_per_brand=1)
    assert capped["brand_name"].is_unique


def test_find_dupes_are_cheaper_and_same_category(engine):
    me = engine.index.set_index("product_id").loc["R1"]
    dupes = engine.find_dupes("R1", k=5, min_similarity=0.0)
    assert len(dupes) > 0
    assert (dupes["secondary_category"] == me["secondary_category"]).all()
    assert (dupes["savings_pct"] > 0).all()
    for _, d in dupes.iterrows():
        if d["compared_by"] == "price_per_ml":
            assert d["price_per_ml"] < me["price_per_ml"]
        else:
            assert d["price_usd"] < me["price_usd"]
    assert "C2" not in set(engine.find_dupes("C1", min_similarity=0.0)["product_id"])  # pricier


def test_find_dupes_falls_back_to_price_without_size(engine):
    dupes = engine.find_dupes("S1", min_similarity=0.0)
    assert list(dupes["product_id"]) == ["S2"]
    assert dupes.iloc[0]["compared_by"] == "price"


def test_unknown_product_raises(engine):
    with pytest.raises(KeyError):
        engine.find_similar("NOPE")


def test_save_and_load_roundtrip(engine, tmp_path):
    engine.save(tmp_path)
    loaded = SimilarityEngine.load(tmp_path)
    pd.testing.assert_frame_equal(loaded.find_similar("R1", k=3), engine.find_similar("R1", k=3))


def test_category_match_rate_beats_random(engine):
    res = category_match_rate(engine, k=2)
    assert 0 <= res["random_all"] <= res["model"] <= 1
