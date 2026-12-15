from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query

from ..deps import NOT_FOUND, get_store, require_cluster
from ..schemas import ClusterDetail, ClustersResponse, MapPoint
from ..services import catalog
from ..services.store import Store

router = APIRouter(prefix="/clusters", tags=["clusters"])


@router.get("", response_model=ClustersResponse, summary="All product clusters with stats")
def list_clusters(store: Store = Depends(get_store)):
    """The 10 K-Means clusters: name, description, size, median price, average sentiment
    and rating, most distinctive ingredients, top categories and common highlights."""
    return catalog.cluster_summaries(store)


@router.get("/map", response_model=list[MapPoint], summary="Every product's 2D map position")
def cluster_map(store: Store = Depends(get_store)):
    """x/y (t-SNE), cluster and price for all products: one big scatter plot."""
    return catalog.cluster_map(store)


@router.get("/{cluster_id}", response_model=ClusterDetail, responses=NOT_FOUND, summary="One cluster")
def get_cluster(
    cluster_id: Annotated[int, Path(ge=0, examples=[7])],
    store: Store = Depends(get_store),
    top: Annotated[int, Query(ge=1, le=50, description="Number of top products.")] = 10,
):
    """Cluster stats, its best-rated products and the map points of all its members."""
    require_cluster(store, cluster_id)
    return catalog.cluster_detail(store, cluster_id, top)
