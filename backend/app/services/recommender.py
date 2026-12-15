"""POST /recommend: rank products for a skin type, concerns and constraints.

Scoring
-------
1. Hard filters (never violated): category, max_price, avoid_ingredients.
   A product is dropped if ANY of its ingredients matches an avoid rule
   (see ingredients.avoid_rule). With concerns, products matching none of them
   are dropped too.
2. Three components, each in [0, 1]:
   * concern_match: for each concern, evidence from active ingredients and Sephora
     highlights combined as a noisy OR (1 - prod(1 - w)), minus penalties (e.g.
     fragrance for sensitivity). Averaged over the requested concerns, so a product
     covering all of them beats one that nails only one.
   * sentiment: review sentiment from people with the user's skin type when the
     product has >= 10 such reviews, else from all reviews. Mapped from [-1, 1] to
     [0, 1] and shrunk toward neutral (0.5) when based on few reviews:
         s = 0.5 + (s01 - 0.5) * n / (n + 20)
   * rating: percentile of the Bayesian star rating, (n*avg + 50*mean) / (n + 50),
     so more reviews = more trust in the stars.
3. score = 0.5 * concern_match + 0.3 * sentiment + 0.2 * rating
   (no concerns given: 0.6 * sentiment + 0.4 * rating).
   Concern fit leads because it's what the user asked for; sentiment beats stars
   because it can be skin-type specific; stars add a popularity-aware tiebreak.
4. Diversity: at most max_per_brand products per brand, one size per product.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ml.similarity import SKIN_TYPES

from .catalog import _category_mask, cards
from .ingredients import CONCERNS, avoid_rule
from .store import Store

WEIGHTS = {"concern_match": 0.5, "sentiment": 0.3, "rating": 0.2}
WEIGHTS_NO_CONCERNS = {"sentiment": 0.6, "rating": 0.4}
SENTIMENT_SHRINK = 20          # reviews at which sentiment counts half
MAX_REASONS = 5


def _avoid(store: Store, terms: list[str]) -> tuple[set[int], list[dict]]:
    excluded, info = set(), []
    for term in terms:
        rule = avoid_rule(term)
        if rule is None:
            continue
        names = sorted(n for n in store.ingredient_rows if rule.predicate(n))
        for n in names:
            excluded |= store.ingredient_rows[n]
        info.append({"term": term, "interpreted_as": rule.interpreted_as,
                     "n_ingredients_matched": len(names),
                     "examples": sorted(names, key=lambda n: -len(store.ingredient_rows[n]))[:5]})
    return excluded, info


def recommend(store: Store, skin_type: str | None = None, concerns: list[str] | None = None,
              category: str | None = None, max_price: float | None = None,
              avoid_ingredients: list[str] | None = None, k: int = 10,
              max_per_brand: int | None = 2) -> dict:
    p = store.products
    concerns = list(concerns or [])
    mask = pd.Series(True, index=p.index)
    if category:
        mask &= _category_mask(p, category)
    if max_price is not None:
        mask &= p["price_usd"] <= max_price
    excluded, avoid_info = _avoid(store, avoid_ingredients or [])
    n_excluded = int(mask.iloc[sorted(excluded)].sum()) if excluded else 0
    if excluded:
        mask.iloc[sorted(excluded)] = False
    rows = np.flatnonzero(mask.to_numpy())

    # --- components ---
    sent = np.empty(len(rows)); sent_info = []
    for j, i in enumerate(rows):
        s, pct, n, src = store.sentiment_for(i, skin_type)
        s01 = 0.5 if s is None else (s + 1) / 2
        sent[j] = 0.5 + (s01 - 0.5) * n / (n + SENTIMENT_SHRINK)
        sent_info.append((pct, n, src))
    rating = p["rating_pct"].to_numpy()[rows]

    if concerns:
        matches = [[store.concern_matches[c][i] for c in concerns] for i in rows]
        concern = np.array([np.mean([m.score for m in ms]) for ms in matches])
        keep = concern > 0
        score = (WEIGHTS["concern_match"] * concern + WEIGHTS["sentiment"] * sent
                 + WEIGHTS["rating"] * rating)
        weights = WEIGHTS
    else:
        matches = [[] for _ in rows]
        concern = np.full(len(rows), np.nan)
        keep = np.ones(len(rows), bool)
        score = WEIGHTS_NO_CONCERNS["sentiment"] * sent + WEIGHTS_NO_CONCERNS["rating"] * rating
        weights = WEIGHTS_NO_CONCERNS

    order = np.argsort(-score, kind="stable")
    picked, per_brand, variants = [], {}, set()
    for j in order:
        if not keep[j]:
            continue
        r = p.iloc[rows[j]]
        if r["variant_key"] in variants:
            continue
        if max_per_brand is not None and per_brand.get(r["brand_name"], 0) >= max_per_brand:
            continue
        variants.add(r["variant_key"])
        per_brand[r["brand_name"]] = per_brand.get(r["brand_name"], 0) + 1
        picked.append(j)
        if len(picked) == k:
            break

    results = []
    for c, j in zip(cards(p.iloc[rows[picked]]), picked):
        r = p.iloc[rows[j]]
        reasons, warnings, matched = [], [], []
        subjects: dict[str, list] = {}           # subject -> [max weight, concern labels]
        for key, m in zip(concerns, matches[j]):
            if m.score > 0:
                matched.append(key)
            for w, subject, target in m.evidence:
                entry = subjects.setdefault(subject, [0.0, []])
                entry[0] = max(entry[0], w)
                if target and target not in entry[1]:
                    entry[1].append(target)
            warnings += [w for _, w in m.penalties]
        for subject, (_, targets) in sorted(subjects.items(), key=lambda e: -e[1][0])[:MAX_REASONS - 2]:
            reasons.append(f"{subject} (targets {', '.join(targets)})" if targets else subject)
        pct, n, src = sent_info[j]
        if pct is not None:
            who = f"{src}-skin reviewers" if src in SKIN_TYPES else "reviewers"
            reasons.append(f"{pct:.0f}% positive among {who} ({n} reviews scored)")
            if skin_type and src == "overall":
                reasons[-1] += f"; too few {skin_type}-skin reviews to use them alone"
        if pd.notna(r["avg_rating"]):
            reasons.append(f"Rated {r['avg_rating']:.1f}★ from {int(r['review_count']):,} reviews")
        results.append({**c, "score": round(float(score[j]), 4),
                        "components": {"concern_match": None if np.isnan(concern[j]) else round(float(concern[j]), 4),
                                       "sentiment": round(float(sent[j]), 4),
                                       "rating": round(float(rating[j]), 4)},
                        "matched_concerns": matched, "reasons": reasons,
                        "warnings": list(dict.fromkeys(warnings))})
    return {"n_candidates": int(keep.sum()), "n_excluded_by_avoid": n_excluded,
            "avoid": avoid_info, "weights": weights, "results": results}
