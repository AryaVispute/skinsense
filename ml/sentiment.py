"""Review sentiment with a pretrained transformer, aggregated per product.

Usage:
    python ml/sentiment.py benchmark [--n 1000]          # reviews/second on this machine
    python ml/sentiment.py run --per-product N           # sample + score (resumable)
    python ml/sentiment.py analyze                       # validate vs stars, product stats, pros/cons

Model: cardiffnlp/twitter-roberta-base-sentiment-latest, a RoBERTa model fine-tuned on
~124M tweets for negative / neutral / positive. Each review gets three probabilities;
its sentiment value is P(positive) - P(negative), from -1 (clearly negative) to +1.

Outputs (data/processed/):
    review_sentiment.parquet    one row per scored review
    product_sentiment.parquet   per product: scores overall + per skin type, pros/cons phrases
    sentiment/                  sample + checkpoint chunks (safe to delete after a run)
"""
from __future__ import annotations

import argparse
import re
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import sparse
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, CountVectorizer

ROOT = Path(__file__).resolve().parent.parent
PROCESSED = ROOT / "data" / "processed"
REVIEWS_PATH = PROCESSED / "reviews_clean.parquet"
PRODUCTS_PATH = PROCESSED / "products_clean.parquet"
WORK_DIR = PROCESSED / "sentiment"
REVIEW_SENTIMENT_PATH = PROCESSED / "review_sentiment.parquet"
PRODUCT_SENTIMENT_PATH = PROCESSED / "product_sentiment.parquet"

MODEL_NAME = "cardiffnlp/twitter-roberta-base-sentiment-latest"
LABELS = ["negative", "neutral", "positive"]      # the model's id2label order
SKIN_TYPES = ["dry", "oily", "combination", "normal"]
MIN_SKIN_TYPE_REVIEWS = 10
SEED = 42

# How each product's sample is filled (shares of N):
SAMPLE_MIX = {"helpful": 0.4, "recent": 0.3, "random": 0.3}


# --------------------------------------------------------------------------
# Model
# --------------------------------------------------------------------------

def get_device() -> str:
    import torch
    if torch.backends.mps.is_available():
        return "mps"
    if torch.cuda.is_available():
        return "cuda"
    return "cpu"


def load_model(device: str | None = None):
    """Returns (tokenizer, model, device). Downloads the model on first use (~500 MB)."""
    from transformers import AutoModelForSequenceClassification, AutoTokenizer
    device = device or get_device()
    tok = AutoTokenizer.from_pretrained(MODEL_NAME)
    model = AutoModelForSequenceClassification.from_pretrained(MODEL_NAME).to(device).eval()
    assert [model.config.id2label[i].lower() for i in range(3)] == LABELS
    return tok, model, device


def review_input(title, text) -> str:
    """Model input: title + text (titles like "Broke me out!" carry a lot of signal)."""
    text = "" if text is None or (isinstance(text, float) and np.isnan(text)) else str(text)
    if isinstance(title, str) and title.strip():
        return f"{title.strip()}. {text}"
    return text


def score_texts(texts: list[str], tok, model, device: str, batch_size: int = 32,
                max_length: int = 512) -> np.ndarray:
    """Probabilities (n, 3) in LABELS order. Texts are sorted by length before batching
    so each batch is padded as little as possible; results come back in input order."""
    import torch
    order = np.argsort([len(t) for t in texts])
    probs = np.empty((len(texts), 3), dtype=np.float32)
    with torch.inference_mode():
        for start in range(0, len(texts), batch_size):
            idx = order[start:start + batch_size]
            enc = tok([texts[i] for i in idx], padding=True, truncation=True,
                      max_length=max_length, return_tensors="pt").to(device)
            logits = model(**enc).logits
            probs[idx] = torch.softmax(logits.float(), dim=-1).cpu().numpy()
    return probs


def load_reviews(path: Path = REVIEWS_PATH, columns: list[str] | None = None) -> pd.DataFrame:
    """reviews_clean with a stable review_id (= its row number in that file)."""
    df = pd.read_parquet(path, columns=columns)
    return df.rename_axis("review_id").reset_index()


