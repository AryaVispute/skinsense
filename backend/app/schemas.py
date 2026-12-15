"""Pydantic request/response models (they also shape the /docs page)."""
from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

SkinType = Literal["dry", "oily", "combination", "normal"]
ConcernKey = Literal["acne", "dryness", "oiliness", "aging", "dark_spots", "sensitivity", "dullness"]
SortKey = Literal["rating", "sentiment", "price", "popularity"]


class ErrorResponse(BaseModel):
    detail: str = Field(examples=["Product 'P000' not found (only the 1,910 recommendable skincare "
                                  "products are served; see GET /products)."])
    message: str = Field(description="Same text, for display.")


# --------------------------------------------------------------------------
# Products
# --------------------------------------------------------------------------

class ProductCard(BaseModel):
    """Light product summary used in lists."""
    product_id: str = Field(examples=["P469502"])
    name: str = Field(examples=["Skin Perfecting 2% BHA Liquid Exfoliant"])
    brand: str = Field(examples=["Paula's Choice"])
    price_usd: float = Field(examples=[35.0])
    size: str | None = Field(None, examples=["4 oz/ 118 mL"])
    secondary_category: str | None = Field(None, examples=["Treatments"])
    tertiary_category: str | None = Field(None, examples=["Exfoliators"])
    rating: float | None = Field(None, description="Average stars from reviews (None if no reviews).")
    review_count: int = 0
    sentiment_score: float | None = Field(
        None, description="Mean P(positive) − P(negative) over scored reviews, in [-1, 1].")
    cluster_id: int
    cluster_name: str


class ProductPage(BaseModel):
    total: int = Field(description="Products matching the filters (all pages).")
    page: int
    limit: int
    pages: int
    items: list[ProductCard]


class IngredientInfo(BaseModel):
    name: str
    position: int = Field(description="1-based position in the list (lists are ordered by concentration).")
    is_key_active: bool
    active_class: str | None = Field(None, examples=["BHA exfoliant"])
    targets: list[str] = Field(default_factory=list, description="Concerns this active addresses.")
    flag: str | None = Field(None, description="fragrance, drying_alcohol, essential_oil or fragrance_allergen.")


class FlaggedIngredient(BaseModel):
    name: str
    kind: str = Field(examples=["fragrance"])
    label: str = Field(examples=["Fragrance"])
    reason: str


class ReviewStats(BaseModel):
    review_count: int
    avg_rating: float | None
    pct_recommended: float | None = Field(None, description="% of reviewers who recommend it (0-100).")


class SentimentStats(BaseModel):
    score: float | None
    pct_positive: float | None = Field(None, description="0-100")
    pct_negative: float | None = Field(None, description="0-100")
    n_reviews_scored: int = 0


class SkinTypeStats(BaseModel):
    avg_rating: float | None
    review_count: int
    sentiment: SentimentStats | None = Field(
        None, description="None when fewer than 10 scored reviews from this skin type.")


class ClusterRef(BaseModel):
    id: int
    name: str


class XY(BaseModel):
    x: float
    y: float


class ProductDetail(ProductCard):
    price_per_ml: float | None = None
    size_ml: float | None = None
    loves_count: int
    highlights: list[str]
    highlight_flags: list[str] = Field(description="Normalized highlight keys (see /meta highlights).")
    ingredients: list[IngredientInfo]
    key_actives: list[str]
    flagged_ingredients: list[FlaggedIngredient]
    reviews: ReviewStats
    sentiment: SentimentStats
    by_skin_type: dict[str, SkinTypeStats]
    pros: list[str] = Field(description="Frequent 2-3 word phrases in positive reviews.")
    cons: list[str] = Field(description="Frequent 2-3 word phrases in negative reviews.")
    cluster: ClusterRef
    map: XY = Field(description="Position on the 2D product map (t-SNE).")


