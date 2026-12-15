"""backend/artifacts/ is committed to git (the API and its Docker image load it), so guard
what goes in: exactly the runtime files from the manifest, small, and no review text."""
import hashlib
import json
from pathlib import Path

import pandas as pd
import pytest

from ml.build_all import BACKEND_ARTIFACTS, PROCESSED, RUNTIME_ARTIFACTS

EXPECTED = set(RUNTIME_ARTIFACTS) | {"manifest.json"}


def _files(folder: Path) -> set[str]:
    return {f.relative_to(folder).as_posix() for f in folder.rglob("*") if f.is_file() and f.name != "README.md"}


def test_only_runtime_files_are_committed():
    assert _files(BACKEND_ARTIFACTS) == EXPECTED


def test_artifacts_are_small():
    total = sum((BACKEND_ARTIFACTS / f).stat().st_size for f in EXPECTED)
    assert total < 5_000_000, f"{total / 1e6:.1f} MB: runtime artifacts should stay small"


def test_manifest_lists_the_committed_files():
    manifest = json.loads((BACKEND_ARTIFACTS / "manifest.json").read_text())
    assert {f["path"] for f in manifest["runtime_files"]} == set(RUNTIME_ARTIFACTS)
    for f in manifest["runtime_files"]:
        assert (BACKEND_ARTIFACTS / f["path"]).stat().st_size == f["bytes"], f["path"]


def test_no_review_text():
    """Only per-product aggregates and short review phrases, never review bodies or titles."""
    for name in ("products_api.parquet", "similarity/product_index.parquet"):
        df = pd.read_parquet(BACKEND_ARTIFACTS / name)
        assert not {"review_text", "review_title", "text", "title", "author_id"} & set(df.columns), name
        for col in df.columns:
            values = df[col].dropna()
            if values.empty or values.dtype != object:
                continue
            longest = values.map(lambda v: len(v) if isinstance(v, str)
                                 else max((len(str(x)) for x in v), default=0)).max()
            assert longest < 200, f"{name}:{col} has a {longest}-character value (review text?)"


@pytest.mark.skipif(not (PROCESSED / "manifest.json").exists(), reason="pipeline outputs not built locally")
def test_in_sync_with_latest_build():
    """After `python ml/build_all.py`, backend/artifacts/ must match data/processed/."""
    digest = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()  # noqa: E731
    stale = [f for f in RUNTIME_ARTIFACTS if digest(PROCESSED / f) != digest(BACKEND_ARTIFACTS / f)]
    assert not stale, f"backend/artifacts is out of date ({stale}): re-run python ml/build_all.py"
