"""Ingredient-based product similarity: TF-IDF + position weights + cosine similarity.

Usage:  python ml/similarity.py [--products data/processed/products_clean.parquet]
                                [--out data/processed/similarity]

Builds the artifacts, prints an evaluation and example recommendations.
Load the artifacts later (e.g. in the backend) with:

    from ml.similarity import SimilarityEngine
    engine = SimilarityEngine.load("data/processed/similarity")   # also reads config.json
    engine.find_similar("P469502", k=10)

How it works
------------
1. Each product's ingredient list becomes a vector with one dimension per
   ingredient (the full name, e.g. "sodium hyaluronate", is one token).
2. Each entry = TF-IDF weight x position weight:
   * IDF (inverse document frequency) = ln((1 + N) / (1 + df)) + 1, where df is
     how many products contain the ingredient. Water is in ~90% of products, so
     its IDF is ~1.1; an ingredient in only a few products gets ~7. Common base
     ingredients therefore count little, distinctive actives count a lot.
   * Position weight: ingredient lists are ordered by concentration, so
         w(position) = 1             for positions 1-10
                     = 10 / position for later positions (20th -> 0.5, 40th -> 0.25)
   * Active ingredients are exempt from position decay. Actives work at low
     concentrations, so they often sit late in the list (retinol is #23 of 31 in
     The INKEY List's retinol serum) even though they define the product.
     HERO_ACTIVES (retinoids, acids, vitamin C, UV filters...) get a fixed weight
     ACTIVE_MULTIPLIER (2.5); SUPPORTING_ACTIVES (hyaluronic acid, peptides,
     ceramides...) get 1.0.
3. Vectors are L2-normalized, so cosine similarity = dot product, in [0, 1].
   Because it's a dot product, each shared ingredient contributes
   x_a[i] * x_b[i] to the score: those contributions are the explanation.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from scipy import sparse
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PRODUCTS = ROOT / "data" / "processed" / "products_clean.parquet"
DEFAULT_ARTIFACTS = ROOT / "data" / "processed" / "similarity"
# Built by ml/sentiment.py. SimilarityEngine.load() attaches it when it sits next to
# the artifacts folder, enabling sentiment-aware re-ranking in find_similar().
SENTIMENT_FILENAME = "product_sentiment.parquet"
SKIN_TYPES = ("dry", "oily", "combination", "normal")

# Re-ranking: final_score = similarity * (1 + SENTIMENT_WEIGHT * sentiment), where
# sentiment is a product's mean P(positive) - P(negative) in [-1, 1]. Chosen in
# notebooks/03_sentiment.ipynb.
SENTIMENT_WEIGHT = 0.3

SEPARATOR = " | "
FULL_WEIGHT_POSITIONS = 10

# Chosen with active_multiplier_sweep() (see notebooks/02_similarity.ipynb): 2.5 is the
# smallest multiplier where a retinol serum's top matches all contain a retinoid; above
# it, the share of matches sharing the hero active barely improves while the
# same-subcategory rate keeps falling.
ACTIVE_MULTIPLIER = 2.5

# Well-known skincare actives, spelled as ml/clean.py normalizes them (plus variant
# spellings found in the data). Two tiers:
#   HERO actives define what a product *does* (retinol serum, BHA exfoliant, sunscreen):
#     no position decay AND weight ACTIVE_MULTIPLIER.
#   SUPPORTING actives are everywhere (sodium hyaluronate is in ~40% of products) and
#     rarely define a product: no position decay, but weight 1.0. Boosting them too
#     made a retinol serum's top match a peptide eye cream with no retinoid.
# "ascorbyl palmitate" is left out: it's mostly used as an antioxidant preservative.
HERO_ACTIVES = frozenset({
    # retinoids & alternatives
    "retinol", "retinal", "retinaldehyde", "hydroxypinacolone retinoate",
    "retinyl palmitate", "bakuchiol",
    # exfoliating acids
    "salicylic acid", "glycolic acid", "lactic acid", "mandelic acid", "azelaic acid",
    # vitamin C and derivatives
    "ascorbic acid", "l-ascorbic acid", "3-o-ethyl ascorbic acid", "ethyl ascorbic acid",
    "tetrahexyldecyl ascorbate", "ascorbyl glucoside", "magnesium ascorbyl phosphate",
    "sodium ascorbyl phosphate",
    # brightening
    "niacinamide", "tranexamic acid", "alpha-arbutin", "alpha arbutin",
    # acne
    "benzoyl peroxide", "sulfur",
    # UV filters (mineral + chemical)
    "zinc oxide", "titanium dioxide", "ci 77891/titanium dioxide", "titanium dioxide/ci 77891",
    "avobenzone", "homosalate", "octisalate", "octocrylene", "octinoxate",
    "ethylhexyl methoxycinnamate", "oxybenzone", "benzophenone-3",
})
SUPPORTING_ACTIVES = frozenset({
    # hydration & barrier
    "hyaluronic acid", "sodium hyaluronate", "ceramide np", "ceramide ap", "ceramide eop",
    "panthenol", "squalane",
    # peptides
    "acetyl hexapeptide-8", "palmitoyl tetrapeptide-7", "palmitoyl tripeptide-1",
    "palmitoyl pentapeptide-4", "copper tripeptide-1",
    # soothing (centella)
    "centella asiatica extract", "centella asiatica leaf extract", "madecassoside", "asiaticoside",
})
ACTIVE_INGREDIENTS = HERO_ACTIVES | SUPPORTING_ACTIVES
ML_PER_FL_OZ = 29.5735
INDEX_COLUMNS = [
    "product_id", "product_name", "brand_name", "price_usd", "size", "size_ml",
    "price_per_ml", "secondary_category", "tertiary_category", "variant_key",
]

# Products used to sanity-check the engine (well-known, one per product type).
EXAMPLE_PRODUCTS = {
    "Retinol serum": "P443842",       # The INKEY List Retinol Anti-Aging Serum
    "Vitamin C serum": "P400259",     # Drunk Elephant C-Firma Fresh Vitamin-C Day Serum
    "BHA exfoliant": "P469502",       # Paula's Choice Skin Perfecting 2% BHA Liquid Exfoliant
    "Basic moisturizer": "P381030",   # CLINIQUE Dramatically Different Moisturizing Lotion+
    "Sunscreen": "P454380",           # Supergoop! Unseen Sunscreen SPF 40
}


# --------------------------------------------------------------------------
# Feature helpers
# --------------------------------------------------------------------------

def split_ingredients(text: str) -> list[str]:
    """Tokenizer: one token per full ingredient name ("a | b c" -> ["a", "b c"])."""
    if not isinstance(text, str):
        return []
    return [t.strip() for t in text.split("|") if t.strip()]


def position_weight(position: int) -> float:
    """Weight for an ingredient at 1-indexed `position` in the list."""
    if position <= FULL_WEIGHT_POSITIONS:
        return 1.0
    return FULL_WEIGHT_POSITIONS / position


def ingredient_weight(ingredient: str, position: int,
                      active_multiplier: float | None = ACTIVE_MULTIPLIER) -> float:
    """Weight of one ingredient in a product's vector (before IDF).

    hero active       -> active_multiplier (no position decay)
    supporting active -> 1.0 (no position decay)
    anything else     -> position_weight(position)
    active_multiplier=None turns the active rules off (position weight only).
    """
    if active_multiplier is not None:
        if ingredient in HERO_ACTIVES:
            return active_multiplier
        if ingredient in SUPPORTING_ACTIVES:
            return 1.0
    return position_weight(position)


def missing_actives(vocabulary) -> list[str]:
    """ACTIVE_INGREDIENTS names that don't occur in the vocabulary (2+ products)."""
    return sorted(ACTIVE_INGREDIENTS - set(vocabulary))


