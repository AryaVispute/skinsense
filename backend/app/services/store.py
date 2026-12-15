"""Load every runtime artifact once and precompute what the endpoints need."""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from ml.clustering import FLAG_LABELS, HIGHLIGHT_FLAGS, highlight_flags
from ml.similarity import SKIN_TYPES, SimilarityEngine

from .ingredients import CONCERNS, active_class_of, flag_of, reason_phrase

REQUIRED_FILES = [
    "manifest.json", "products_api.parquet", "clusters.json", "insights.json",
    "similarity/tfidf_matrix.npz", "similarity/product_index.parquet",
    "similarity/config.json", "similarity/vectorizer.joblib",
]
# Bayesian rating prior: a product's rating is shrunk toward the catalogue mean as if
# it had PRIOR_REVIEWS extra average reviews, so 5.0★ from 3 reviews doesn't outrank
# 4.7★ from 3,000.
PRIOR_REVIEWS = 50


class ArtifactsMissing(RuntimeError):
    pass


def clean(value):
    """NaN/NA -> None, numpy scalars -> Python, arrays -> lists (JSON-safe)."""
    if value is None:
        return None
    if isinstance(value, (np.ndarray, list, tuple)):
        return [clean(v) for v in value]
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (float, np.floating)):
        return None if math.isnan(value) else float(value)
    if value is pd.NA:
        return None
    return value


@dataclass
class ConcernMatch:
    score: float
    evidence: list[tuple[float, str, str | None]]   # (weight, subject, concern label | None)
    penalties: list[tuple[float, str]]              # (penalty, warning text)


