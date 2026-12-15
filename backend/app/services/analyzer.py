"""POST /analyze-ingredients: parse a pasted list, flag it, find similar products."""
from __future__ import annotations

import numpy as np

from ml.similarity import SEPARATOR

from .catalog import cards, explain_shared, flagged_infos, ingredient_infos
from .ingredients import active_class_of, concerns_for_class, parse_pasted
from .store import Store


class NothingParsed(ValueError):
    pass


def analyze(store: Store, text: str, k: int = 10, max_per_brand: int | None = 2) -> dict:
    ingredients = parse_pasted(text)
    if not ingredients:
        raise NothingParsed("No ingredients could be parsed. Paste the list as printed on the "
                            "package, separated by commas or one per line.")
    engine = store.engine
    vocab = engine.vectorizer.vocabulary_
    n_unknown = sum(ing not in vocab for ing in ingredients)

    # Same weighting as the catalogue (positions, actives), then cosine = dot product.
    q = engine.transform([SEPARATOR.join(ingredients)])
    sims = (engine.X @ q.T).toarray().ravel()
    matches = []
    if q.nnz:
        p = store.products
        order = np.argsort(-sims)
        per_brand, variants = {}, set()
        qcoo = q.tocsr()
        for i in order:
            if sims[i] <= 0 or len(matches) == k:
                break
            r = p.iloc[i]
            if r["variant_key"] in variants:
                continue
            if max_per_brand is not None and per_brand.get(r["brand_name"], 0) >= max_per_brand:
                continue
            variants.add(r["variant_key"])
            per_brand[r["brand_name"]] = per_brand.get(r["brand_name"], 0) + 1
            contrib = engine.X[i].multiply(qcoo).tocoo()
            shared = engine.features[contrib.col[np.argsort(-contrib.data)[:5]]].tolist()
            matches.append((i, float(sims[i]), shared))

    similar = [{**c, "similarity": round(s, 4), "shared_ingredients": shared,
                "explanation": explain_shared(shared)}
               for c, (_, s, shared) in zip(cards(store.products.iloc[[m[0] for m in matches]]), matches)]

    key_actives = []
    for ing in ingredients:
        cls = active_class_of(ing)
        if cls is not None:
            key_actives.append({"name": ing, "active_class": cls.label,
                                "targets": [t.replace("_", " ") for t in concerns_for_class(cls.key)]})
    return {"n_parsed": len(ingredients), "ingredients": ingredient_infos(ingredients),
            "key_actives": key_actives, "flagged": flagged_infos(ingredients),
            "n_unknown": n_unknown, "similar": similar}
