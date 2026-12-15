from fastapi import APIRouter, Depends, HTTPException

from ..deps import BAD_INPUT, get_store, require_category
from ..schemas import AnalyzeRequest, AnalyzeResponse, RecommendRequest, RecommendResponse
from ..services import analyzer, recommender
from ..services.store import Store

router = APIRouter(tags=["recommend"])


@router.post("/recommend", response_model=RecommendResponse, responses=BAD_INPUT,
             summary="Personalized recommendations with reasons")
def recommend(body: RecommendRequest, store: Store = Depends(get_store)):
    """**Hard filters:** category, max_price, avoid_ingredients (products containing any
    match are never returned).

    **Score** = 0.5 × concern match + 0.3 × sentiment + 0.2 × rating
    (0.6 × sentiment + 0.4 × rating without concerns):
    - *concern match*: active ingredients and Sephora highlights that target each concern,
      combined as 1 − ∏(1 − w); penalties for irritants when sensitivity is a concern.
    - *sentiment*: reviews from your skin type when there are ≥ 10, else all reviews;
      shrunk toward neutral when based on few reviews.
    - *rating*: percentile of the review-count-adjusted star rating.

    Every result lists human-readable `reasons` (and `warnings`)."""
    require_category(store, body.category)
    return recommender.recommend(store, body.skin_type, body.concerns, body.category, body.max_price,
                                 body.avoid_ingredients, body.k, body.max_per_brand)


@router.post("/analyze-ingredients", response_model=AnalyzeResponse, responses=BAD_INPUT,
             summary="Analyze a pasted ingredient list")
def analyze_ingredients(body: AnalyzeRequest, store: Store = Depends(get_store)):
    """Parses the list with the same parser as the catalogue (`ml/clean.py`), marks key
    actives and possible irritants (fragrance, drying alcohol, essential oils, fragrance
    allergens) and returns the Sephora products with the most similar ingredients."""
    try:
        return analyzer.analyze(store, body.ingredients, body.k, body.max_per_brand)
    except analyzer.NothingParsed as e:
        raise HTTPException(422, str(e)) from None
