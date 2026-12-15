import random
import re

import pytest

from app.services.ingredients import FRAGRANCE_ALLERGENS, is_essential_oil


def post(client, **body):
    r = client.post("/recommend", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def test_recommend_happy_path(client):
    r = post(client, skin_type="oily", concerns=["acne", "dark spots"], max_price=40, k=5)
    assert len(r["results"]) == 5 and r["weights"]["concern_match"] == 0.5
    for x in r["results"]:
        assert x["price_usd"] <= 40 and x["matched_concerns"]
        assert x["reasons"] and any(s.startswith(("Contains", "Sephora tags")) for s in x["reasons"])
        assert any("positive among" in s for s in x["reasons"])
        assert 0 <= x["score"] <= 1 and 0 <= x["components"]["concern_match"] <= 1
    scores = [x["score"] for x in r["results"]]
    assert scores == sorted(scores, reverse=True)


def test_recommend_reason_examples(client):
    r = post(client, skin_type="oily", concerns=["acne"], k=10)
    reasons = " | ".join(s for x in r["results"] for s in x["reasons"])
    assert "Contains salicylic acid, a BHA exfoliant (targets acne)" in reasons
    assert re.search(r"\d+% positive among oily-skin reviewers", reasons)


def test_recommend_without_concerns(client):
    r = post(client, k=3)
    assert len(r["results"]) == 3 and set(r["weights"]) == {"sentiment", "rating"}
    assert all(x["components"]["concern_match"] is None for x in r["results"])


def test_recommend_sensitivity_avoids_irritants(client, store):
    r = post(client, skin_type="dry", concerns=["sensitivity"], k=10)
    for x in r["results"]:
        ings = store.product(x["product_id"])["ingredients_list"]
        assert "fragrance" not in ings and "alcohol denat" not in ings


def _has_avoided(ings, term):
    if term == "fragrance":
        return any("fragrance" in i or "parfum" in i or i in {"aroma", "flavor"} for i in ings)
    if term == "essential oils":
        return any(is_essential_oil(i) for i in ings)
    if term == "alcohol":
        return any(i in {"alcohol", "alcohol denat", "isopropyl alcohol", "denatured alcohol", "ethanol"}
                   or i.startswith("sd alcohol") for i in ings)
    if term == "fragrance allergens":
        return bool(set(ings) & FRAGRANCE_ALLERGENS)
    if term == "parabens":
        return any("paraben" in i for i in ings)
    return any(re.search(rf"(^|[\s/,-]){re.escape(term)}($|[\s/,-])", i) for i in ings)


AVOIDABLE = ["fragrance", "essential oils", "alcohol", "fragrance allergens", "parabens", "dimethicone",
             "niacinamide", "shea butter", "limonene", "glycerin", "phenoxyethanol", "salicylic acid"]


@pytest.mark.parametrize("seed", range(25))
def test_recommend_never_violates_hard_filters(client, store, seed):
    rng = random.Random(seed)
    body = {
        "skin_type": rng.choice([None, "dry", "oily", "combination", "normal"]),
        "concerns": rng.sample(["acne", "dryness", "oiliness", "aging", "dark_spots", "sensitivity", "dullness"],
                               rng.randint(0, 3)),
        "max_price": rng.choice([None, 15, 30, 60, 120]),
        "avoid_ingredients": rng.sample(AVOIDABLE, rng.randint(1, 4)),
        "category": rng.choice([None, "Moisturizers", "Treatments", "Face Serums", "Cleansers"]),
        "k": 50, "max_per_brand": None,
    }
    r = post(client, **body)
    for x in r["results"]:
        ings = store.product(x["product_id"])["ingredients_list"]
        for term in body["avoid_ingredients"]:
            assert not _has_avoided(ings, term), (term, x["product_id"])
        if body["max_price"]:
            assert x["price_usd"] <= body["max_price"]
        if body["category"]:
            assert body["category"] in (x["secondary_category"], x["tertiary_category"])


def test_avoid_interpretation_reported(client):
    r = post(client, avoid_ingredients=["Alcohol", "lanolin", "Parfum"], k=1)
    by_term = {a["term"]: a for a in r["avoid"]}
    assert "fatty alcohols" in by_term["Alcohol"]["interpreted_as"]
    assert "cetyl alcohol" not in by_term["Alcohol"]["examples"]
    assert by_term["lanolin"]["n_ingredients_matched"] >= 1 and by_term["Parfum"]["examples"][0] == "fragrance"
    assert r["n_excluded_by_avoid"] > 0


def test_max_per_brand(client):
    r = post(client, concerns=["dryness"], k=20, max_per_brand=1)
    brands = [x["brand"] for x in r["results"]]
    assert len(brands) == len(set(brands))


@pytest.mark.parametrize("body,fragment", [
    ({"concerns": ["wrinkles"]}, "concerns"),
    ({"skin_type": "sensitive"}, "skin_type"),
    ({"max_price": -5}, "max_price"),
    ({"k": 0}, "k"),
    ({"category": "Shoes"}, "Unknown category"),
])
def test_recommend_errors(client, body, fragment):
    r = client.post("/recommend", json=body)
    assert r.status_code == 422 and fragment in r.json()["message"]


NIACINAMIDE_SERUM = ("Water, Niacinamide, Pentylene Glycol, Zinc PCA, Dimethyl Isosorbide, Tamarindus Indica "
                     "Seed Gum, Xanthan Gum, Isoceteth-20, Ethoxydiglycol, Phenoxyethanol, Chlorphenesin")


def test_analyze(client):
    r = client.post("/analyze-ingredients", json={"ingredients": NIACINAMIDE_SERUM, "k": 5})
    assert r.status_code == 200
    a = r.json()
    assert a["n_parsed"] == 11 and a["ingredients"][1]["name"] == "niacinamide"
    assert {k["name"] for k in a["key_actives"]} == {"niacinamide", "zinc pca"}
    top = a["similar"][0]
    assert top["brand"] == "The Ordinary" and "Niacinamide" in top["name"] and top["similarity"] > 0.9
    assert "niacinamide" in top["shared_ingredients"]


def test_analyze_flags_and_line_breaks(client):
    text = "Aqua (Water)\nAlcohol Denat.\nGlycerin\nLavandula Angustifolia (Lavender) Oil\nParfum\nLimonene"
    a = client.post("/analyze-ingredients", json={"ingredients": text, "k": 3}).json()
    assert [i["name"] for i in a["ingredients"]][:3] == ["water", "alcohol denat", "glycerin"]
    assert {f["kind"] for f in a["flagged"]} == {"drying_alcohol", "essential_oil", "fragrance",
                                                 "fragrance_allergen"}


def test_analyze_errors(client):
    r = client.post("/analyze-ingredients", json={"ingredients": "!!! ... ???"})
    assert r.status_code == 422 and "No ingredients" in r.json()["message"]
    assert client.post("/analyze-ingredients", json={"ingredients": ""}).status_code == 422
    assert client.post("/analyze-ingredients", json={}).status_code == 422