def parse_size_ml(size) -> float | None:
    """Parse "1.7 oz/ 50 mL" -> 50.0. Grams are treated as ≈ mL (fine for
    comparing similar products); a lone "oz" is converted from fluid ounces."""
    if not isinstance(size, str):
        return None
    s = size.lower()
    m = re.search(r"(\d*\.?\d+)\s*(ml|g)\b", s)
    if m:
        value = float(m.group(1))
    else:
        m = re.search(r"(\d*\.?\d+)\s*(fl\.?\s*)?oz\b", s)
        if not m:
            return None
        value = float(m.group(1)) * ML_PER_FL_OZ
    return value if value > 0 else None


def variant_key(brand: str, name: str) -> str:
    """Key shared by size variants of one product ("Mini C.E.O. Cream" == "C.E.O. Cream")."""
    text = f"{brand} {name}".lower()
    text = re.sub(r"\b(mini|travel size|jumbo|refill)\b", " ", text)
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def make_vectorizer() -> TfidfVectorizer:
    return TfidfVectorizer(
        tokenizer=split_ingredients,
        lowercase=False,      # already normalized in ml/clean.py
        token_pattern=None,   # silence the "tokenizer given" warning
        min_df=2,             # ignore ingredients found in only one product
        sublinear_tf=True,    # 1 + log(tf); see note in fit()
        norm=None,            # normalize after applying position weights
        dtype=np.float32,
    )