class SimilarItem(ProductCard):
    similarity: float = Field(description="Ingredient cosine similarity in [0, 1].")
    final_score: float = Field(description="similarity × (1 + 0.3 × sentiment): the ranking score.")
    sentiment_used: float | None = Field(None, description="Sentiment used for re-ranking.")
    sentiment_source: str = Field(description="Skin type whose reviews were used, 'overall' or 'none'.")
    shared_ingredients: list[str] = Field(description="Shared ingredients that contribute most to the score.")
    explanation: str


class SimilarResponse(BaseModel):
    query: ProductCard
    skin_type: SkinType | None
    results: list[SimilarItem]


class DupeItem(ProductCard):
    similarity: float
    savings_pct: float = Field(description="How much cheaper, in %.")
    compared_by: Literal["price_per_ml", "price"] = Field(
        description="price_per_ml when both sizes are known, else sticker price.")
    price_per_ml: float | None
    shared_ingredients: list[str]
    explanation: str


class DupesResponse(BaseModel):
    query: ProductCard
    results: list[DupeItem]


# --------------------------------------------------------------------------
# Recommend / analyze
# --------------------------------------------------------------------------

def _normalize_key(v):
    return re.sub(r"[\s-]+", "_", v.strip().lower()) if isinstance(v, str) else v


class RecommendRequest(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{
        "skin_type": "oily", "concerns": ["acne", "dark spots"], "category": "Treatments",
        "max_price": 40, "avoid_ingredients": ["fragrance", "alcohol denat"], "k": 5}]})

    skin_type: SkinType | None = Field(None, description="Uses reviews from people with this skin type.")
    concerns: list[ConcernKey] = Field(
        default_factory=list, max_length=7,
        description="acne, dryness, oiliness, aging, dark_spots (or 'dark spots'), sensitivity, dullness.")
    category: str | None = Field(None, description="Secondary or tertiary category, e.g. 'Moisturizers'.")
    max_price: float | None = Field(None, gt=0, description="Budget in USD (hard filter).")
    avoid_ingredients: list[str] = Field(
        default_factory=list, max_length=30,
        description="Hard filter. Ingredient names, or groups: fragrance, essential oils, alcohol "
                    "(drying alcohols only), fragrance allergens, parabens, sulfates, silicones, mineral oil.")
    k: int = Field(10, ge=1, le=50)
    max_per_brand: int | None = Field(2, ge=1, description="Diversity cap per brand (null = no cap).")

    @field_validator("concerns", mode="before")
    @classmethod
    def _norm_concerns(cls, v):
        if isinstance(v, list):
            out = []
            for c in map(_normalize_key, v):
                if c not in out:
                    out.append(c)
            return out
        return v


class ScoreComponents(BaseModel):
    concern_match: float | None = Field(None, description="0-1: how well it targets your concerns.")
    sentiment: float = Field(description="0-1: review sentiment (your skin type when available), "
                                         "shrunk toward neutral when based on few reviews.")
    rating: float = Field(description="0-1: percentile of the review-count-adjusted star rating.")


class RecommendItem(ProductCard):
    score: float
    components: ScoreComponents
    matched_concerns: list[str]
    reasons: list[str]
    warnings: list[str] = Field(description="E.g. fragrance when sensitivity is a concern.")


class AvoidInterpretation(BaseModel):
    term: str
    interpreted_as: str
    n_ingredients_matched: int = Field(description="Distinct ingredient names this term excludes.")
    examples: list[str]


class RecommendResponse(BaseModel):
    n_candidates: int = Field(description="Products left after the hard filters.")
    n_excluded_by_avoid: int
    avoid: list[AvoidInterpretation]
    weights: dict[str, float]
    results: list[RecommendItem]


class AnalyzeRequest(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{
        "ingredients": "Water, Niacinamide, Pentylene Glycol, Zinc PCA, Dimethyl Isosorbide, "
                       "Tamarindus Indica Seed Gum, Xanthan Gum, Isoceteth-20, Ethoxydiglycol, "
                       "Phenoxyethanol, Chlorphenesin",
        "k": 5}]})

    ingredients: str = Field(min_length=3, max_length=20000,
                             description="Ingredient list as printed on the package (commas or one per line).")
    k: int = Field(10, ge=1, le=50)
    max_per_brand: int | None = Field(2, ge=1)