def benchmark(n: int = 1000, batch_size: int = 32, seed: int = SEED) -> dict:
    reviews = load_reviews(columns=["review_title", "review_text"]).sample(n, random_state=seed)
    texts = [review_input(a, b) for a, b in zip(reviews["review_title"], reviews["review_text"])]
    tok, model, device = load_model()
    score_texts(texts[:batch_size], tok, model, device, batch_size)          # warm-up
    t0 = time.perf_counter()
    score_texts(texts, tok, model, device, batch_size)
    secs = time.perf_counter() - t0
    n_tokens = [len(t) for t in tok(texts, truncation=True, max_length=512)["input_ids"]]
    return {"device": device, "n": n, "seconds": secs, "reviews_per_sec": n / secs,
            "median_tokens": float(np.median(n_tokens)),
            "pct_truncated": float(np.mean(np.array(n_tokens) >= 512) * 100)}


# --------------------------------------------------------------------------
# Sampling
# --------------------------------------------------------------------------

def sample_reviews(reviews: pd.DataFrame, product_ids, per_product: int,
                   seed: int = SEED, mix: dict = SAMPLE_MIX) -> pd.DataFrame:
    """Up to `per_product` reviews per product (all of them if it has fewer).

    Mix: the most helpful (by positive feedback votes), the most recent, then a random
    fill from the rest. Helpful reviews are detailed but skew toward strong opinions,
    and recent ones reflect the current formula; the random part keeps the sample
    representative. Fully reproducible for a given seed.
    """
    rng = np.random.default_rng(seed)
    df = reviews[reviews["product_id"].isin(set(product_ids))].copy()
    df["helpful_votes"] = (df["helpfulness"].fillna(0) * df["total_feedback_count"]).round()
    df["_tiebreak"] = rng.random(len(df))     # random tie-break, seeded
    n_help = int(round(per_product * mix["helpful"]))
    n_recent = int(round(per_product * mix["recent"]))

    picks = []
    for _, g in df.groupby("product_id", sort=True):
        if len(g) <= per_product:
            picks.append(g.assign(sample_reason="all"))
            continue
        helpful = g.sort_values(["helpful_votes", "_tiebreak"], ascending=False).head(n_help)
        rest = g.drop(helpful.index)
        recent = rest.sort_values(["submission_time", "_tiebreak"], ascending=False).head(n_recent)
        rest = rest.drop(recent.index)
        n_rand = per_product - len(helpful) - len(recent)
        rand = rest.sort_values("_tiebreak").head(n_rand)
        picks += [helpful.assign(sample_reason="helpful"), recent.assign(sample_reason="recent"),
                  rand.assign(sample_reason="random")]
    out = pd.concat(picks).drop(columns=["_tiebreak"])
    return out.sort_values("review_id").reset_index(drop=True)


# --------------------------------------------------------------------------
# Big run with checkpointing
# --------------------------------------------------------------------------