def weighted_tfidf(vectorizer: TfidfVectorizer, texts, use_position: bool = True,
                   active_multiplier: float | None = ACTIVE_MULTIPLIER) -> sparse.csr_matrix:
    """TF-IDF x ingredient weight (position / active rule), L2-normalized rows.

    use_position=False gives plain TF-IDF (no position or active weighting).
    """
    X = vectorizer.transform(texts).tocsr()
    if use_position:
        vocab = vectorizer.vocabulary_
        rows, cols, vals = [], [], []
        for i, text in enumerate(texts):
            # Position counts ALL ingredients (also ones dropped by min_df),
            # because position reflects concentration in the real product.
            for pos, ing in enumerate(split_ingredients(text), start=1):
                j = vocab.get(ing)
                if j is not None:
                    rows.append(i); cols.append(j)
                    vals.append(ingredient_weight(ing, pos, active_multiplier))
        P = sparse.csr_matrix((vals, (rows, cols)), shape=X.shape, dtype=np.float32)
        # Ingredients are de-duplicated per product, so each (i, j) appears once.
        X = X.multiply(P).tocsr()
    return normalize(X, norm="l2", copy=False).astype(np.float32)


def build_index(products: pd.DataFrame) -> pd.DataFrame:
    idx = products.reset_index(drop=True).copy()
    idx["size_ml"] = idx["size"].apply(parse_size_ml)
    idx["price_per_ml"] = idx["price_usd"] / idx["size_ml"]
    idx["variant_key"] = [variant_key(b, n) for b, n in zip(idx["brand_name"], idx["product_name"])]
    return idx[INDEX_COLUMNS]


# --------------------------------------------------------------------------
# Engine
# --------------------------------------------------------------------------

