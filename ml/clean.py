"""Clean the raw Sephora data into analysis-ready parquet files.

Usage:  python ml/clean.py [--raw data/raw] [--out data/processed]

Outputs (in --out):
    products_clean.parquet         skincare products + parsed ingredients/highlights
    reviews_clean.parquet          combined, de-duplicated reviews
    product_review_stats.parquet   per-product review aggregates (overall + by skin type)
"""
from __future__ import annotations

import argparse
import ast
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
SET_CATEGORIES = {"Value & Gift Sets", "Mini Size"}
# Devices and supplements: their "ingredients" aren't comparable with topical products.
NON_TOPICAL_CATEGORIES = {"High Tech Tools", "Wellness"}
SKIN_TYPES = ["dry", "oily", "combination", "normal"]
REVIEW_COLUMNS = [
    "author_id", "product_id", "rating", "is_recommended", "helpfulness",
    "total_feedback_count", "review_text", "review_title", "skin_type",
    "skin_tone", "submission_time",
]

# --------------------------------------------------------------------------
# Ingredient parsing
# --------------------------------------------------------------------------

# Synonyms applied after normalization. Kept deliberately small: only merges
# that are unambiguous (same substance, different labelling). Slash-joined
# names ("water/aqua/eau", "parfum/fragrance") merge when every part maps to
# the same canonical name.
SYNONYMS = {
    "aqua": "water", "eau": "water", "qua": "water", "purified water": "water",
    "deionized water": "water", "distilled water": "water",
    "parfum": "fragrance", "perfume": "fragrance",
    "tocopherol acetate": "tocopheryl acetate",
    "butyrospermum parkii butter": "shea butter",
    "butyrospermum parkii seed butter": "shea butter",
    "vitamin e": "tocopherol",
}

# Tokens matching these are notes/disclaimers rather than ingredients.
NOISE_PATTERNS = [
    r"^(please be aware|ingredient lists? (may|are)|this is not|refer to|for the most)",
    r"(certified organic|organically grown|from organic farming|natural origin|"
    r"plant origin|naturally derived|wild[- ]?harvested|fair trade|ecocert|cosmos)",
    r"^(and|or|with|contains|other ingredients|inactive ingredients|"
    r"active ingredients?|ingredients?|allergen|essential oil)$",
    r"(clinically|dermatologist|non[- ]?comedogenic|free of|formulated without|"
    r"contains tree nuts|serv\. size)",
]
NOISE_RE = re.compile("|".join(NOISE_PATTERNS))

# Max words for a real ingredient name; longer tokens are marketing sentences.
MAX_INGREDIENT_WORDS = 8

# Shorter marketing sentences give themselves away with everyday English words
# that never occur in INCI ingredient names.
PROSE_RE = re.compile(
    r"\b(the|is|are|a|an|your|you|our|we|help|helps|which|that|its|will|can|"
    r"result|vs|such as|from harmful|properties)\b"
)

# "Squalane + Probiotic Gel Moisturizer" is a product name, not an ingredient.
# Checked on the raw token, because normalization strips "+".
PRODUCT_NAME_RE = re.compile(r"\s\+\s")

# A period ending a word of 4+ letters, followed by more text, separates two
# entries ("linalool. squalane"). Short abbreviations ("no. 5", "l. acidophilus",
# "var. amara") are left alone. " . " (spaced) always separates.
SENTENCE_BREAK_RE = re.compile(r"(?<=[a-z\)]{4})\.(?=\s*[a-z])|\s+\.\s+", re.IGNORECASE)


def literal_list(value) -> list[str]:
    """Turn a stringified Python list ("['a', 'b']") into a real list.

    Falls back to [value] if the string isn't a valid list literal.
    """
    if not isinstance(value, str) or not value.strip():
        return []
    try:
        parsed = ast.literal_eval(value)
    except (ValueError, SyntaxError):
        return [value]
    if isinstance(parsed, (list, tuple)):
        return [str(x) for x in parsed]
    return [str(parsed)]


def _is_locant_comma(text: str, i: int) -> bool:
    """True for the comma in a chemical locant like "1,2-" or "1, 2-".

    The digit before the comma must stand alone ("1," at a word start), so
    "Polysorbate 20, 1,2-Hexanediol" and "Polyglycerin-3, ..." still split.
    """
    if i == 0 or not text[i - 1].isdigit():
        return False
    if i >= 2 and not (text[i - 2].isspace() or text[i - 2] in "([,'\""):
        return False
    return text[i + 1:].lstrip()[:1].isdigit()