class Store:
    """All artifacts, in memory. Row i of `products` == row i of the TF-IDF matrix."""

    def __init__(self, data_dir: Path):
        data_dir = Path(data_dir)
        missing = [f for f in REQUIRED_FILES if not (data_dir / f).exists()]
        if missing:
            raise ArtifactsMissing(
                f"Missing artifacts in {data_dir}: {', '.join(missing)}. "
                f"Build them with `python ml/build_all.py` (or set SKINSENSE_DATA_DIR).")
        self.data_dir = data_dir
        self.manifest = json.loads((data_dir / "manifest.json").read_text())
        self.insights = json.loads((data_dir / "insights.json").read_text())
        self.clusters_meta = json.loads((data_dir / "clusters.json").read_text())
        self.clusters = {c["id"]: c for c in self.clusters_meta["clusters"]}

        p = pd.read_parquet(data_dir / "products_api.parquet")
        self.engine = SimilarityEngine.load(data_dir / "similarity", sentiment_path=None)
        self.engine.attach_sentiment(p)
        if list(p["product_id"]) != list(self.engine.index["product_id"]):
            raise ArtifactsMissing("products_api.parquet is out of sync with the similarity index; "
                                   "re-run `python ml/build_all.py`.")

        p["ingredients_list"] = [list(x) if x is not None else [] for x in p["ingredients_list"]]
        p["highlights_list"] = [list(x) if x is not None else [] for x in p["highlights_list"]]
        p["cluster_name"] = p["cluster_id"].map(lambda c: self.clusters[c]["name"])
        flags = highlight_flags(p["highlights_list"])
        p = pd.concat([p, flags], axis=1)
        p["highlight_flags"] = [[f for f in HIGHLIGHT_FLAGS if row[f]] for _, row in flags.iterrows()]

        # Review-count-aware rating (see PRIOR_REVIEWS) and its percentile.
        rated = p["avg_rating"].notna()
        self.mean_rating = float(p.loc[rated, "avg_rating"].mean())
        n = p["review_count"].where(rated, 0)
        p["bayes_rating"] = (n * p["avg_rating"].fillna(0) + PRIOR_REVIEWS * self.mean_rating) / (n + PRIOR_REVIEWS)
        p["rating_pct"] = p["bayes_rating"].rank(pct=True)

        p["search_text"] = (p["brand_name"] + " " + p["product_name"]).str.lower()
        self.products = p
        self.row = {pid: i for i, pid in enumerate(p["product_id"])}

        # Ingredient name -> product rows (full lists, not only the min_df=2 vocabulary).
        self.ingredient_rows: dict[str, set[int]] = {}
        for i, ings in enumerate(p["ingredients_list"]):
            for ing in ings:
                self.ingredient_rows.setdefault(ing, set()).add(i)
        self.flagged = [[(ing, flag_of(ing)) for ing in ings if flag_of(ing)] for ings in p["ingredients_list"]]
        self.concern_matches = {key: [self._concern_match(i, key) for i in range(len(p))]
                                for key in CONCERNS}

    # ---- lookups ----

    @property
    def built_at(self) -> str:
        return self.manifest.get("generated_at", "unknown")

    def has(self, product_id: str) -> bool:
        return product_id in self.row

    def product(self, product_id: str) -> pd.Series:
        return self.products.iloc[self.row[product_id]]

    def cluster_name(self, cluster_id: int) -> str:
        return self.clusters[cluster_id]["name"]

    # ---- concern scoring (precomputed per product) ----

    def _concern_match(self, i: int, key: str) -> ConcernMatch:
        """Evidence that product i addresses a concern.

        Each piece of evidence (an active ingredient class or a Sephora highlight)
        has a weight in [0, 1]; they combine as a "noisy OR",
            score = 1 - prod(1 - w_i),
        so more evidence raises the score with diminishing returns and never
        exceeds 1. Penalties (e.g. fragrance for sensitive skin) are subtracted.
        """
        c = CONCERNS[key]
        row = self.products.iloc[i]
        evidence: dict[str, tuple[float, str, str | None]] = {}
        for ing in row["ingredients_list"]:
            cls = active_class_of(ing)
            if cls is not None and cls.key in c.actives and cls.key not in evidence:
                evidence[cls.key] = (c.actives[cls.key], f"Contains {ing}{reason_phrase(cls, ing)}", c.label)
        for flag, w in c.flags.items():
            if row[flag]:
                evidence[f"flag:{flag}"] = (w, f"Sephora tags it “{FLAG_LABELS[flag]}”", None)
        miss = 1.0
        for w, _, _ in evidence.values():
            miss *= 1 - w
        penalties = []
        seen = set()
        for ing, kind in self.flagged[i]:
            if kind in c.penalties and kind not in seen:
                seen.add(kind)
                penalties.append((c.penalties[kind], f"Contains {ing} (may irritate sensitive skin)"))
        for ing in row["ingredients_list"]:
            cls = active_class_of(ing)
            if cls is not None and cls.key in c.penalties and cls.key not in seen:
                seen.add(cls.key)
                penalties.append((c.penalties[cls.key],
                                  f"Contains {ing}{reason_phrase(cls, ing)} (can sting sensitive skin)"))
        score = max(0.0, (1 - miss) - sum(w for w, _ in penalties))
        return ConcernMatch(score, sorted(evidence.values(), reverse=True), penalties)

    # ---- sentiment ----

    def sentiment_for(self, i: int, skin_type: str | None) -> tuple[float | None, float | None, int, str]:
        """(sentiment score, % positive, n reviews, source) using the skin type's
        reviews when there are enough (the column is NaN below 10), else overall."""
        r = self.products.iloc[i]
        if skin_type in SKIN_TYPES and pd.notna(r[f"sentiment_score_{skin_type}"]):
            return (float(r[f"sentiment_score_{skin_type}"]), float(r[f"pct_positive_{skin_type}"]),
                    int(r[f"n_reviews_scored_{skin_type}"]), skin_type)
        if pd.notna(r["sentiment_score"]):
            return (float(r["sentiment_score"]), float(r["pct_positive"]),
                    int(r["n_reviews_scored"]), "overall")
        return None, None, 0, "none"