class SimilarityEngine:
    """Ingredient similarity over a fixed set of products (one row each)."""

    def __init__(self, vectorizer: TfidfVectorizer, matrix: sparse.csr_matrix, index: pd.DataFrame,
                 config: dict | None = None):
        self.vectorizer = vectorizer
        self.config = config or {}
        self.X = matrix.tocsr()
        self.index = index.reset_index(drop=True)
        self.features = np.asarray(vectorizer.get_feature_names_out())
        self._row = {pid: i for i, pid in enumerate(self.index["product_id"])}
        self.sentiment: pd.DataFrame | None = None

    def attach_sentiment(self, product_sentiment: pd.DataFrame) -> "SimilarityEngine":
        """Enable sentiment re-ranking (needs product_id, sentiment_score[_<skin>] columns)."""
        cols = ["sentiment_score"] + [f"sentiment_score_{st}" for st in SKIN_TYPES]
        present = [c for c in cols if c in product_sentiment]
        self.sentiment = product_sentiment.set_index("product_id")[present]
        return self

    # ---- construction / persistence ----

    @classmethod
    def fit(cls, products: pd.DataFrame, use_position: bool = True,
            active_multiplier: float | None = ACTIVE_MULTIPLIER) -> "SimilarityEngine":
        """Fit on recommendable products (needs product_id, ingredients_text, ...).

        Note: ingredients are de-duplicated per product, so every term frequency
        is 1 and sublinear_tf (1 + log tf) leaves it at 1. It's kept so the
        vectorizer stays well-behaved if a list ever repeats an ingredient.
        """
        products = products.reset_index(drop=True)
        texts = products["ingredients_text"].tolist()
        vec = make_vectorizer().fit(texts)
        X = weighted_tfidf(vec, texts, use_position=use_position, active_multiplier=active_multiplier)
        config = {
            "use_position": use_position,
            "full_weight_positions": FULL_WEIGHT_POSITIONS,
            "active_multiplier": active_multiplier if use_position else None,
            "hero_actives": sorted(HERO_ACTIVES),
            "supporting_actives": sorted(SUPPORTING_ACTIVES),
        }
        return cls(vec, X, build_index(products), config)

    def transform(self, texts) -> sparse.csr_matrix:
        """Vectorize new ingredient texts with the same settings used in fit()."""
        return weighted_tfidf(self.vectorizer, list(texts),
                              use_position=self.config.get("use_position", True),
                              active_multiplier=self.config.get("active_multiplier"))

    def save(self, out_dir: Path | str) -> None:
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        joblib.dump(self.vectorizer, out / "vectorizer.joblib")
        sparse.save_npz(out / "tfidf_matrix.npz", self.X)
        (out / "config.json").write_text(json.dumps(self.config, indent=2))
        self.index.rename_axis("row").reset_index().to_parquet(out / "product_index.parquet", index=False)

    @classmethod
    def load(cls, art_dir: Path | str = DEFAULT_ARTIFACTS,
             sentiment_path: Path | str | None = "auto") -> "SimilarityEngine":
        """Load artifacts. sentiment_path="auto" attaches ../product_sentiment.parquet
        if it exists; pass None to skip, or a path."""
        art = Path(art_dir)
        vec = joblib.load(art / "vectorizer.joblib")
        X = sparse.load_npz(art / "tfidf_matrix.npz")
        index = pd.read_parquet(art / "product_index.parquet").sort_values("row").drop(columns="row")
        cfg_path = art / "config.json"
        config = json.loads(cfg_path.read_text()) if cfg_path.exists() else {}
        engine = cls(vec, X, index, config)
        if sentiment_path == "auto":
            sentiment_path = art.parent / SENTIMENT_FILENAME
        if sentiment_path is not None and Path(sentiment_path).exists():
            engine.attach_sentiment(pd.read_parquet(sentiment_path))
        return engine

    # ---- queries ----

    def row_of(self, product_id: str) -> int:
        try:
            return self._row[product_id]
        except KeyError:
            raise KeyError(f"{product_id!r} is not a recommendable product") from None

    def ingredients_of(self, product_id: str) -> list[str]:
        """Ingredients of a product that are in the vocabulary (min_df=2)."""
        return self.features[self.X[self.row_of(product_id)].indices].tolist()

    def similarities(self, product_id: str) -> np.ndarray:
        """Cosine similarity of one product to every product (aligned with self.index)."""
        r = self.row_of(product_id)
        return (self.X @ self.X[r].T).toarray().ravel()

    def shared_ingredients(self, a: int, b: int, top: int = 5) -> list[str]:
        """Shared ingredients ranked by their contribution x_a[i] * x_b[i] to the score."""
        contrib = self.X[a].multiply(self.X[b]).tocoo()
        order = np.argsort(-contrib.data)[:top]
        return self.features[contrib.col[order]].tolist()

    def _candidates(self, product_id: str, exclude_variants: bool) -> tuple[int, pd.DataFrame]:
        r = self.row_of(product_id)
        cand = self.index.copy()
        cand["similarity"] = self.similarities(product_id)
        cand["_row"] = np.arange(len(cand))
        mask = cand["_row"] != r
        if exclude_variants:
            mask &= cand["variant_key"] != self.index.at[r, "variant_key"]
        return r, cand[mask]

    def _finish(self, r: int, top: pd.DataFrame, extra_cols: list[str]) -> pd.DataFrame:
        top = top.copy()
        top["shared_ingredients"] = [self.shared_ingredients(r, c) for c in top["_row"]]
        cols = ["product_id", "product_name", "brand_name", "price_usd", "similarity",
                "shared_ingredients", "secondary_category", "tertiary_category", *extra_cols]
        out = top[cols].reset_index(drop=True)
        out["similarity"] = out["similarity"].round(4)
        return out

    def sentiment_of(self, product_ids, skin_type: str | None = None) -> tuple[np.ndarray, np.ndarray]:
        """(sentiment in [-1, 1], source) per product. Uses the skin type's score when it
        exists (>= 10 reviews of that skin type), else the overall score, else 0 ("none")."""
        ids = pd.Index(product_ids)
        overall = self.sentiment["sentiment_score"].reindex(ids)
        value, source = overall.copy(), pd.Series("overall", index=ids, dtype=object)
        if skin_type is not None:
            skin = self.sentiment[f"sentiment_score_{skin_type}"].reindex(ids)
            value = skin.where(skin.notna(), overall)
            source = source.where(skin.isna(), skin_type)
        source = source.where(value.notna(), "none")
        return value.fillna(0.0).to_numpy(), source.to_numpy()

    def find_similar(self, product_id: str, k: int = 10, same_category: bool = False,
                     max_price: float | None = None, exclude_variants: bool = True,
                     max_per_brand: int | None = None, sentiment_weight: float | None = None,
                     skin_type: str | None = None) -> pd.DataFrame:
        """Top-k most similar products, with the 5 shared ingredients that matter most.

        exclude_variants drops other sizes of the query product (e.g. its mini);
        matches are always shown once each (their best-matching size).
        max_per_brand caps results per brand: products of one brand often share a
        base formula, so without a cap one brand can fill the whole list.

        Sentiment re-ranking (only when sentiment is attached, see attach_sentiment):
            final_score = similarity * (1 + sentiment_weight * sentiment)
        sentiment_weight defaults to SENTIMENT_WEIGHT; 0 turns re-ranking off.
        skin_type ("dry", "oily", "combination", "normal") uses reviews from people
        with that skin type when a product has enough of them.
        """
        if skin_type is not None and skin_type not in SKIN_TYPES:
            raise ValueError(f"skin_type must be one of {SKIN_TYPES}, got {skin_type!r}")
        w = SENTIMENT_WEIGHT if sentiment_weight is None else sentiment_weight
        rerank = self.sentiment is not None and w != 0

        r, cand = self._candidates(product_id, exclude_variants)
        if same_category:
            cand = cand[cand["secondary_category"] == self.index.at[r, "secondary_category"]]
        if max_price is not None:
            cand = cand[cand["price_usd"] <= max_price]
        extra = []
        if rerank:
            cand = cand.copy()
            cand["sentiment"], cand["sentiment_source"] = self.sentiment_of(cand["product_id"], skin_type)
            cand["final_score"] = cand["similarity"] * (1 + w * cand["sentiment"])
            extra = ["sentiment", "sentiment_source", "final_score"]
        cand = cand.sort_values("final_score" if rerank else "similarity", ascending=False)
        cand = cand.drop_duplicates("variant_key")      # one size per product
        if max_per_brand is not None:
            cand = cand[cand.groupby("brand_name").cumcount() < max_per_brand]
        out = self._finish(r, cand.head(k), extra)
        if rerank:
            out[["sentiment", "final_score"]] = out[["sentiment", "final_score"]].round(4)
        return out

    def find_dupes(self, product_id: str, k: int = 5, min_similarity: float = 0.2) -> pd.DataFrame:
        """Similar, cheaper products in the same secondary category.

        "Cheaper" compares price per mL when both sizes parse, otherwise the
        sticker price. Only matches with similarity >= min_similarity count,
        so a dupe is never just "something cheaper in the same aisle". The 0.2
        default is about the similarity of a typical product's 10th-best match.
        """
        r, cand = self._candidates(product_id, exclude_variants=True)
        me = self.index.loc[r]
        cand = cand[(cand["secondary_category"] == me["secondary_category"])
                    & (cand["similarity"] >= min_similarity)].copy()

        by_ml = cand["price_per_ml"].notna() & pd.notna(me["price_per_ml"])
        cand["compared_by"] = np.where(by_ml, "price_per_ml", "price")
        my_value = np.where(by_ml, me["price_per_ml"], me["price_usd"])
        their_value = np.where(by_ml, cand["price_per_ml"], cand["price_usd"])
        cand["savings_pct"] = (1 - their_value / my_value) * 100
        cand = cand[cand["savings_pct"] > 0]
        # one size per product: keep the best-value size of each match
        cand = cand.sort_values(["similarity", "savings_pct"], ascending=False).drop_duplicates("variant_key")

        out = self._finish(r, cand.nlargest(k, "similarity"),
                           ["size", "price_per_ml", "compared_by", "savings_pct"])
        out["price_per_ml"] = out["price_per_ml"].round(3)
        out["savings_pct"] = out["savings_pct"].round(1)
        return out