def split_top_level(text: str, seps: str = ",;") -> list[str]:
    """Split on separators that are NOT inside () or [] brackets.

    A comma between two digits ("1,2-Hexanediol") is part of a chemical name,
    so it is never treated as a separator (also with a stray space: "1, 2-").
    """
    parts, depth, buf = [], 0, []
    for i, ch in enumerate(text):
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth = max(depth - 1, 0)
        is_sep = ch in seps and depth == 0
        if is_sep and ch == "," and _is_locant_comma(text, i):
            is_sep = False
        if is_sep:
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    parts.append("".join(buf))
    return parts


def canonical(name: str) -> str:
    """Apply synonyms, including to slash-joined names like 'water/aqua/eau'."""
    parts = [p.strip() for p in name.split("/") if p.strip()]
    mapped = {SYNONYMS.get(p, p) for p in parts}
    if len(mapped) == 1:
        return mapped.pop()
    return SYNONYMS.get(name, name)


def normalize_ingredient(token: str) -> str | None:
    """Normalize one raw ingredient token. Returns None if it isn't an ingredient."""
    t = token.lower().strip()
    t = re.sub(r"&(bull|nbsp|amp|reg|trade);?", " ", t)   # leftover HTML entities
    t = t.replace("\\", "/")                   # "water\aqua\eau"
    t = re.sub(r"\([^()]*\)", " ", t)          # (rose hip), (vitamin e)
    t = re.sub(r"\[[^\[\]]*\]", " ", t)        # [nano]
    t = re.sub(r"[(\[].*$", " ", t)            # unclosed bracket from truncation
    t = t.replace(")", " ").replace("]", " ")
    t = re.sub(r"^[^a-z0-9]*(\+/-|±)?\s*may contain:?", " ", t)
    # "Active Ingredients: Avobenzone 3%" / "Day Cream: Water" -> keep after colon
    if ":" in t:
        head, _, tail = t.rpartition(":")
        t = tail if tail.strip() else head
    # Doses: "3.15%", "2.0 percent", "2.5 mg", and bare decimals "zinc oxide 13.20"
    t = re.sub(r"\d+(\.\d+)?\s*(%|percent\b|mg\b|mcg\b|iu\b)", " ", t)
    t = re.sub(r"\s\d+\.\d+\b", " ", t)
    t = re.sub(r"\b(sunscreen|w/w)\b", " ", t)   # "zinc oxide 4% sunscreen"
    t = re.sub(r"[*†‡^+•·]", " ", t)           # footnote markers
    t = re.sub(r"(\d),\s*(\d)\s*-?\s*(?=[a-z])", r"\1,\2-", t)  # "1, 2 hexanediol"
    t = re.sub(r"\s*/\s*", "/", t)             # "water / aqua" -> "water/aqua"
    t = re.sub(r"\s+", " ", t)
    t = t.strip(" .-–—'\" /")

    if not t or not re.search(r"[a-z]", t) or len(t) < 2:
        return None
    if len(t.split()) > MAX_INGREDIENT_WORDS or NOISE_RE.search(t):
        return None
    if len(t.split()) >= 3 and PROSE_RE.search(t):
        return None
    return canonical(t)


def parse_ingredients(value) -> list[str]:
    """Parse a raw `ingredients` cell into a de-duplicated, ordered list."""
    out, seen = [], set()
    for item in literal_list(value):
        item = item.strip()
        # A short element ending in ":" is a sub-product heading ("Day Cream:").
        if item.endswith(":") and len(item.split()) <= 8:
            continue
        item = SENTENCE_BREAK_RE.sub(",", item)
        for token in split_top_level(item):
            if PRODUCT_NAME_RE.search(token):
                continue
            name = normalize_ingredient(token)
            if name and name not in seen:
                seen.add(name)
                out.append(name)
    return out


def parse_highlights(value) -> list[str]:
    """Parse the `highlights` cell into a clean list of labels (original casing)."""
    out = []
    for h in literal_list(value):
        h = re.sub(r"\s+", " ", h).strip()
        if h and h not in out:
            out.append(h)
    return out


# --------------------------------------------------------------------------
# Pipeline steps
# --------------------------------------------------------------------------

def clean_products(raw_dir: Path, show_examples: int = 5, seed: int | None = None) -> pd.DataFrame:
    df = pd.read_csv(raw_dir / "product_info.csv")
    df = df[df["primary_category"] == "Skincare"].copy()
    df = df.drop(columns=["Unnamed: 0", "value_price_usd", "sale_price_usd"], errors="ignore")
    df["is_set"] = df["secondary_category"].isin(SET_CATEGORIES)

    df["ingredients_list"] = df["ingredients"].apply(parse_ingredients)
    df["ingredients_text"] = df["ingredients_list"].str.join(" | ")
    df["n_ingredients"] = df["ingredients_list"].str.len()
    df["highlights_list"] = df["highlights"].apply(parse_highlights)
    # Products the recommender may use and suggest.
    df["is_recommendable"] = (
        ~df["is_set"]
        & (df["n_ingredients"] > 0)
        & ~df["secondary_category"].isin(NON_TOPICAL_CATEGORIES)
    )

    if show_examples:
        print_examples(df, show_examples, seed)
    return df.reset_index(drop=True)


