import pandas as pd
import pytest

from ml.export_api import API_PRODUCTS_PATH, PROCESSED


@pytest.mark.skipif(not API_PRODUCTS_PATH.exists(), reason="products_api.parquet not built")
def test_api_table_is_slim_and_aligned():
    api = pd.read_parquet(API_PRODUCTS_PATH)
    index = pd.read_parquet(PROCESSED / "similarity" / "product_index.parquet").sort_values("row")
    assert list(api["product_id"]) == list(index["product_id"])
    for raw in ("ingredients", "highlights", "ingredients_text"):
        assert raw not in api.columns
    for needed in ("ingredients_list", "highlights_list", "avg_rating", "sentiment_score_oily",
                   "top_positive_phrases", "cluster_id", "x", "y", "variant_key"):
        assert needed in api.columns
    assert api["review_count"].dtype.kind == "i" and api["cluster_id"].notna().all()