# --------------------------------------------------------------------------
# Evaluation
# --------------------------------------------------------------------------

def top_k_matches(engine: SimilarityEngine, k: int = 10, same_category: bool = False) -> np.ndarray:
    """Row indices of every product's top-k matches (self and size variants excluded)."""
    idx = engine.index
    S = (engine.X @ engine.X.T).toarray()
    vk = idx["variant_key"].to_numpy()
    S[vk[:, None] == vk[None, :]] = -np.inf          # self and size variants
    if same_category:
        sec = idx["secondary_category"].to_numpy(dtype=object)
        S[sec[:, None] != sec[None, :]] = -np.inf
    return np.argpartition(-S, k, axis=1)[:, :k]


def same_brand_rate(engine: SimilarityEngine, k: int = 10) -> float:
    """Share of top-k matches from the product's own brand (lower = more variety)."""
    brand = engine.index["brand_name"].to_numpy()
    return float((brand[top_k_matches(engine, k)] == brand[:, None]).mean())


def key_active_rate(engine: SimilarityEngine, products: pd.DataFrame, k: int = 10) -> float:
    """For products containing a hero active, share of top-k matches that contain its
    *key* hero active (its rarest one, by IDF). Measures "a retinol serum's matches
    have retinol". Supporting actives are ignored: almost everything has one."""
    vocab, idf = engine.vectorizer.vocabulary_, engine.vectorizer.idf_
    lists = [set(split_ingredients(t)) for t in products["ingredients_text"]]
    topk = top_k_matches(engine, k)
    rates = []
    for i, ings in enumerate(lists):
        actives = [a for a in ings & HERO_ACTIVES if a in vocab]
        if actives:
            key = max(actives, key=lambda a: idf[vocab[a]])
            rates.append(np.mean([key in lists[j] for j in topk[i]]))
    return float(np.mean(rates))