class KeyActive(BaseModel):
    name: str
    active_class: str
    targets: list[str]


class AnalyzeMatch(ProductCard):
    similarity: float
    shared_ingredients: list[str]
    explanation: str


class AnalyzeResponse(BaseModel):
    n_parsed: int
    ingredients: list[IngredientInfo]
    key_actives: list[KeyActive]
    flagged: list[FlaggedIngredient]
    n_unknown: int = Field(description="Parsed ingredients not in the similarity vocabulary "
                                       "(in fewer than 2 Sephora products); they can't drive matches.")
    similar: list[AnalyzeMatch]


# --------------------------------------------------------------------------
# Clusters, meta, insights, health
# --------------------------------------------------------------------------

class TopIngredient(BaseModel):
    ingredient: str
    share: float = Field(description="Share of the cluster's products containing it (0-1).")
    lift: float = Field(description="How many times more common than across all products.")


class ClusterSummary(BaseModel):
    id: int
    name: str
    description: str
    size: int
    median_price: float
    median_price_per_ml: float | None
    avg_sentiment: float
    avg_rating: float
    top_ingredients: list[TopIngredient]
    top_categories: dict[str, float]
    common_highlights: dict[str, float]


class ClusterPoint(BaseModel):
    product_id: str
    name: str
    x: float
    y: float


class ClusterDetail(ClusterSummary):
    top_subcategories: dict[str, float]
    distinctive_highlights: dict[str, float]
    pct_no_highlights: float
    top_products: list[ProductCard] = Field(description="Best-rated (review-count-adjusted) products.")
    points: list[ClusterPoint]


class ClustersResponse(BaseModel):
    k: int
    map_method: str
    silhouette: float
    clusters: list[ClusterSummary]


class MapPoint(BaseModel):
    product_id: str
    name: str
    brand: str
    x: float
    y: float
    cluster_id: int
    cluster_name: str
    price_usd: float


class NameCount(BaseModel):
    name: str
    count: int


class Category(NameCount):
    subcategories: list[NameCount]


class Option(BaseModel):
    key: str
    label: str
    description: str | None = None
    count: int | None = None


class CatalogStats(BaseModel):
    n_products: int = Field(description="Recommendable products served.")
    n_brands: int
    n_unique_ingredients: int
    n_reviews: int = Field(description="Reviews with text for these products (cleaned dataset).")
    n_reviews_scored: int = Field(description="Reviews scored by the sentiment model.")
    n_clusters: int


class Meta(BaseModel):
    n_products: int
    stats: CatalogStats
    categories: list[Category]
    brands: list[NameCount]
    price_range: dict[str, float]
    skin_types: list[str]
    concerns: list[Option]
    highlights: list[Option]
    avoid_groups: list[Option]
    clusters: list[ClusterRef]
    sort_options: list[str]


class Health(BaseModel):
    status: Literal["ok"]
    artifacts_built_at: str
    n_products: int
    n_clusters: int


class Metric(BaseModel):
    mae: float
    mae_std: float
    r2: float
    r2_std: float


class FeatureImportance(BaseModel):
    feature: str
    label: str
    importance_pct: float
    r2_drop: float


class GroupImportance(BaseModel):
    group: str
    importance_pct: float
    r2_drop: float


class Insights(BaseModel):
    target: str
    min_reviews: int
    n_products: int
    target_mean: float
    target_std: float
    cv: str
    metrics: dict[str, Metric]
    metrics_product_facts_only: dict[str, Metric] | None
    review_derived_features: list[str]
    top_features: list[FeatureImportance]
    group_importance: list[GroupImportance]
    highlight_effects: dict[str, float]
    findings: list[str]