def run(per_product: int, chunk_size: int = 4000, batch_size: int = 32,
        work_dir: Path = WORK_DIR, out_path: Path = REVIEW_SENTIMENT_PATH) -> pd.DataFrame:
    """Sample, score in chunks (each saved to disk), then combine.

    Re-running with the same arguments resumes: the sample is saved once and
    finished chunks are skipped. Changing --per-product starts a fresh sample.
    """
    work_dir.mkdir(parents=True, exist_ok=True)
    sample_path = work_dir / f"sample_n{per_product}.parquet"
    chunk_dir = work_dir / f"chunks_n{per_product}"
    chunk_dir.mkdir(exist_ok=True)

    if sample_path.exists():
        sample = pd.read_parquet(sample_path)
        print(f"Resuming: loaded sample of {len(sample):,} reviews")
    else:
        products = pd.read_parquet(PRODUCTS_PATH, columns=["product_id", "is_recommendable"])
        ids = products.loc[products["is_recommendable"], "product_id"]
        reviews = load_reviews(columns=[
            "product_id", "rating", "is_recommended", "helpfulness", "total_feedback_count",
            "review_text", "review_title", "skin_type", "submission_time"])
        sample = sample_reviews(reviews, ids, per_product)
        sample.to_parquet(sample_path, index=False)
        print(f"Sampled {len(sample):,} reviews from {sample['product_id'].nunique():,} products")

    n_chunks = int(np.ceil(len(sample) / chunk_size))
    todo = [c for c in range(n_chunks) if not (chunk_dir / f"chunk_{c:05d}.parquet").exists()]
    print(f"{n_chunks - len(todo)}/{n_chunks} chunks already done")
    if todo:
        tok, model, device = load_model()
        print(f"Scoring on {device}")
        t0, done = time.perf_counter(), 0
        for c in todo:
            part = sample.iloc[c * chunk_size:(c + 1) * chunk_size]
            texts = [review_input(a, b) for a, b in zip(part["review_title"], part["review_text"])]
            probs = score_texts(texts, tok, model, device, batch_size)
            res = pd.DataFrame(probs, columns=[f"p_{l}" for l in LABELS])
            res.insert(0, "review_id", part["review_id"].to_numpy())
            tmp = chunk_dir / f"chunk_{c:05d}.parquet.tmp"
            res.to_parquet(tmp, index=False)
            tmp.rename(chunk_dir / f"chunk_{c:05d}.parquet")      # atomic: no half-written chunks
            done += len(part)
            rate = done / (time.perf_counter() - t0)
            left = (len(todo) * chunk_size - done) / rate / 60
            print(f"  chunk {c + 1}/{n_chunks}  {rate:.0f} reviews/s  ~{max(left, 0):.0f} min left",
                  flush=True)

    scores = pd.concat(pd.read_parquet(p) for p in sorted(chunk_dir.glob("chunk_*.parquet")))
    out = sample.merge(scores, on="review_id", validate="one_to_one")
    out["label"] = np.array(LABELS)[out[[f"p_{l}" for l in LABELS]].to_numpy().argmax(1)]
    out["sentiment"] = out["p_positive"] - out["p_negative"]
    cols = ["review_id", "product_id", "skin_type", "rating", "is_recommended", "submission_time",
            "sample_reason", "label", "p_negative", "p_neutral", "p_positive", "sentiment",
            "review_title", "review_text"]
    out = out[cols]
    out.to_parquet(out_path, index=False)
    print(f"Wrote {len(out):,} scored reviews to {out_path}")
    return out


# --------------------------------------------------------------------------
# Validation against star ratings
# --------------------------------------------------------------------------

def star_label(rating) -> str:
    return "negative" if rating <= 2 else ("neutral" if rating == 3 else "positive")


def validate(scored: pd.DataFrame) -> dict:
    stars = scored["rating"].map(star_label)
    cm = pd.crosstab(stars.rename("stars"), scored["label"].rename("model")).reindex(
        index=LABELS, columns=LABELS, fill_value=0)
    per_class_recall = {l: cm.loc[l, l] / cm.loc[l].sum() for l in LABELS}
    return {
        "accuracy": float((stars == scored["label"]).mean()),
        "balanced_accuracy": float(np.mean(list(per_class_recall.values()))),
        "recall_by_star_class": per_class_recall,
        "confusion": cm,
        # agreement on the clear-cut cases only (no 3-star / neutral)
        "polar_accuracy": float(
            (stars[stars != "neutral"] == scored.loc[stars != "neutral", "label"]).mean()),
    }


def disagreements(scored: pd.DataFrame, stars: int, model_label: str, n: int = 5,
                  min_conf: float = 0.8, max_chars: int = 400) -> pd.DataFrame:
    """Most confident cases where the model disagrees with the stars."""
    p = f"p_{model_label}"
    d = scored[(scored["rating"] == stars) & (scored["label"] == model_label) & (scored[p] >= min_conf)]
    d = d.sort_values(p, ascending=False).head(n)
    return d[["review_id", "product_id", "rating", "label", p, "review_title", "review_text"]].assign(
        review_text=lambda x: x["review_text"].str.slice(0, max_chars))


# --------------------------------------------------------------------------
# Product-level stats
# --------------------------------------------------------------------------

def _agg(g: pd.DataFrame) -> pd.Series:
    return pd.Series({
        "sentiment_score": g["sentiment"].mean(),
        "pct_positive": (g["label"] == "positive").mean() * 100,
        "pct_negative": (g["label"] == "negative").mean() * 100,
        "n_reviews_scored": len(g),
    })


def product_stats(scored: pd.DataFrame, min_skin: int = MIN_SKIN_TYPE_REVIEWS) -> pd.DataFrame:
    """Overall + per-skin-type sentiment. Skin-type columns are NaN below `min_skin` reviews."""
    overall = scored.groupby("product_id").apply(_agg, include_groups=False)
    for st in SKIN_TYPES:
        sub = scored[scored["skin_type"] == st]
        s = sub.groupby("product_id").apply(_agg, include_groups=False).reindex(
            columns=["sentiment_score", "pct_positive", "pct_negative", "n_reviews_scored"])
        enough = s["n_reviews_scored"] >= min_skin
        for col in ["sentiment_score", "pct_positive", "pct_negative"]:
            overall[f"{col}_{st}"] = s[col].where(enough)
        overall[f"n_reviews_scored_{st}"] = s["n_reviews_scored"]
    count_cols = [c for c in overall if c.startswith("n_reviews_scored")]
    overall[count_cols] = overall[count_cols].fillna(0).astype(int)
    return overall.round(4).reset_index()


