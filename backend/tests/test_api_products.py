import pytest

from conftest import BHA, RETINOL


def test_search_by_words(client):
    r = client.get("/products", params={"q": "paula's choice bha", "limit": 5}).json()
    assert r["total"] >= 1 and any(i["product_id"] == BHA for i in r["items"])
    for i in r["items"]:
        text = f"{i['brand']} {i['name']}".lower()
        assert "paula's choice" in text and "bha" in text


def test_card_fields(client):
    item = client.get("/products", params={"limit": 1}).json()["items"][0]
    assert set(item) == {"product_id", "name", "brand", "price_usd", "size", "secondary_category",
                         "tertiary_category", "rating", "review_count", "sentiment_score",
                         "cluster_id", "cluster_name"}


def test_filters(client):
    r = client.get("/products", params={"category": "moisturizers", "brand": "the ordinary", "min_price": 5,
                                        "max_price": 30, "limit": 100}).json()
    assert r["total"] > 0
    for i in r["items"]:
        assert i["brand"] == "The Ordinary" and 5 <= i["price_usd"] <= 30
        assert "Moisturizers" in (i["secondary_category"], i["tertiary_category"])


def test_cluster_and_highlight_filters(client, store):
    r = client.get("/products", params={"cluster_id": 8, "highlight": ["Fragrance-Free", "spf"],
                                        "limit": 100}).json()
    assert r["total"] > 0
    for i in r["items"]:
        assert i["cluster_id"] == 8
        row = store.product(i["product_id"])
        assert row["fragrance_free"] == 1 and row["spf"] == 1


@pytest.mark.parametrize("sort,key,desc", [("price", "price_usd", False), ("sentiment", "sentiment_score", True)])
def test_sort(client, sort, key, desc):
    items = client.get("/products", params={"sort": sort, "limit": 50}).json()["items"]
    values = [i[key] for i in items if i[key] is not None]
    assert values == sorted(values, reverse=desc)
    asc = client.get("/products", params={"sort": sort, "order": "asc", "limit": 50}).json()["items"]
    vals = [i[key] for i in asc if i[key] is not None]
    assert vals == sorted(vals)


def test_sort_rating_is_review_aware(client):
    top = client.get("/products", params={"sort": "rating", "limit": 10}).json()["items"]
    assert all(i["review_count"] >= 50 for i in top)    # not 5.0★ from 3 reviews


def test_pagination(client):
    a = client.get("/products", params={"limit": 7, "page": 1}).json()
    b = client.get("/products", params={"limit": 7, "page": 2}).json()
    assert a["total"] == b["total"] == 1910 and a["pages"] == 273
    assert not {i["product_id"] for i in a["items"]} & {i["product_id"] for i in b["items"]}
    past = client.get("/products", params={"limit": 7, "page": 999}).json()
    assert past["items"] == []


@pytest.mark.parametrize("params,fragment", [
    ({"highlight": "sparkly"}, "Unknown highlight"),
    ({"min_price": 50, "max_price": 10}, "min_price"),
    ({"sort": "random"}, "sort"),
    ({"limit": 101}, "limit"),
    ({"category": "Shoes"}, "Unknown category"),
])
def test_search_errors(client, params, fragment):
    r = client.get("/products", params=params)
    assert r.status_code == 422 and fragment in r.json()["message"]


def test_detail(client):
    d = client.get(f"/products/{BHA}").json()
    assert d["brand"] == "Paula's Choice" and d["cluster"]["name"] == d["cluster_name"]
    sal = next(i for i in d["ingredients"] if i["name"] == "salicylic acid")
    assert sal["is_key_active"] and sal["active_class"] == "BHA exfoliant" and "acne" in sal["targets"]
    assert "salicylic acid" in d["key_actives"]
    assert [i["position"] for i in d["ingredients"]] == list(range(1, len(d["ingredients"]) + 1))
    assert d["reviews"]["review_count"] > 1000 and 1 <= d["reviews"]["avg_rating"] <= 5
    assert -1 <= d["sentiment"]["score"] <= 1 and d["pros"] and d["cons"]
    assert set(d["by_skin_type"]) == {"dry", "oily", "combination", "normal"}
    assert d["by_skin_type"]["oily"]["sentiment"]["n_reviews_scored"] >= 10
    assert isinstance(d["map"]["x"], float)


def test_detail_flags_irritants(client, store):
    pid = next(p for p, ings in zip(store.products["product_id"], store.products["ingredients_list"])
               if "fragrance" in ings)
    d = client.get(f"/products/{pid}").json()
    assert any(f["kind"] == "fragrance" for f in d["flagged_ingredients"])


def test_detail_404(client):
    r = client.get("/products/P000000")
    assert r.status_code == 404 and "not found" in r.json()["message"]


def test_similar(client):
    r = client.get(f"/products/{RETINOL}/similar", params={"k": 5, "skin_type": "oily"}).json()
    assert r["query"]["product_id"] == RETINOL and r["skin_type"] == "oily"
    res = r["results"]
    assert len(res) == 5 and RETINOL not in {x["product_id"] for x in res}
    scores = [x["final_score"] for x in res]
    assert scores == sorted(scores, reverse=True)
    for x in res:
        assert 0 < x["similarity"] <= 1 and x["shared_ingredients"] and x["explanation"].startswith("Shares")
        assert x["sentiment_source"] in ("oily", "overall", "none")
    assert any(s in x["shared_ingredients"] for x in res for s in ("retinol", "retinal"))


def test_similar_filters(client):
    r = client.get(f"/products/{BHA}/similar", params={"k": 20, "same_category": True, "max_price": 25,
                                                       "max_per_brand": 1}).json()
    res, cat = r["results"], r["query"]["secondary_category"]
    brands = [x["brand"] for x in res]
    assert res and len(brands) == len(set(brands))
    assert all(x["price_usd"] <= 25 and x["secondary_category"] == cat for x in res)


def test_similar_errors(client):
    assert client.get("/products/NOPE/similar").status_code == 404
    r = client.get(f"/products/{BHA}/similar", params={"skin_type": "sensitive"})
    assert r.status_code == 422 and "skin_type" in r.json()["message"]
    assert client.get(f"/products/{BHA}/similar", params={"k": 0}).status_code == 422


def test_dupes(client):
    r = client.get(f"/products/{BHA}/dupes", params={"k": 5}).json()
    assert r["results"]
    q = r["query"]
    for d in r["results"]:
        assert d["savings_pct"] > 0 and d["similarity"] >= 0.2
        assert d["secondary_category"] == q["secondary_category"]
        assert d["explanation"].startswith(f"{d['savings_pct']:.0f}% cheaper")
        if d["compared_by"] == "price":
            assert d["price_usd"] < q["price_usd"]


def test_dupes_errors(client):
    assert client.get("/products/NOPE/dupes").status_code == 404
    assert client.get(f"/products/{BHA}/dupes", params={"min_similarity": 2}).status_code == 422