RETINOIDS = frozenset({"retinol", "retinal", "retinaldehyde", "hydroxypinacolone retinoate",
                       "retinyl palmitate"})


def retinoid_matches(engine: SimilarityEngine, product_id: str = EXAMPLE_PRODUCTS["Retinol serum"],
                     k: int = 5) -> int:
    """How many of the retinol example's top-k matches (max 2 per brand) contain a retinoid."""
    res = engine.find_similar(product_id, k=k, max_per_brand=2)
    return int(sum(bool(set(engine.ingredients_of(pid)) & RETINOIDS) for pid in res["product_id"]))


def active_multiplier_sweep(products: pd.DataFrame, multipliers=(1.0, 1.5, 2.0, 2.5, 3.0),
                            k: int = 10) -> pd.DataFrame:
    """Evaluate the engine for several active multipliers (plus 'no active rule')."""
    rows = []
    for m in (None, *multipliers):
        e = SimilarityEngine.fit(products, active_multiplier=m)
        rows.append({
            "active_multiplier": "off (step 3)" if m is None else m,
            "same_subcategory_pct": category_match_rate(e, k)["model"] * 100,
            "same_subcategory_within_category_pct": category_match_rate(e, k, same_category=True)["model"] * 100,
            "same_brand_pct": same_brand_rate(e, k) * 100,
            "shares_key_active_pct": key_active_rate(e, products, k) * 100,
            "retinol_example_top5_with_retinoid": retinoid_matches(e),
        })
    return pd.DataFrame(rows).round(1)


