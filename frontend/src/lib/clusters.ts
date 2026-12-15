/** Cluster colours, keyed by cluster name (names come from rules in ml/clustering.py
 * and survive re-numbering). Colour is always paired with the name, never used alone. */
const BY_NAME: Record<string, string> = {
  // The eight validated categorical slots (dataviz skill palette), plus bronze and slate for the
  // remaining two groups. Ten hues can't all stay distinct for colour-blind readers, so the map
  // also labels every group directly and the legend filters one group at a time.
  "Niacinamide Hydrators": "#257de0",
  "AHA Exfoliants": "#f47230",
  "BHA Acne & Pore Care": "#00b894",
  "Sunscreens & SPF": "#f2a600",
  "Vitamin C Antioxidants": "#ee7fac",
  "Clean Plant-Oil Hydrators": "#008a17",
  "Budget Basics": "#6a4ce2",
  "Luxury Anti-Aging": "#ec4647",
  "Tinted & Illuminating": "#8a5a2b",
  "Classic Everyday Formulas": "#5e6b7a",
}
const FALLBACK = Object.values(BY_NAME)

export function clusterColor(name: string | undefined, id?: number): string {
  if (name && BY_NAME[name]) return BY_NAME[name]
  return FALLBACK[(id ?? 0) % FALLBACK.length]
}
