"""Shared FastAPI dependencies and error helpers."""
from __future__ import annotations

from fastapi import HTTPException, Request

from .schemas import ErrorResponse
from .services.store import Store

NOT_FOUND = {404: {"description": "Unknown id", "model": ErrorResponse}}
BAD_INPUT = {422: {"description": "Invalid input (see `detail` / `message`)"}}


def get_store(request: Request) -> Store:
    return request.app.state.store


def require_product(store: Store, product_id: str) -> None:
    if not store.has(product_id):
        raise HTTPException(404, f"Product '{product_id}' not found (only the {len(store.products):,} "
                                 f"recommendable skincare products are served; see GET /products).")


def require_cluster(store: Store, cluster_id: int) -> None:
    if cluster_id not in store.clusters:
        raise HTTPException(404, f"Cluster {cluster_id} not found; valid ids are "
                                 f"{min(store.clusters)}-{max(store.clusters)}.")


def require_category(store: Store, category: str | None) -> None:
    if category is None:
        return
    p = store.products
    known = set(p["secondary_category"].dropna().str.lower()) | set(p["tertiary_category"].dropna().str.lower())
    if category.strip().lower() not in known:
        raise HTTPException(422, f"Unknown category '{category}'. Use a secondary or tertiary category "
                                 f"from GET /meta (e.g. 'Moisturizers', 'Face Serums').")