def print_examples(df: pd.DataFrame, n: int, seed: int | None) -> None:
    sample = df[df["ingredients"].notna()].sample(n, random_state=seed)
    print(f"\n{'=' * 70}\nIngredient parsing: {n} random examples\n{'=' * 70}")
    for _, row in sample.iterrows():
        raw = row["ingredients"]
        print(f"\n[{row['product_id']}] {row['brand_name']}: {row['product_name']}")
        print(f"  BEFORE ({len(raw)} chars): {raw[:400]}{'...' if len(raw) > 400 else ''}")
        print(f"  AFTER  ({row['n_ingredients']} items): {row['ingredients_list'][:15]}"
              f"{' ...' if row['n_ingredients'] > 15 else ''}")


def clean_reviews(raw_dir: Path) -> pd.DataFrame:
    files = sorted(raw_dir.glob("reviews_*.csv"))
    if not files:
        raise FileNotFoundError(f"No reviews_*.csv files in {raw_dir}")
    df = pd.concat(
        (pd.read_csv(f, low_memory=False, dtype={"author_id": str, "product_id": str})
         for f in files),
        ignore_index=True,
    )
    n_raw = len(df)
    df = df[REVIEW_COLUMNS].copy()

    df["review_text"] = df["review_text"].astype("string").str.strip()
    df = df[df["review_text"].notna() & (df["review_text"] != "")]
    n_text = len(df)
    df = df.drop_duplicates()
    n_dedup = len(df)

    df["submission_time"] = pd.to_datetime(df["submission_time"], errors="coerce")
    df["skin_type"] = df["skin_type"].str.strip().str.lower()
    df["rating"] = df["rating"].astype("int8")
    print(f"\nReviews: {n_raw:,} raw -> {n_text:,} with text "
          f"(-{n_raw - n_text:,}) -> {n_dedup:,} after de-dup (-{n_text - n_dedup:,})")
    return df.reset_index(drop=True)


def review_stats(reviews: pd.DataFrame) -> pd.DataFrame:
    g = reviews.groupby("product_id")
    stats = pd.DataFrame({
        "review_count": g.size(),
        "avg_rating": g["rating"].mean(),
        # mean of a 0/1 column = share recommended (NaNs are ignored)
        "pct_recommended": g["is_recommended"].mean() * 100,
    })
    by_skin = (
        reviews[reviews["skin_type"].isin(SKIN_TYPES)]
        .groupby(["product_id", "skin_type"])["rating"]
        .agg(["mean", "size"])
        .unstack("skin_type")
    )
    for st in SKIN_TYPES:
        stats[f"avg_rating_{st}"] = by_skin.get(("mean", st))
        stats[f"review_count_{st}"] = by_skin.get(("size", st))
    count_cols = [f"review_count_{st}" for st in SKIN_TYPES]
    stats[count_cols] = stats[count_cols].fillna(0).astype(int)
    return stats.round(3).reset_index()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--raw", type=Path, default=ROOT / "data" / "raw")
    ap.add_argument("--out", type=Path, default=ROOT / "data" / "processed")
    ap.add_argument("--examples", type=int, default=5, help="parsing examples to print")
    ap.add_argument("--seed", type=int, default=None, help="seed for the examples")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    products = clean_products(args.raw, args.examples, args.seed)
    products.to_parquet(args.out / "products_clean.parquet", index=False)

    reviews = clean_reviews(args.raw)
    reviews.to_parquet(args.out / "reviews_clean.parquet", index=False)

    stats = review_stats(reviews)
    stats.to_parquet(args.out / "product_review_stats.parquet", index=False)

    print(f"\n{'=' * 70}\nWrote to {args.out}\n{'=' * 70}")
    print(f"products_clean.parquet        {len(products):>9,} rows  "
          f"({products['is_set'].sum()} sets, "
          f"{products['is_recommendable'].sum():,} recommendable, "
          f"{(products['n_ingredients'] == 0).sum()} with no ingredients)")
    print(f"reviews_clean.parquet         {len(reviews):>9,} rows")
    print(f"product_review_stats.parquet  {len(stats):>9,} rows")


if __name__ == "__main__":
    main()
