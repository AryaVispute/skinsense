from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query

from ..deps import BAD_INPUT, NOT_FOUND, get_store, require_category, require_product
from ..schemas import DupesResponse, ProductDetail, ProductPage, SimilarResponse, SkinType, SortKey
from ..services import catalog
from ..services.store import Store

router = APIRouter(prefix="/products", tags=["products"])
ProductId = Annotated[str, Path(description="Sephora product id", examples=["P469502"])]


@router.get("", response_model=ProductPage, responses=BAD_INPUT, summary="Search and filter products")
def list_products(
    store: Store = Depends(get_store),
    q: Annotated[str | None, Query(max_length=100, description="Words that must all appear in brand + name.",
                                   examples=["vitamin c serum"])] = None,
    category: Annotated[str | None, Query(description="Secondary or tertiary category.",
                                          examples=["Moisturizers"])] = None,
    brand: Annotated[str | None, Query(description="Exact brand name (case-insensitive).",
                                       examples=["The Ordinary"])] = None,
    min_price: Annotated[float | None, Query(ge=0)] = None,
    max_price: Annotated[float | None, Query(gt=0)] = None,
    cluster_id: Annotated[int | None, Query(ge=0)] = None,
    highlight: Annotated[list[str] | None, Query(
        description="Highlight flag(s), all required: e.g. 'fragrance free', 'vegan', 'spf' (see /meta).")] = None,
    sort: Annotated[SortKey, Query(description="rating uses the review-count-adjusted rating; "
                                               "popularity = loves.")] = "popularity",
    order: Annotated[Literal["asc", "desc"] | None, Query(
        description="Default: price ascending, everything else descending.")] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
):
    """Light product cards (no ingredients). Paginated."""
    if min_price is not None and max_price is not None and min_price > max_price:
        raise HTTPException(422, "min_price must be <= max_price.")
    require_category(store, category)
    keys = []
    for h in highlight or []:
        key = catalog.highlight_key(h)
        if key is None:
            raise HTTPException(422, f"Unknown highlight '{h}'. Use one of: "
                                     + ", ".join(o["label"].lower() for o in catalog.meta(store)["highlights"]))
        keys.append(key)
    return catalog.search(store, q, category, brand, min_price, max_price, cluster_id, keys, sort, order,
                          page, limit)


@router.get("/{product_id}", response_model=ProductDetail, responses=NOT_FOUND, summary="Product detail")
def get_product(product_id: ProductId, store: Store = Depends(get_store)):
    """Ingredients (key actives and possible irritants marked), highlights, review stats,
    sentiment overall and per skin type, pros/cons phrases, cluster and map position."""
    require_product(store, product_id)
    return catalog.detail(store, product_id)


@router.get("/{product_id}/similar", response_model=SimilarResponse, responses={**NOT_FOUND, **BAD_INPUT},
            summary="Products with similar ingredients")
def similar(
    product_id: ProductId,
    store: Store = Depends(get_store),
    k: Annotated[int, Query(ge=1, le=50)] = 10,
    same_category: Annotated[bool, Query(description="Only the same secondary category.")] = False,
    max_price: Annotated[float | None, Query(gt=0)] = None,
    skin_type: Annotated[SkinType | None, Query(description="Re-rank with this skin type's reviews.")] = None,
    max_per_brand: Annotated[int | None, Query(ge=1, description="Diversity cap (omit for 2).")] = 2,
):
    """Ranked by `final_score = similarity × (1 + 0.3 × sentiment)`: ingredient cosine
    similarity, nudged by review sentiment. Size variants of the query are hidden."""
    require_product(store, product_id)
    return catalog.similar(store, product_id, k, same_category, max_price, skin_type, max_per_brand)


@router.get("/{product_id}/dupes", response_model=DupesResponse, responses=NOT_FOUND,
            summary="Cheaper alternatives with similar ingredients")
def dupes(
    product_id: ProductId,
    store: Store = Depends(get_store),
    k: Annotated[int, Query(ge=1, le=20)] = 5,
    min_similarity: Annotated[float, Query(ge=0, le=1, description="Ingredient similarity floor.")] = 0.2,
):
    """Same secondary category, similarity ≥ min_similarity, and cheaper: per mL when both
    sizes are known, else by sticker price. `savings_pct` says how much cheaper."""
    require_product(store, product_id)
    return catalog.dupes(store, product_id, k, min_similarity)
