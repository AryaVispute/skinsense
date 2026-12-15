def test_clusters(client):
    r = client.get("/clusters").json()
    assert r["k"] == 10 and len(r["clusters"]) == 10 and r["map_method"] == "tsne"
    assert sum(c["size"] for c in r["clusters"]) == 1910
    c = r["clusters"][0]
    assert c["name"] and c["description"] and c["top_ingredients"][0]["lift"] > 1


def test_cluster_map(client):
    pts = client.get("/clusters/map").json()
    assert len(pts) == 1910 and len({p["product_id"] for p in pts}) == 1910
    assert set(pts[0]) == {"product_id", "name", "brand", "x", "y", "cluster_id", "cluster_name", "price_usd"}


def test_cluster_detail(client):
    d = client.get("/clusters/8", params={"top": 5}).json()
    assert d["name"] == "Sunscreens & SPF" and len(d["top_products"]) == 5
    assert len(d["points"]) == d["size"]
    assert all(p["cluster_id"] == 8 for p in d["top_products"])


def test_cluster_errors(client):
    r = client.get("/clusters/99")
    assert r.status_code == 404 and "valid ids" in r.json()["message"]
    assert client.get("/clusters/abc").status_code == 422
    assert client.get("/clusters/-1").status_code == 422
