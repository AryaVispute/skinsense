export const usd = (v: number | null | undefined, digits = 2) =>
  v == null ? "–" : `$${v.toLocaleString("en-US", { minimumFractionDigits: v % 1 ? digits : 0, maximumFractionDigits: digits })}`

export const int = (v: number | null | undefined) => (v == null ? "–" : Math.round(v).toLocaleString("en-US"))

export const pct = (v: number | null | undefined, digits = 0) => (v == null ? "–" : `${v.toFixed(digits)}%`)

/** sentiment in [-1, 1] -> share of the bar in [0, 1] */
export const sentimentShare = (s: number | null | undefined) => (s == null ? null : (s + 1) / 2)
