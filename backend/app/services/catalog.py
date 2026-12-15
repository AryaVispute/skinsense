"""Product search, detail, similar products and dupes."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from ml.clustering import FLAG_LABELS, HIGHLIGHT_FLAGS
from ml.similarity import SKIN_TYPES

from .ingredients import FLAG_KINDS, active_class_of, concerns_for_class, flag_of
from .store import Store, clean

CARD_COLUMNS = {
    "product_id": "product_id", "product_name": "name", "brand_name": "brand", "price_usd": "price_usd",
    "size": "size", "secondary_category": "secondary_category", "tertiary_category": "tertiary_category",
    "avg_rating": "rating", "review_count": "review_count", "sentiment_score": "sentiment_score",
    "cluster_id": "cluster_id", "cluster_name": "cluster_name",
}
# sort key -> (column, default descending?)
SORTS = {"rating": ("bayes_rating", True), "sentiment": ("sentiment_score", True),
         "price": ("price_usd", False), "popularity": ("loves_count", True)}


def cards(df: pd.DataFrame) -> list[dict]:
    out = df[list(CARD_COLUMNS)].rename(columns=CARD_COLUMNS)
    return [{k: clean(v) for k, v in rec.items()} for rec in out.to_dict("records")]


def card(store: Store, product_id: str) -> dict:
    return cards(store.products.iloc[[store.row[product_id]]])[0]


def highlight_key(value: str) -> str | None:
    """'fragrance free' / 'Fragrance-Free' / 'fragrance_free' -> 'fragrance_free'."""
    v = value.strip().lower().replace("-", " ").replace("_", " ")
    for key, label in FLAG_LABELS.items():
        if v in (key.replace("_", " "), label.lower().replace("-", " ")):
            return key
    return None


def _category_mask(p: pd.DataFrame, category: str) -> pd.Series:
    c = category.strip().lower()
    return (p["secondary_category"].str.lower() == c) | (p["tertiary_category"].str.lower() == c)


def search(store: Store, q: str | None = None, category: str | None = None, brand: str | None = None,
           min_price: float | None = None, max_price: float | None = None, cluster_id: int | None = None,
           highlights: list[str] | None = None, sort: str = "popularity", order: str | None = None,
           page: int = 1, limit: int = 20) -> dict:
    p = store.products
    mask = pd.Series(True, index=p.index)
    if q:
        for token in q.lower().split():           # every word must appear in "brand name"
            mask &= p["search_text"].str.contains(token, regex=False)
    if category:
        mask &= _category_mask(p, category)
    if brand:
        mask &= p["brand_name"].str.lower() == brand.strip().lower()
    if min_price is not None:
        mask &= p["price_usd"] >= min_price
    if max_price is not None:
        mask &= p["price_usd"] <= max_price
    if cluster_id is not None:
        mask &= p["cluster_id"] == cluster_id
    for key in highlights or []:
        mask &= p[key] == 1
    hits = p[mask]
    col, desc = SORTS[sort]
    if order is not None:
        desc = order == "desc"
    hits = hits.sort_values([col, "loves_count"], ascending=[not desc, False], na_position="last")
    total = len(hits)
    start = (page - 1) * limit
    return {"total": total, "page": page, "limit": limit, "pages": max(1, math.ceil(total / limit)),
            "items": cards(hits.iloc[start:start + limit])}


def ingredient_infos(ingredients: list[str], vocabulary: set[str] | None = None) -> list[dict]:
    out = []
    for pos, ing in enumerate(ingredients, start=1):
        cls = active_class_of(ing)
        out.append({"name": ing, "position": pos, "is_key_active": cls is not None,
                    "active_class": cls.label if cls else None,
                    "targets": [k.replace("_", " ") for k in concerns_for_class(cls.key)] if cls else [],
                    "flag": flag_of(ing)})
    return out


def flagged_infos(ingredients: list[str]) -> list[dict]:
    out = []
    for ing in ingredients:
        kind = flag_of(ing)
        if kind:
            label, reason = FLAG_KINDS[kind]
            out.append({"name": ing, "kind": kind, "label": label, "reason": reason})
    return out


def _sentiment(r: pd.Series, suffix: str = "") -> dict | None:
    score = r[f"sentiment_score{suffix}"]
    if pd.isna(score):
        return None
    return {"score": clean(score), "pct_positive": clean(r[f"pct_positive{suffix}"]),
            "pct_negative": clean(r[f"pct_negative{suffix}"]),
            "n_reviews_scored": int(r[f"n_reviews_scored{suffix}"])}


def detail(store: Store, product_id: str) -> dict:
    r = store.product(product_id)
    ings = r["ingredients_list"]
    infos = ingredient_infos(ings)
    return {
        **card(store, product_id),
        "price_per_ml": clean(r["price_per_ml"]), "size_ml": clean(r["size_ml"]),
        "loves_count": int(r["loves_count"]),
        "highlights": r["highlights_list"],
        "highlight_flags": r["highlight_flags"],
        "ingredients": infos,
        "key_actives": [i["name"] for i in infos if i["is_key_active"]],
        "flagged_ingredients": flagged_infos(ings),
        "reviews": {"review_count": int(r["review_count"]), "avg_rating": clean(r["avg_rating"]),
                    "pct_recommended": clean(r["pct_recommended"])},
        "sentiment": _sentiment(r) or {"score": None, "pct_positive": None, "pct_negative": None,
                                       "n_reviews_scored": 0},
        "by_skin_type": {s: {"avg_rating": clean(r[f"avg_rating_{s}"]),
                             "review_count": int(r[f"review_count_{s}"]),
                             "sentiment": _sentiment(r, f"_{s}")} for s in SKIN_TYPES},
        "pros": clean(r["top_positive_phrases"]) or [],
        "cons": clean(r["top_negative_phrases"]) or [],
        "cluster": {"id": int(r["cluster_id"]), "name": r["cluster_name"]},
        "map": {"x": float(r["x"]), "y": float(r["y"])},
    }


def explain_shared(shared: list[str]) -> str:
    if not shared:
        return "Few ingredients in common."
    marked = [f"{s} (key active)" if active_class_of(s) else s for s in shared[:3]]
    return "Shares " + ", ".join(marked) + (" and more" if len(shared) > 3 else "") + "."


def _merge_cards(store: Store, df: pd.DataFrame) -> list[dict]:
    rows = store.products.iloc[[store.row[pid] for pid in df["product_id"]]]
    return cards(rows)


def similar(store: Store, product_id: str, k: int = 10, same_category: bool = False,
            max_price: float | None = None, skin_type: str | None = None,
            max_per_brand: int | None = 2) -> dict:
    res = store.engine.find_similar(product_id, k=k, same_category=same_category, max_price=max_price,
                                    skin_type=skin_type, max_per_brand=max_per_brand)
    results = []
    for c, (_, m) in zip(_merge_cards(store, res), res.iterrows()):
        shared = list(m["shared_ingredients"])
        results.append({**c, "similarity": round(float(m["similarity"]), 4),
                        "final_score": round(float(m.get("final_score", m["similarity"])), 4),
                        "sentiment_used": clean(m.get("sentiment")) if m.get("sentiment_source") != "none" else None,
                        "sentiment_source": m.get("sentiment_source", "none"),
                        "shared_ingredients": shared, "explanation": explain_shared(shared)})
    return {"query": card(store, product_id), "skin_type": skin_type, "results": results}


def dupes(store: Store, product_id: str, k: int = 5, min_similarity: float = 0.2) -> dict:
    res = store.engine.find_dupes(product_id, k=k, min_similarity=min_similarity)
    results = []
    for c, (_, m) in zip(_merge_cards(store, res), res.iterrows()):
        shared = list(m["shared_ingredients"])
        unit = "per mL" if m["compared_by"] == "price_per_ml" else "on price"
        results.append({**c, "similarity": round(float(m["similarity"]), 4),
                        "savings_pct": round(float(m["savings_pct"]), 1),
                        "compared_by": m["compared_by"], "price_per_ml": clean(m["price_per_ml"]),
                        "shared_ingredients": shared,
                        "explanation": f"{m['savings_pct']:.0f}% cheaper {unit}. {explain_shared(shared)}"})
    return {"query": card(store, product_id), "results": results}


# --------------------------------------------------------------------------
# Clusters
# --------------------------------------------------------------------------

SUMMARY_KEYS = ["id", "name", "description", "size", "median_price", "median_price_per_ml",
                "avg_sentiment", "avg_rating", "top_ingredients", "top_categories", "common_highlights"]


def cluster_summaries(store: Store) -> dict:
    m = store.clusters_meta
    return {"k": m["k"], "map_method": m["map_method"], "silhouette": m["silhouette"],
            "clusters": [{k: c[k] for k in SUMMARY_KEYS} for c in m["clusters"]]}


def cluster_detail(store: Store, cluster_id: int, top: int = 10) -> dict:
    c = store.clusters[cluster_id]
    members = store.products[store.products["cluster_id"] == cluster_id]
    best = members.sort_values("bayes_rating", ascending=False).head(top)
    points = members[["product_id", "product_name", "x", "y"]].rename(columns={"product_name": "name"})
    return {**{k: c[k] for k in SUMMARY_KEYS},
            "top_subcategories": c["top_subcategories"],
            "distinctive_highlights": c["distinctive_highlights"],
            "pct_no_highlights": c["pct_no_highlights"],
            "top_products": cards(best),
            "points": [{k: clean(v) for k, v in rec.items()} for rec in points.to_dict("records")]}


def cluster_map(store: Store) -> list[dict]:
    cols = {"product_id": "product_id", "product_name": "name", "brand_name": "brand", "x": "x", "y": "y",
            "cluster_id": "cluster_id", "cluster_name": "cluster_name", "price_usd": "price_usd"}
    df = store.products[list(cols)].rename(columns=cols)
    return [{k: clean(v) for k, v in rec.items()} for rec in df.to_dict("records")]


# --------------------------------------------------------------------------
# Meta
# --------------------------------------------------------------------------

def meta(store: Store) -> dict:
    from .ingredients import AVOID_GROUPS, CONCERNS
    p = store.products
    cats = []
    for sec, g in p.groupby("secondary_category"):
        subs = g["tertiary_category"].value_counts()
        cats.append({"name": sec, "count": len(g),
                     "subcategories": [{"name": n, "count": int(c)} for n, c in subs.items()]})
    cats.sort(key=lambda c: -c["count"])
    brands = p["brand_name"].value_counts().sort_index(key=lambda s: s.str.lower())
    stats = {"n_products": len(p), "n_brands": int(p["brand_name"].nunique()),
             "n_unique_ingredients": len(store.ingredient_rows),
             "n_reviews": int(p["review_count"].sum()),
             "n_reviews_scored": int(p["n_reviews_scored"].fillna(0).sum()),
             "n_clusters": len(store.clusters)}
    return {
        "n_products": len(p),
        "stats": stats,
        "categories": cats,
        "brands": [{"name": n, "count": int(c)} for n, c in brands.items()],
        "price_range": {"min": float(p["price_usd"].min()), "max": float(p["price_usd"].max())},
        "skin_types": list(SKIN_TYPES),
        "concerns": [{"key": c.key, "label": c.label, "description": c.description} for c in CONCERNS.values()],
        "highlights": [{"key": f, "label": FLAG_LABELS[f], "count": int(p[f].sum())} for f in HIGHLIGHT_FLAGS],
        "avoid_groups": [{"key": k, "label": k, "description": v[0]} for k, v in AVOID_GROUPS.items()],
        "clusters": [{"id": c["id"], "name": c["name"]} for c in store.clusters_meta["clusters"]],
        "sort_options": list(SORTS),
    }
