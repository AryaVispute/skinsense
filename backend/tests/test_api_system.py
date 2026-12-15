from conftest import BHA


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok" and body["n_products"] == 1910 and body["n_clusters"] == 10
    assert body["artifacts_built_at"][:2] == "20"
    assert float(r.headers["x-process-time-ms"]) >= 0


def test_health_wrong_method(client):
    assert client.post("/health").status_code == 405


def test_meta(client):
    m = client.get("/meta").json()
    assert sum(c["count"] for c in m["categories"]) == m["n_products"]
    assert any(b["name"] == "The Ordinary" for b in m["brands"])
    assert 0 < m["price_range"]["min"] < m["price_range"]["max"]
    assert m["skin_types"] == ["dry", "oily", "combination", "normal"]
    assert {c["key"] for c in m["concerns"]} == {"acne", "dryness", "oiliness", "aging", "dark_spots",
                                                 "sensitivity", "dullness"}
    assert len(m["clusters"]) == 10 and {"fragrance_free", "spf"} <= {h["key"] for h in m["highlights"]}
    assert set(m["sort_options"]) == {"rating", "sentiment", "price", "popularity"}
    st = m["stats"]
    assert st["n_products"] == 1910 and st["n_clusters"] == 10
    assert st["n_reviews_scored"] == 203_883          # the sentiment run (CLAUDE.md)
    assert st["n_reviews"] > st["n_reviews_scored"] and st["n_unique_ingredients"] > 1000


def test_meta_wrong_method(client):
    assert client.delete("/meta").status_code == 405


def test_insights(client):
    ins = client.get("/insights").json()
    assert set(ins["metrics"]) == {"baseline (mean)", "ridge", "gradient boosting"}
    assert len(ins["top_features"]) == 10 and 3 <= len(ins["findings"]) <= 5
    assert abs(sum(g["importance_pct"] for g in ins["group_importance"]) - 100) < 0.5


def test_insights_wrong_method(client):
    assert client.post("/insights").status_code == 405


def test_root_redirects_to_docs(client):
    r = client.get("/", follow_redirects=False)
    assert r.status_code in (302, 307) and r.headers["location"] == "/docs"


def test_openapi_documents_every_endpoint(client):
    paths = client.get("/openapi.json").json()["paths"]
    for p in ["/health", "/meta", "/products", "/products/{product_id}", "/products/{product_id}/similar",
              "/products/{product_id}/dupes", "/recommend", "/analyze-ingredients", "/clusters",
              "/clusters/map", "/clusters/{cluster_id}", "/insights"]:
        assert p in paths, p
        for op in paths[p].values():
            assert op.get("summary") and op.get("description"), p


def test_cors(client):
    ok = client.options("/health", headers={"Origin": "http://localhost:5173",
                                            "Access-Control-Request-Method": "GET"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"
    bad = client.options("/health", headers={"Origin": "https://evil.example",
                                             "Access-Control-Request-Method": "GET"})
    assert "access-control-allow-origin" not in bad.headers


def test_frontend_url_env(monkeypatch):
    from app.config import get_settings
    monkeypatch.setenv("SKINSENSE_FRONTEND_URL", "https://skinsense.example/, https://www.skinsense.example")
    origins = get_settings().cors_origins
    assert "https://skinsense.example" in origins and "https://www.skinsense.example" in origins
    assert "http://localhost:5173" in origins


def test_missing_artifacts_message(tmp_path):
    import pytest
    from app.services.store import ArtifactsMissing, Store
    with pytest.raises(ArtifactsMissing, match="build_all"):
        Store(tmp_path)
