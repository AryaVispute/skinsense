"""Ingredient knowledge: key actives, concerns, flagged ingredients, avoid-list matching.

Ingredient names here use the normalized spelling ml/clean.py produces
(lowercase, no parentheses: "sodium hyaluronate", "alcohol denat").
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache

from ml.clean import normalize_ingredient, parse_ingredients

# --------------------------------------------------------------------------
# Active ingredient classes
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class ActiveClass:
    key: str
    label: str
    names: frozenset[str] = frozenset()
    contains: tuple[str, ...] = ()        # substrings, e.g. "ceramide" for ceramide np/ap/eop
    phrase: str = ""                      # for reasons: "Contains niacinamide, <phrase>"

    def matches(self, ingredient: str) -> bool:
        return ingredient in self.names or any(s in ingredient for s in self.contains)


VITAMIN_C = frozenset({
    "ascorbic acid", "l-ascorbic acid", "3-o-ethyl ascorbic acid", "ethyl ascorbic acid",
    "tetrahexyldecyl ascorbate", "ascorbyl glucoside", "magnesium ascorbyl phosphate",
    "sodium ascorbyl phosphate", "ascorbyl tetraisopalmitate",
})

ACTIVE_CLASSES: dict[str, ActiveClass] = {c.key: c for c in [
    ActiveClass("retinoid", "retinoid", frozenset({
        "retinol", "retinal", "retinaldehyde", "hydroxypinacolone retinoate", "retinyl palmitate",
        "retinyl retinoate", "adapalene"})),
    ActiveClass("bakuchiol", "retinol alternative", frozenset({"bakuchiol"})),
    ActiveClass("bha", "BHA exfoliant", frozenset({"salicylic acid", "betaine salicylate"})),
    ActiveClass("aha", "AHA exfoliant", frozenset({
        "glycolic acid", "lactic acid", "mandelic acid", "malic acid", "tartaric acid"})),
    ActiveClass("pha", "PHA exfoliant", frozenset({"gluconolactone", "lactobionic acid"})),
    ActiveClass("azelaic", "azelaic acid", frozenset({"azelaic acid", "potassium azeloyl diglycinate"})),
    ActiveClass("vitamin_c", "vitamin C", VITAMIN_C, phrase="a form of vitamin C"),
    ActiveClass("niacinamide", "vitamin B3", frozenset({"niacinamide"}), phrase="a form of vitamin B3"),
    ActiveClass("brightener", "brightening agent", frozenset({
        "tranexamic acid", "alpha-arbutin", "alpha arbutin", "arbutin", "kojic acid",
        "glycyrrhiza glabra root extract", "hexylresorcinol"})),
    ActiveClass("acne_agent", "acne treatment", frozenset({"benzoyl peroxide", "sulfur"})),
    ActiveClass("zinc", "oil-regulating zinc", frozenset({"zinc pca", "zinc gluconate"})),
    ActiveClass("clay", "oil-absorbing clay", frozenset({"kaolin", "bentonite"})),
    ActiveClass("tea_tree", "tea tree oil", frozenset({"melaleuca alternifolia leaf oil"})),
    ActiveClass("hydrator", "humectant", frozenset({
        "hyaluronic acid", "sodium hyaluronate", "hydrolyzed hyaluronic acid",
        "sodium hyaluronate crosspolymer", "urea", "polyglutamic acid", "sodium polyglutamate"})),
    ActiveClass("ceramide", "ceramide", contains=("ceramide",), phrase="a skin-barrier lipid"),
    ActiveClass("barrier_lipid", "barrier lipid", frozenset({"squalane", "cholesterol", "shea butter"})),
    ActiveClass("peptide", "peptide", contains=("peptide",)),
    ActiveClass("soothing", "soothing agent", frozenset({
        "centella asiatica extract", "centella asiatica leaf extract", "madecassoside", "asiaticoside",
        "allantoin", "bisabolol", "panthenol", "avena sativa kernel flour", "avena sativa kernel extract",
        "colloidal oatmeal", "beta-glucan"})),
    ActiveClass("uv_mineral", "mineral UV filter", frozenset({
        "zinc oxide", "titanium dioxide", "ci 77891/titanium dioxide", "titanium dioxide/ci 77891"})),
    ActiveClass("uv_chemical", "chemical UV filter", frozenset({
        "avobenzone", "homosalate", "octisalate", "octocrylene", "octinoxate",
        "ethylhexyl methoxycinnamate", "oxybenzone", "benzophenone-3", "bemotrizinol",
        "bis-ethylhexyloxyphenol methoxyphenyl triazine", "ethylhexyl triazone",
        "diethylamino hydroxybenzoyl hexyl benzoate"})),
]}


def reason_phrase(cls: ActiveClass, ingredient: str) -> str:
    """'Contains <ingredient><phrase>': ', a BHA exfoliant', '' when the name says it."""
    if cls.phrase:
        return f", {cls.phrase}"
    if cls.label in ingredient or ingredient in cls.label:
        return ""
    return f", {'an' if cls.label[0].lower() in 'aeiou' else 'a'} {cls.label}"


@lru_cache(maxsize=65536)
def active_class_of(ingredient: str) -> ActiveClass | None:
    for c in ACTIVE_CLASSES.values():
        if c.matches(ingredient):
            return c
    return None


# --------------------------------------------------------------------------
# Flagged ingredients (possible irritants)
# --------------------------------------------------------------------------

FRAGRANCE_NAMES = frozenset({"fragrance", "parfum", "aroma", "flavor", "natural fragrance"})
DRYING_ALCOHOLS = frozenset({
    "alcohol denat", "alcohol", "denatured alcohol", "ethanol", "isopropyl alcohol",
    "sd alcohol 40", "sd alcohol 40b", "sd alcohol 40-b", "sd alcohol"})
FRAGRANCE_ALLERGENS = frozenset({
    "limonene", "linalool", "citral", "geraniol", "eugenol", "isoeugenol", "citronellol", "coumarin",
    "farnesol", "benzyl benzoate", "benzyl salicylate", "benzyl cinnamate", "cinnamal",
    "hexyl cinnamal", "amyl cinnamal", "cinnamyl alcohol", "hydroxycitronellal", "anise alcohol",
    "alpha-isomethyl ionone", "butylphenyl methylpropional", "evernia prunastri extract"})
# Plant genera whose leaf/peel/flower/herb oils are essential oils (fragrant, can irritate).
# Seed and kernel oils (sunflower, jojoba...) are carrier oils and don't count.
ESSENTIAL_GENERA = (
    "citrus", "lavandula", "eucalyptus", "mentha", "melaleuca", "rosmarinus", "cymbopogon",
    "pelargonium", "cananga", "jasminum", "santalum", "cedrus", "salvia", "origanum", "thymus",
    "cinnamomum", "eugenia", "juniperus", "cupressus", "boswellia", "commiphora", "pogostemon",
    "vetiveria", "anthemis", "chamomilla", "michelia", "litsea", "ocimum", "coriandrum",
    "pinus", "abies", "aniba", "rosa damascena", "pelargonium graveolens", "peppermint",
    "lavender", "bergamot", "lemon", "orange", "ylang", "tea tree")

FLAG_KINDS = {
    "fragrance": ("Fragrance", "Added fragrance is a common cause of irritation for sensitive skin."),
    "drying_alcohol": ("Drying alcohol", "Denatured / simple alcohols can dry out and irritate skin."),
    "essential_oil": ("Essential oil", "Fragrant plant oil; can irritate sensitive skin."),
    "fragrance_allergen": ("Fragrance allergen", "One of the EU-listed fragrance allergens."),
}


def is_essential_oil(ingredient: str) -> bool:
    if "essential oil" in ingredient:
        return True
    if not ingredient.endswith("oil") or "seed oil" in ingredient or "kernel oil" in ingredient:
        return False
    return any(re.search(rf"\b{re.escape(g)}\b", ingredient) for g in ESSENTIAL_GENERA)


@lru_cache(maxsize=65536)
def flag_of(ingredient: str) -> str | None:
    """Flag kind for a possibly irritating ingredient, else None."""
    if ingredient in FRAGRANCE_NAMES or "fragrance" in ingredient or "parfum" in ingredient:
        return "fragrance"
    if ingredient in DRYING_ALCOHOLS or ingredient.startswith(("alcohol denat", "sd alcohol")):
        return "drying_alcohol"
    if is_essential_oil(ingredient):
        return "essential_oil"
    if ingredient in FRAGRANCE_ALLERGENS:
        return "fragrance_allergen"
    return None


# --------------------------------------------------------------------------
# Concerns
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Concern:
    key: str
    label: str
    description: str
    actives: dict[str, float]                 # active class -> evidence weight (0-1)
    flags: dict[str, float]                   # highlight flag -> evidence weight
    # flagged kind (fragrance...) or active class (retinoid...) -> penalty
    penalties: dict[str, float] = field(default_factory=dict)


CONCERNS: dict[str, Concern] = {c.key: c for c in [
    Concern("acne", "acne", "Breakouts and blemishes",
            {"bha": 1.0, "acne_agent": 1.0, "azelaic": 0.7, "niacinamide": 0.6, "retinoid": 0.6,
             "zinc": 0.5, "tea_tree": 0.4},
            {"for_acne": 0.7, "for_pores": 0.3}),
    Concern("dryness", "dryness", "Dry, tight or flaky skin",
            {"ceramide": 0.9, "hydrator": 0.7, "barrier_lipid": 0.6},
            {"for_dryness": 0.7, "hydrating": 0.5}),
    Concern("oiliness", "oiliness", "Excess oil and shine",
            {"niacinamide": 0.8, "bha": 0.8, "zinc": 0.7, "clay": 0.6},
            {"for_oiliness": 0.7, "for_pores": 0.4}),
    Concern("aging", "aging", "Fine lines, wrinkles and firmness",
            {"retinoid": 1.0, "bakuchiol": 0.8, "peptide": 0.7, "vitamin_c": 0.6, "aha": 0.5},
            {"anti_aging": 0.7}),
    Concern("dark_spots", "dark spots", "Dark spots and uneven tone",
            {"brightener": 1.0, "vitamin_c": 0.9, "azelaic": 0.8, "niacinamide": 0.7, "aha": 0.5,
             "retinoid": 0.5},
            {"brightening": 0.6}),
    Concern("dullness", "dullness", "Dull skin and rough texture",
            {"aha": 0.9, "vitamin_c": 0.8, "pha": 0.7, "niacinamide": 0.5, "bha": 0.4},
            {"brightening": 0.7}),
    Concern("sensitivity", "sensitivity", "Easily irritated or reactive skin",
            {"soothing": 0.7, "ceramide": 0.6},
            {"fragrance_free": 0.6, "for_redness": 0.6},
            {"fragrance": 0.5, "drying_alcohol": 0.4, "essential_oil": 0.3,
             # strong actives can sting reactive skin: a light penalty, not a ban
             "retinoid": 0.2, "aha": 0.15, "bha": 0.1, "acne_agent": 0.2}),
]}


def concerns_for_class(active_key: str) -> list[str]:
    return [c.key for c in CONCERNS.values() if active_key in c.actives]


# --------------------------------------------------------------------------
# Avoid list: interpret what the user typed
# --------------------------------------------------------------------------

# Keywords that stand for a group of ingredients rather than one name.
AVOID_GROUPS: dict[str, tuple[str, callable]] = {
    "fragrance": ("fragrance / parfum", lambda i: flag_of(i) == "fragrance"),
    "essential oils": ("essential oils", is_essential_oil),
    "alcohol": ("drying alcohols (alcohol denat, alcohol, isopropyl alcohol...); fatty alcohols "
                "like cetyl alcohol are moisturizing and not excluded",
                lambda i: flag_of(i) == "drying_alcohol"),
    "fragrance allergens": ("fragrance allergens (limonene, linalool...)", lambda i: i in FRAGRANCE_ALLERGENS),
    "parabens": ("parabens", lambda i: "paraben" in i),
    "sulfates": ("sulfate surfactants (SLS, SLES...)",
                 lambda i: any(s in i for s in ("lauryl sulfate", "laureth sulfate", "coco-sulfate",
                                                "coco sulfate", "myreth sulfate"))),
    "silicones": ("silicones (dimethicone, cyclopentasiloxane...)",
                  lambda i: any(s in i for s in ("methicone", "siloxane", "dimethiconol", "silsesquioxane"))),
    "mineral oil": ("mineral oil / paraffin", lambda i: i in {"mineral oil", "paraffinum liquidum", "paraffin"}),
}
AVOID_ALIASES = {
    "essential oil": "essential oils", "alcohol denat": "alcohol", "drying alcohol": "alcohol",
    "drying alcohols": "alcohol", "denatured alcohol": "alcohol", "parfum": "fragrance",
    "fragrances": "fragrance", "paraben": "parabens", "sulfate": "sulfates", "sls": "sulfates",
    "silicone": "silicones", "fragrance allergen": "fragrance allergens",
}


@dataclass
class AvoidRule:
    term: str
    interpreted_as: str
    predicate: callable


def avoid_rule(term: str) -> AvoidRule | None:
    """Turn a user's avoid term into a rule. Group keywords (fragrance, alcohol,
    parabens...) expand to their group; anything else is normalized like
    ml/clean.py does and matches whole words ("lanolin" also matches
    "lanolin alcohol"). Returns None for empty / non-ingredient input."""
    raw = re.sub(r"\s+", " ", term.strip().lower())
    key = AVOID_ALIASES.get(raw, raw)
    if key in AVOID_GROUPS:
        label, pred = AVOID_GROUPS[key]
        return AvoidRule(term, label, pred)
    name = normalize_ingredient(raw)
    if not name:
        return None
    forms = {name, name[:-1]} if name.endswith("s") and len(name) > 4 else {name}
    pattern = re.compile(r"(?:^|[\s/,-])(?:" + "|".join(map(re.escape, forms)) + r")(?:$|[\s/,-])")
    return AvoidRule(term, f"ingredients named “{name}”", lambda i: bool(pattern.search(i)))


# --------------------------------------------------------------------------
# Parsing pasted text
# --------------------------------------------------------------------------

def parse_pasted(text: str) -> list[str]:
    """Parse a pasted ingredient list with the same parser as ml/clean.py.

    Line breaks: if the text has no commas/semicolons it's one ingredient per
    line; otherwise line breaks are just wrapping and become spaces.
    """
    text = text.strip()
    if not re.search(r"[,;]", text):
        text = ", ".join(line for line in text.splitlines() if line.strip())
    else:
        text = re.sub(r"\s*\n\s*", " ", text)
    # The parser expects a Sephora cell (a stringified list); give it a list literal.
    return parse_ingredients(repr([text]))
