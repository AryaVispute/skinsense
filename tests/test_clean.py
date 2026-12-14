import pandas as pd

from ml.clean import parse_highlights, parse_ingredients, review_stats


def test_basic_list_and_parentheses():
    raw = "['Rosa Canina (Rose Hip) Seed Oil, Glycerin, Tocopheryl Acetate (Vitamin E).']"
    assert parse_ingredients(raw) == ["rosa canina seed oil", "glycerin", "tocopheryl acetate"]


def test_water_and_fragrance_synonyms():
    raw = "['Water/Aqua/Eau, Aqua (Water), Water\\\\Aqua\\\\Eau, Parfum/Fragrance, Fragrance/Parfum']"
    assert parse_ingredients(raw) == ["water", "fragrance"]


def test_percentages_and_notes_removed():
    raw = "['Zinc Oxide 4.08% Sunscreen, *Organic Aloe Barbadensis Leaf Juice, Salicylic Acid 2.0 Percent']"
    assert parse_ingredients(raw) == ["zinc oxide", "organic aloe barbadensis leaf juice", "salicylic acid"]


def test_locant_commas_kept_but_real_separators_split():
    raw = "['Polysorbate 20, 1,2-Hexanediol, Polyglycerin-3, 1, 2 Hexanediol']"
    assert parse_ingredients(raw) == ["polysorbate 20", "1,2-hexanediol", "polyglycerin-3"]


def test_headings_and_marketing_dropped():
    raw = ("['Day Cream:', 'Water, Glycerin.', 'Night Cream:', 'Squalane.', "
           "'Supports a balanced skin microbiome for a healthy and protected skin barrier.']")
    assert parse_ingredients(raw) == ["water", "glycerin", "squalane"]


def test_one_ingredient_per_element():
    raw = "['Isopropyl Myristate,', 'Water,', 'CI 47000 (D&C Yellow No.11).']"
    assert parse_ingredients(raw) == ["isopropyl myristate", "water", "ci 47000"]


def test_missing_values():
    assert parse_ingredients(float("nan")) == []
    assert parse_ingredients("") == []
    assert parse_highlights(None) == []


def test_highlights():
    raw = "['Vegan', 'Good for: Dryness', 'Vegan', ' Fragrance  Free ']"
    assert parse_highlights(raw) == ["Vegan", "Good for: Dryness", "Fragrance Free"]


def test_review_stats():
    reviews = pd.DataFrame({
        "product_id": ["A", "A", "A", "B"],
        "rating": [5, 3, 4, 1],
        "is_recommended": [1.0, 0.0, None, 0.0],
        "skin_type": ["dry", "dry", "oily", None],
    })
    s = review_stats(reviews).set_index("product_id")
    assert s.loc["A", "review_count"] == 3
    assert s.loc["A", "avg_rating"] == 4.0
    assert s.loc["A", "pct_recommended"] == 50.0
    assert s.loc["A", "avg_rating_dry"] == 4.0
    assert s.loc["A", "review_count_dry"] == 2
    assert s.loc["B", "review_count_oily"] == 0
    assert pd.isna(s.loc["B", "avg_rating_oily"])