# ---- pros / cons phrases ----

# Phrases may not start or end with these (sklearn's stop words, minus words that carry
# meaning in reviews: "broke me out", "not worth", "too thick", "dried out").
KEEP_WORDS = {"out", "off", "up", "down", "not", "no", "too", "very", "well", "back", "never",
              "nothing", "much", "less", "more", "only", "enough", "again", "dry", "fill"}
EDGE_STOP = (set(ENGLISH_STOP_WORDS) - KEEP_WORDS) | {
    "im", "ive", "dont", "didnt", "doesnt", "its", "it's", "i'm", "i've", "don't", "didn't",
    "doesn't", "really", "just", "product", "products", "use", "using", "used", "skin",
    "face", "item", "bought", "buy", "purchase", "purchased", "tried", "try", "got",
    "received", "review", "sephora", "like", "love", "loved", "good", "great",
}
PHRASE_TOKEN = r"(?u)\b[a-z][a-z']+\b"
# Review boilerplate that isn't a pro or con (incentivized-review notes, platforms).
BOILERPLATE_WORDS = {"complimentary", "influenster", "voxbox", "gifted", "tik", "tok",
                     "tiktok", "god", "sephora", "ulta", "youtube", "instagram"}


def _name_words(text: str) -> set[str]:
    words = re.findall(PHRASE_TOKEN, str(text).lower().replace("’", "'"))
    return {w for w in words if w not in ENGLISH_STOP_WORDS and len(w) > 2}


def _about_the_product(phrase: str, brand_words: set[str], name_words: set[str]) -> bool:
    """True for phrases that just name the product ("drunk elephant", "retinol serum"):
    they contain a brand word, or consist only of words from the product name."""
    words = phrase.split()
    return bool(set(words) & brand_words) or all(w in name_words for w in words)


def _phrase_ok(phrase: str) -> bool:
    words = phrase.split()
    return words[0] not in EDGE_STOP and words[-1] not in EDGE_STOP and len(set(words)) == len(words)


def _dedupe(phrases: list[str], k: int) -> list[str]:
    """Drop phrases contained in (or containing) an already chosen one."""
    out: list[str] = []
    for p in phrases:
        if not any(p in q or q in p for q in out):
            out.append(p)
        if len(out) == k:
            break
    return out


