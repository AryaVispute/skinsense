"""Rebuild every artifact with one command, verify them and write manifest.json.

Usage:  python ml/build_all.py [--rerun-sentiment] [--skip-clean] [--verify-only]

Steps (each is the module's own script, run in a subprocess):
    1. clean        ml/clean.py           raw CSVs -> products/reviews/stats parquet  (~10 s)
    2. similarity   ml/similarity.py      TF-IDF artifacts + evaluation               (~5 s)
    3. sentiment    reused as-is, unless --rerun-sentiment:
                    ml/sentiment.py run --per-product 150 && analyze             (~72 min on MPS)
    4. clustering   ml/clustering.py      product_clusters.parquet, clusters.json     (~10 s)
    5. ratings      ml/ratings_model.py   insights.json                               (~15 s)
    6. export       ml/export_api.py      products_api.parquet (slim table for the API) (~1 s)
Sentiment runs before clustering because clustering uses sentiment_score.

Then every artifact is checked (exists, non-empty, row counts line up, sentiment
review_ids still point at the same reviews) and data/processed/manifest.json is
written with the files the backend needs at runtime.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
PROCESSED = ROOT / "data" / "processed"
MANIFEST_PATH = PROCESSED / "manifest.json"
# Committed copy of the runtime files (+ manifest) that the API and its Docker image load.
BACKEND_ARTIFACTS = ROOT / "backend" / "artifacts"
SENTIMENT_PER_PRODUCT = 150

# Files the FastAPI backend loads at runtime (paths relative to data/processed/), plus
# manifest.json itself. backend/Dockerfile copies exactly these.
RUNTIME_ARTIFACTS: dict[str, str] = {
    "products_api.parquet": "slim product table: details, parsed ingredients, highlights, review "
                            "stats, sentiment per skin type, pros/cons, cluster, map x/y",
    "similarity/tfidf_matrix.npz": "ingredient TF-IDF matrix (rows = products), for find_similar",
    "similarity/product_index.parquet": "matrix row <-> product_id + metadata",
    "similarity/config.json": "similarity weighting settings",
    "similarity/vectorizer.joblib": "fitted vectorizer (scores pasted ingredient lists)",
    "clusters.json": "cluster names, descriptions, stats, top ingredients",
    "insights.json": "ratings model metrics, feature importance, findings",
}
# Built along the way but not needed by the backend (products_api.parquet replaces the
# four per-product tables).
BUILD_ONLY_ARTIFACTS = ["products_clean.parquet", "product_review_stats.parquet",
                        "product_sentiment.parquet", "product_clusters.parquet",
                        "reviews_clean.parquet", "review_sentiment.parquet", "sentiment/"]


def run_step(name: str, args: list[str]) -> float:
    print(f"\n{'#' * 78}\n# {name}: {' '.join(args)}\n{'#' * 78}", flush=True)
    t0 = time.time()
    subprocess.run([sys.executable, *args], cwd=ROOT, check=True)
    dt = time.time() - t0
    print(f"# {name} done in {dt:.1f}s", flush=True)
    return dt


def review_fingerprint(processed: Path = PROCESSED) -> pd.Series | None:
    """(product_id, rating) per row of reviews_clean, to detect re-ordering."""
    path = processed / "reviews_clean.parquet"
    if not path.exists():
        return None
    return pd.read_parquet(path, columns=["product_id", "rating"]).apply(tuple, axis=1)


def verify(processed: Path = PROCESSED) -> list[str]:
    """Return a list of problems (empty = all good)."""
    problems = []
    for rel in RUNTIME_ARTIFACTS:
        p = processed / rel
        if not p.exists() or p.stat().st_size == 0:
            problems.append(f"missing or empty: {rel}")
    if problems:
        return problems

    products = pd.read_parquet(processed / "products_clean.parquet",
                               columns=["product_id", "is_recommendable"])
    rec = set(products.loc[products["is_recommendable"], "product_id"])
    index = pd.read_parquet(processed / "similarity/product_index.parquet", columns=["product_id"])
    clusters = pd.read_parquet(processed / "product_clusters.parquet")
    sentiment = pd.read_parquet(processed / "product_sentiment.parquet", columns=["product_id"])
    api = pd.read_parquet(processed / "products_api.parquet", columns=["product_id"])
    if list(api["product_id"]) != list(index["product_id"]):
        problems.append("products_api rows don't match the similarity index (re-run export)")
    if set(index["product_id"]) != rec:
        problems.append("similarity index != recommendable products (re-run similarity)")
    if set(clusters["product_id"]) != rec:
        problems.append("product_clusters != recommendable products (re-run clustering)")
    if clusters[["cluster_id", "x", "y"]].isna().any().any():
        problems.append("product_clusters has missing values")
    if not set(sentiment["product_id"]) <= rec:
        problems.append("product_sentiment has products that are no longer recommendable")

    meta = json.loads((processed / "clusters.json").read_text())
    if len(meta["clusters"]) != clusters["cluster_id"].nunique():
        problems.append("clusters.json and product_clusters.parquet disagree on the number of clusters")
    insights = json.loads((processed / "insights.json").read_text())
    for key in ("metrics", "top_features", "group_importance", "findings"):
        if not insights.get(key):
            problems.append(f"insights.json has no {key}")

    # review_sentiment.review_id is a row number in reviews_clean: make sure it still
    # points at a review of the same product with the same stars.
    rs_path, rc_path = processed / "review_sentiment.parquet", processed / "reviews_clean.parquet"
    if rs_path.exists() and rc_path.exists():
        rs = pd.read_parquet(rs_path, columns=["review_id", "product_id", "rating"])
        rc = pd.read_parquet(rc_path, columns=["product_id", "rating"])
        if rs["review_id"].max() >= len(rc):
            problems.append("review_sentiment points past the end of reviews_clean")
        else:
            ref = rc.iloc[rs["review_id"].to_numpy()]
            bad = ((ref["product_id"].to_numpy() != rs["product_id"].to_numpy())
                   | (ref["rating"].to_numpy() != rs["rating"].to_numpy())).sum()
            if bad:
                problems.append(f"{bad:,} review_sentiment rows no longer match reviews_clean "
                                f"(re-run with --rerun-sentiment)")
    return problems


def write_manifest(processed: Path = PROCESSED) -> dict:
    files = []
    for rel, desc in RUNTIME_ARTIFACTS.items():
        p = processed / rel
        st = p.stat()
        files.append({
            "path": rel,
            "bytes": st.st_size,
            "size_mb": round(st.st_size / 1e6, 3),
            "built_at": datetime.fromtimestamp(st.st_mtime, timezone.utc).isoformat(timespec="seconds"),
            "description": desc,
        })
    total = sum(f["bytes"] for f in files)
    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "runtime_files": files,
        "runtime_total_bytes": total,
        "runtime_total_mb": round(total / 1e6, 2),
        "build_only": BUILD_ONLY_ARTIFACTS,
    }
    MANIFEST = processed / MANIFEST_PATH.name
    MANIFEST.write_text(json.dumps(manifest, indent=2))
    return manifest


def sync_backend_artifacts(processed: Path = PROCESSED, dest: Path = BACKEND_ARTIFACTS) -> list[str]:
    """Copy the runtime files and manifest.json into backend/artifacts/ (committed to git,
    so the API and its Docker image run from a fresh clone). Removes files that are no
    longer runtime artifacts, so nothing else (e.g. review data) can end up there."""
    import shutil
    wanted = list(RUNTIME_ARTIFACTS) + ["manifest.json"]
    for rel in wanted:
        (dest / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(processed / rel, dest / rel)
    removed = []
    for f in sorted(dest.rglob("*")):
        rel = f.relative_to(dest).as_posix()
        if f.is_file() and rel not in wanted and f.name != "README.md":
            f.unlink()
            removed.append(rel)
    return removed


def print_manifest(manifest: dict) -> None:
    print(f"\nBackend runtime files ({manifest['runtime_total_mb']:.1f} MB total):")
    for f in manifest["runtime_files"]:
        print(f"  {f['size_mb']:8.2f} MB  {f['path']:36s} {f['built_at']}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rerun-sentiment", action="store_true",
                    help=f"re-score reviews ({SENTIMENT_PER_PRODUCT}/product, ~72 min on MPS)")
    ap.add_argument("--skip-clean", action="store_true", help="reuse data/processed/*_clean.parquet")
    ap.add_argument("--verify-only", action="store_true", help="only verify + write the manifest")
    args = ap.parse_args()

    times = {}
    if not args.verify_only:
        if not args.skip_clean:
            before = None if args.rerun_sentiment else review_fingerprint()
            times["clean"] = run_step("clean", ["ml/clean.py"])
            if before is not None and not before.equals(review_fingerprint()):
                sys.exit("reviews_clean.parquet changed order/content, so the saved sentiment no longer "
                         "lines up. Re-run with --rerun-sentiment.")
        times["similarity"] = run_step("similarity", ["ml/similarity.py"])
        if args.rerun_sentiment:
            times["sentiment run"] = run_step(
                "sentiment run", ["ml/sentiment.py", "run", "--per-product", str(SENTIMENT_PER_PRODUCT)])
            times["sentiment analyze"] = run_step("sentiment analyze", ["ml/sentiment.py", "analyze"])
        else:
            print("\n# sentiment: reusing data/processed/product_sentiment.parquet "
                  "(pass --rerun-sentiment to rebuild)")
        times["clustering"] = run_step("clustering", ["ml/clustering.py", "--no-sweep"])
        times["ratings"] = run_step("ratings model", ["ml/ratings_model.py"])
        times["export"] = run_step("export API table", ["ml/export_api.py"])

    print(f"\n{'#' * 78}\n# verify\n{'#' * 78}")
    problems = verify()
    if problems:
        for p in problems:
            print("  PROBLEM:", p)
        sys.exit(1)
    print("  all artifacts present and consistent")
    print_manifest(write_manifest())
    removed = sync_backend_artifacts()
    print(f"\nCopied the runtime files to {BACKEND_ARTIFACTS.relative_to(ROOT)}/ (commit them)"
          + (f"; removed stale: {', '.join(removed)}" if removed else ""))
    if times:
        print("\nStep times: " + ", ".join(f"{k} {v:.0f}s" for k, v in times.items()))


if __name__ == "__main__":
    main()
