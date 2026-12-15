from fastapi import APIRouter, Depends

from ..deps import get_store
from ..schemas import Health, Insights, Meta
from ..services import catalog
from ..services.store import Store

router = APIRouter(tags=["system"])


@router.get("/health", response_model=Health, summary="Service status and artifact build date")
def health(store: Store = Depends(get_store)):
    """`artifacts_built_at` is when `ml/build_all.py` wrote manifest.json."""
    return {"status": "ok", "artifacts_built_at": store.built_at, "n_products": len(store.products),
            "n_clusters": len(store.clusters)}


@router.get("/meta", response_model=Meta, summary="Values for the frontend's filters")
def meta(store: Store = Depends(get_store)):
    """Categories (with subcategories), brands, price range, skin types, concerns,
    highlight flags, avoid-list groups, clusters and sort options, with counts."""
    return catalog.meta(store)


@router.get("/insights", response_model=Insights, tags=["insights"],
            summary="What drives ratings: model metrics, feature importance, findings")
def insights(store: Store = Depends(get_store)):
    """Contents of insights.json from `ml/ratings_model.py`: 5-fold CV metrics for the
    baseline, Ridge and gradient boosting, permutation importance (top 10 features and
    grouped), highlight effects and plain-English findings."""
    return store.insights