def pros_cons(scored: pd.DataFrame, k: int = 5, min_reviews: int = 3,
              min_df: int = 25, names: pd.DataFrame | None = None) -> pd.DataFrame:
    """Top-k positive and negative 2-3 word phrases per product.

    For each phrase and product: share of the product's positive reviews using it
    (rf_pos) and of its negative reviews (rf_neg). A pro must be used more in positive
    reviews (rf_pos > rf_neg) and is ranked by (rf_pos - rf_neg) x IDF, where IDF is
    computed over products, so phrases every product gets ("highly recommend") rank
    below specific ones ("absorbs quickly"). Cons are the mirror image. A phrase must
    appear in >= 2 of the product's reviews of that polarity.

    `names` (product_id, product_name, brand_name) removes phrases that just name the
    product: reviewers mention the product's name more in positive reviews, so names
    would otherwise dominate the pros. Boilerplate (BOILERPLATE_WORDS) is dropped too.
    """
    df = scored[scored["label"] != "neutral"].reset_index(drop=True)
    texts = (df["review_title"].fillna("") + ". " + df["review_text"].fillna("")).str.lower()
    texts = texts.str.replace(r"[’`]", "'", regex=True)
    cv = CountVectorizer(ngram_range=(2, 3), token_pattern=PHRASE_TOKEN, min_df=min_df,
                         binary=True, dtype=np.float32)
    X = cv.fit_transform(texts)
    vocab = cv.get_feature_names_out()
    keep = np.array([_phrase_ok(p) and not set(p.split()) & BOILERPLATE_WORDS for p in vocab])
    X, vocab = X[:, keep], vocab[keep]

    pids = df["product_id"].astype(str).to_numpy()
    uniq, prod_idx = np.unique(pids, return_inverse=True)
    is_pos = (df["label"] == "positive").to_numpy()

    def group_counts(mask):
        G = sparse.csr_matrix((np.ones(mask.sum()), (prod_idx[mask], np.where(mask)[0])),
                              shape=(len(uniq), len(df)))
        return (G @ X).toarray(), np.bincount(prod_idx[mask], minlength=len(uniq))

    c_pos, n_pos = group_counts(is_pos)
    c_neg, n_neg = group_counts(~is_pos)
    rf_pos = c_pos / np.maximum(n_pos, 1)[:, None]
    rf_neg = c_neg / np.maximum(n_neg, 1)[:, None]
    prod_df = ((c_pos + c_neg) > 0).sum(0)
    idf = np.log((1 + len(uniq)) / (1 + prod_df)) + 1

    name_info = {}
    if names is not None:
        for pid, pname, brand in names[["product_id", "product_name", "brand_name"]].itertuples(index=False):
            name_info[str(pid)] = (_name_words(brand), _name_words(brand) | _name_words(pname))

    def top(diff, counts, n_ok):
        out = []
        for i in range(len(uniq)):
            if n_ok[i] < min_reviews:
                out.append([]); continue
            score = np.where((diff[i] > 0) & (counts[i] >= 2), diff[i] * idf, 0)
            cand = [vocab[j] for j in np.argsort(-score)[:8 * k] if score[j] > 0]
            if uniq[i] in name_info:
                bw, nw = name_info[uniq[i]]
                cand = [c for c in cand if not _about_the_product(c, bw, nw)]
            out.append(_dedupe(cand, k))
        return out

    return pd.DataFrame({
        "product_id": uniq,
        "top_positive_phrases": top(rf_pos - rf_neg, c_pos, n_pos),
        "top_negative_phrases": top(rf_neg - rf_pos, c_neg, n_neg),
    })


def analyze(scored_path: Path = REVIEW_SENTIMENT_PATH, out_path: Path = PRODUCT_SENTIMENT_PATH) -> pd.DataFrame:
    scored = pd.read_parquet(scored_path)
    v = validate(scored)
    print(f"Scored reviews: {len(scored):,} across {scored['product_id'].nunique():,} products")
    print(f"\nAgreement with stars (1-2★ neg, 3★ neutral, 4-5★ pos)")
    print(f"  accuracy           {v['accuracy']:.1%}")
    print(f"  balanced accuracy  {v['balanced_accuracy']:.1%}   (mean recall per star class)")
    print(f"  polar accuracy     {v['polar_accuracy']:.1%}   (excluding 3★)")
    print(f"  recall by class    " + ", ".join(f"{k} {x:.0%}" for k, x in v["recall_by_star_class"].items()))
    print("\nConfusion matrix (rows = stars, columns = model):")
    print(v["confusion"].to_string())

    names = pd.read_parquet(PRODUCTS_PATH, columns=["product_id", "product_name", "brand_name"])
    stats = product_stats(scored).merge(pros_cons(scored, names=names), on="product_id", how="left")
    for col in ["top_positive_phrases", "top_negative_phrases"]:
        stats[col] = stats[col].apply(lambda x: list(x) if isinstance(x, (list, np.ndarray)) else [])
    stats.to_parquet(out_path, index=False)
    print(f"\nWrote {len(stats):,} products to {out_path}")
    return stats


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("benchmark"); b.add_argument("--n", type=int, default=1000)
    b.add_argument("--batch-size", type=int, default=32)
    r = sub.add_parser("run"); r.add_argument("--per-product", type=int, required=True)
    r.add_argument("--batch-size", type=int, default=32)
    sub.add_parser("analyze")
    args = ap.parse_args()

    if args.cmd == "benchmark":
        res = benchmark(args.n, args.batch_size)
        print(f"device={res['device']}  {res['n']} reviews in {res['seconds']:.1f}s  "
              f"-> {res['reviews_per_sec']:.1f} reviews/s  "
              f"(median {res['median_tokens']:.0f} tokens, {res['pct_truncated']:.1f}% truncated at 512)")
    elif args.cmd == "run":
        run(args.per_product, batch_size=args.batch_size)
    else:
        analyze()


if __name__ == "__main__":
    main()