def category_match_rate(engine: SimilarityEngine, k: int = 10, same_category: bool = False) -> dict:
    """Proxy metric: share of each product's top-k matches with the same tertiary_category.

    same_category=True restricts matches to the product's secondary_category
    (like find_similar(same_category=True)); compare that with random_same_category.

    Baselines (exact expected values, no sampling):
      random_all:          k random other products from the whole pool
      random_same_category: k random others from the same secondary category
                            (a harder baseline: "just recommend another moisturizer")
    """
    idx = engine.index
    tert = idx["tertiary_category"].to_numpy(dtype=object)
    sec = idx["secondary_category"].to_numpy(dtype=object)
    has_tert = pd.notna(idx["tertiary_category"]).to_numpy()
    topk = top_k_matches(engine, k, same_category)

    model, rand_all, rand_sec = [], [], []
    n = len(idx)
    tert_counts = idx["tertiary_category"].value_counts()
    sec_counts = idx["secondary_category"].value_counts()
    pair_counts = idx.groupby(["secondary_category", "tertiary_category"]).size()
    for i in np.where(has_tert)[0]:
        model.append(np.mean(tert[topk[i]] == tert[i]))
        rand_all.append((tert_counts[tert[i]] - 1) / (n - 1))
        rand_sec.append((pair_counts[(sec[i], tert[i])] - 1) / max(sec_counts[sec[i]] - 1, 1))
    return {
        "products_evaluated": int(has_tert.sum()),
        "model": float(np.mean(model)),
        "random_all": float(np.mean(rand_all)),
        "random_same_category": float(np.mean(rand_sec)),
    }


def sentiment_weight_sweep(engine: SimilarityEngine, weights=(0, 0.15, 0.3, 0.5, 1.0),
                           k: int = 10, skin_type: str | None = None) -> pd.DataFrame:
    """Effect of the re-ranking weight w on every product's top-k (vectorized).

    For each w: mean sentiment of the top-k (the gain), mean ingredient similarity
    of the top-k (the cost), and overlap with the w=0 top-k (how much the list changes).
    Only products with sentiment are re-ranked; others count as neutral (0).
    """
    if engine.sentiment is None:
        raise ValueError("attach sentiment first")
    idx = engine.index
    S = (engine.X @ engine.X.T).toarray()
    vk = idx["variant_key"].to_numpy()
    S[vk[:, None] == vk[None, :]] = -np.inf
    sent, _ = engine.sentiment_of(idx["product_id"], skin_type)
    base = None
    rows = []
    for w in weights:
        final = S * (1 + w * sent[None, :])
        top = np.argsort(-final, axis=1)[:, :k]
        if base is None:
            base = top
        overlap = np.mean([len(set(a) & set(b)) / k for a, b in zip(top, base)])
        rows.append({
            "w": w,
            "mean_sentiment_topk": float(sent[top].mean()),
            "mean_similarity_topk": float(np.take_along_axis(S, top, 1).mean()),
            "overlap_with_w0_pct": overlap * 100,
            "pct_topk_negative_sentiment": float((sent[top] < 0).mean() * 100),
        })
    return pd.DataFrame(rows).round(4)


# --------------------------------------------------------------------------
# Script
# --------------------------------------------------------------------------

def recommendable_products(path: Path | str = DEFAULT_PRODUCTS) -> pd.DataFrame:
    products = pd.read_parquet(path)
    return products[products["is_recommendable"]].reset_index(drop=True)


def print_examples(engine: SimilarityEngine, k: int = 5) -> None:
    """Top-k matches (max 2 per brand) and up to 3 dupes for each example product."""
    for label, pid in EXAMPLE_PRODUCTS.items():
        me = engine.index.loc[engine.row_of(pid)]
        print(f"\n{'=' * 78}\n{label}: {me['brand_name']} — {me['product_name']} (${me['price_usd']:.2f})")
        print("=" * 78)
        for _, m in engine.find_similar(pid, k=k, max_per_brand=2).iterrows():
            print(f"  {m['similarity']:.3f}  {m['brand_name']} — {m['product_name']} (${m['price_usd']:.2f})")
            print(f"         shared: {', '.join(m['shared_ingredients'])}")
        dupes = engine.find_dupes(pid, k=3)
        print("  Dupes (cheaper, same category):" + ("" if len(dupes) else " none above threshold"))
        for _, d in dupes.iterrows():
            print(f"    {d['similarity']:.3f}  {d['brand_name']} — {d['product_name']} "
                  f"(${d['price_usd']:.2f}, {d['savings_pct']:.0f}% cheaper by {d['compared_by']})")


def evaluation_table(engine: SimilarityEngine, plain: SimilarityEngine | None = None) -> pd.DataFrame:
    """Tertiary-category match rate of top-10 matches: engine vs random, both search modes."""
    rows = []
    for same in (False, True):
        res = category_match_rate(engine, same_category=same)
        scope = "same secondary category" if same else "all products"
        rows.append((scope, "TF-IDF + position + actives", res["model"]))
        if plain is not None:
            rows.append((scope, "TF-IDF only (no position)",
                         category_match_rate(plain, same_category=same)["model"]))
        rows.append((scope, "random baseline",
                     res["random_same_category"] if same else res["random_all"]))
    return pd.DataFrame(rows, columns=["search_scope", "method", "tertiary_match_rate"])


def print_evaluation(engine: SimilarityEngine, plain: SimilarityEngine | None = None) -> None:
    n = category_match_rate(engine)["products_evaluated"]
    print(f"\nShare of top-10 matches with the same tertiary_category ({n:,} products):")
    for scope, grp in evaluation_table(engine, plain).groupby("search_scope", sort=False):
        print(f"  searching {scope}:")
        for _, row in grp.iterrows():
            print(f"    {row['method']:28s} {row['tertiary_match_rate']:.1%}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--products", type=Path, default=DEFAULT_PRODUCTS)
    ap.add_argument("--out", type=Path, default=DEFAULT_ARTIFACTS)
    args = ap.parse_args()

    products = recommendable_products(args.products)
    engine = SimilarityEngine.fit(products)
    engine.save(args.out)
    print(f"Recommendable products: {len(products):,}")
    print(f"Ingredient vocabulary (min_df=2): {len(engine.features):,} ingredients")
    print(f"Sizes parsed to mL: {engine.index['size_ml'].notna().sum():,} / {len(engine.index):,}")
    print(f"Saved artifacts to {args.out}")

    missing = missing_actives(engine.features)
    print(f"\nActive ingredients ({len(HERO_ACTIVES)} hero, {len(SUPPORTING_ACTIVES)} supporting): "
          f"{len(ACTIVE_INGREDIENTS) - len(missing)} of "
          f"{len(ACTIVE_INGREDIENTS)} found in the vocabulary. Not found: {', '.join(missing) or 'none'}")

    print(f"\nActive multiplier sweep (top-10 matches, all metrics in %):")
    print(active_multiplier_sweep(products).to_string(index=False))
    print(f"Using ACTIVE_MULTIPLIER = {ACTIVE_MULTIPLIER}")

    plain = SimilarityEngine.fit(products, use_position=False)
    print_evaluation(engine, plain)

    print_examples(engine)


if __name__ == "__main__":
    # Run via the importable module so the pickled vectorizer references
    # ml.similarity.split_ingredients, not __main__.split_ingredients (which only
    # this script could load back).
    import sys
    sys.path.insert(0, str(ROOT))
    from ml.similarity import main as _main
    _main()
