import { useState } from "react"
import { Link, useParams, useSearchParams } from "react-router"
import { AlertTriangle } from "lucide-react"
import { Bar, BarChart, Cell, LabelList, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"

import { ApiError, type ProductDetail as Detail, type SkinType } from "@/api/client"
import { useClusters, useDupes, useProduct, useSimilar } from "@/api/hooks"
import { Crumbs } from "@/components/common/PageHeader"
import { EmptyState, ErrorState } from "@/components/common/States"
import {
  CategoryIcon,
  Chip,
  ClusterTag,
  ProductCard,
  ProductCardSkeleton,
  SaveButton,
  SentimentBar,
} from "@/components/product/ProductCard"
import { Skeleton } from "@/components/ui/skeleton"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { int, pct, usd } from "@/lib/format"

import { NotFound } from "./NotFound"

const TABS = ["overview", "ingredients", "reviews", "similar", "dupes"] as const
type Tab = (typeof TABS)[number]
const TAB_LABEL: Record<Tab, string> = {
  overview: "Overview",
  ingredients: "Ingredients",
  reviews: "Reviews insight",
  similar: "Similar",
  dupes: "Dupes",
}

export function ProductDetail() {
  const { id } = useParams()
  const [params, setParams] = useSearchParams()
  const product = useProduct(id)
  const tabParam = params.get("tab") as Tab | null
  const tab: Tab = tabParam && TABS.includes(tabParam) ? tabParam : "overview"

  if (product.error instanceof ApiError && product.error.status === 404) return <NotFound what="product" />
  if (product.isError)
    return (
      <div className="container-page py-16">
        <ErrorState title="This product didn't load" error={product.error} onRetry={() => product.refetch()} />
      </div>
    )
  const p = product.data

  return (
    <>
      <header className="rose-wash border-b border-rule">
        <div className="container-page py-10 md:py-12">
          <Crumbs
            items={[
              { label: "Home", to: "/" },
              { label: "Explore", to: "/products" },
              ...(p?.secondary_category
                ? [{ label: p.secondary_category, to: `/products?category=${encodeURIComponent(p.secondary_category)}` }]
                : []),
              { label: p?.name ?? "Product" },
            ]}
          />
          {!p ? (
            <div className="mt-6 space-y-3" aria-busy>
              <Skeleton className="h-4 w-32" />
              <Skeleton className="h-12 w-2/3" />
              <Skeleton className="h-6 w-48" />
            </div>
          ) : (
            <div className="mt-6 grid gap-8 lg:grid-cols-12">
              <div className="lg:col-span-7">
                <p className="flex items-center gap-2 text-sm text-graphite">
                  <CategoryIcon category={p.secondary_category} />
                  {p.tertiary_category ?? p.secondary_category}
                </p>
                <p className="mt-4 text-lg text-ink">
                  <Link to={`/products?brand=${encodeURIComponent(p.brand)}`} className="hover:underline underline-offset-4">
                    {p.brand}
                  </Link>
                </p>
                <div className="mt-1 flex items-start gap-3">
                  <h1 className="text-4xl leading-[1.08] md:text-5xl">{p.name}</h1>
                  <SaveButton id={p.product_id} name={p.name} className="mt-2" />
                </div>
                <div className="mt-5 flex flex-wrap items-center gap-x-5 gap-y-2">
                  <ClusterTag id={p.cluster.id} name={p.cluster.name} />
                  {p.highlights.slice(0, 4).map((h) => (
                    <Chip key={h}>{h}</Chip>
                  ))}
                </div>
              </div>
              <dl className="grid grid-cols-2 gap-px self-end overflow-hidden rounded-xl border border-rule bg-rule lg:col-span-5">
                <Stat label="Price" value={usd(p.price_usd)} note={[p.size, p.price_per_ml != null ? `${usd(p.price_per_ml)} per mL` : null].filter(Boolean).join(", ") || undefined} />
                <Stat
                  label="Rating"
                  value={p.reviews.avg_rating != null ? `${p.reviews.avg_rating.toFixed(2)}★` : "–"}
                  note={`${int(p.reviews.review_count)} reviews`}
                />
                <Stat
                  label="Would recommend"
                  value={pct(p.reviews.pct_recommended)}
                  note="of reviewers"
                />
                <div className="bg-card p-4">
                  <dt className="text-xs text-graphite">Review sentiment</dt>
                  <dd className="num mt-1 font-semibold tracking-tight text-3xl">
                    {p.sentiment.score != null ? (p.sentiment.score > 0 ? "+" : "") + p.sentiment.score.toFixed(2) : "–"}
                  </dd>
                  <div className="mt-2">
                    <SentimentBar score={p.sentiment.score} label={false} />
                  </div>
                </div>
              </dl>
            </div>
          )}
        </div>
      </header>

      <div className="container-page py-8">
        <Tabs
          value={tab}
          onValueChange={(v) => {
            const next = new URLSearchParams(params)
            if (v === "overview") next.delete("tab")
            else next.set("tab", v)
            setParams(next, { replace: true })
          }}
        >
          <div>
            <TabsList variant="line" className="w-full flex-wrap justify-start gap-y-2 group-data-horizontal/tabs:h-auto sm:w-max">
              {TABS.map((t) => (
                <TabsTrigger key={t} value={t} className="h-9 flex-none px-3 after:bg-rose-400">
                  {TAB_LABEL[t]}
                </TabsTrigger>
              ))}
            </TabsList>
          </div>
          <div className="mt-8">
            {!p ? (
              <Skeleton className="h-64 w-full" />
            ) : (
              <>
                <TabsContent value="overview">
                  <Overview p={p} />
                </TabsContent>
                <TabsContent value="ingredients">
                  <Ingredients p={p} />
                </TabsContent>
                <TabsContent value="reviews">
                  <ReviewsInsight p={p} />
                </TabsContent>
                <TabsContent value="similar">
                  <Similar p={p} />
                </TabsContent>
                <TabsContent value="dupes">
                  <Dupes p={p} />
                </TabsContent>
              </>
            )}
          </div>
        </Tabs>
      </div>
    </>
  )
}

function Stat({ label, value, note }: { label: string; value: string; note?: string }) {
  return (
    <div className="bg-card p-4">
      <dt className="text-xs text-graphite">{label}</dt>
      <dd className="num mt-1 font-semibold tracking-tight text-3xl">{value}</dd>
      {note && <dd className="mt-1 text-xs text-graphite">{note}</dd>}
    </div>
  )
}

/* -------------------------------------------------------------- overview */

function Overview({ p }: { p: Detail }) {
  const clusters = useClusters()
  const c = clusters.data?.clusters.find((x) => x.id === p.cluster.id)
  return (
    <div className="grid gap-10 lg:grid-cols-12">
      <section className="lg:col-span-7" aria-labelledby="ov-actives">
        <h2 id="ov-actives" className="text-2xl">
          Key actives
        </h2>
        {p.key_actives.length ? (
          <ul className="mt-4 divide-y divide-rule border-y border-rule">
            {p.ingredients
              .filter((i) => i.is_key_active)
              .map((i) => (
                <li key={i.name} className="flex flex-wrap items-baseline justify-between gap-2 py-3">
                  <span>
                    <span className="text-ink">{i.name}</span>{" "}
                    <span className="text-sm text-graphite">({i.active_class})</span>
                  </span>
                  <span className="text-sm text-graphite">
                    position {i.position}
                    {(i.targets ?? []).length ? `, targets ${(i.targets ?? []).join(", ")}` : ""}
                  </span>
                </li>
              ))}
          </ul>
        ) : (
          <p className="mt-3 text-graphite">
            No headline actives (like retinoids, acids, vitamin C or niacinamide) in this formula. Its similarity
            matches are driven by its base ingredients.
          </p>
        )}

        <h2 className="mt-10 text-2xl">Worth knowing</h2>
        {p.flagged_ingredients.length ? (
          <ul className="mt-4 space-y-3">
            {p.flagged_ingredients.map((f) => (
              <li key={f.name} className="flex gap-3">
                <AlertTriangle className="mt-0.5 size-4 shrink-0 text-warn-ink" strokeWidth={1.5} aria-hidden />
                <span>
                  <span className="text-ink">{f.name}</span> <span className="text-graphite">({f.label}). {f.reason}</span>
                </span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="mt-3 text-graphite">No fragrance, essential oils, drying alcohols or other common irritants flagged.</p>
        )}
      </section>

      <aside className="space-y-6 lg:col-span-5">
        <div className="card-glow rounded-xl p-5">
          <p className="text-sm text-graphite">Product group</p>
          <p className="mt-2 font-semibold tracking-tight text-2xl">{p.cluster.name}</p>
          {c && <p className="mt-2 text-sm leading-relaxed text-graphite">{c.description}</p>}
          <div className="mt-4 flex flex-wrap gap-4 text-sm">
            <Link to={`/map?cluster=${p.cluster.id}&focus=${p.product_id}`} className="text-accent-ink underline decoration-tint-edge underline-offset-4 hover:decoration-accent-ink">
              See it on the product map
            </Link>
            <Link to={`/products?cluster=${p.cluster.id}`} className="text-accent-ink underline decoration-tint-edge underline-offset-4 hover:decoration-accent-ink">
              Browse the group
            </Link>
          </div>
        </div>
        {p.highlights.length > 0 && (
          <div className="card-glow rounded-xl p-5">
            <p className="text-sm text-graphite">Sephora highlights</p>
            <div className="mt-3 flex flex-wrap gap-2">
              {p.highlights.map((h) => (
                <Chip key={h}>{h}</Chip>
              ))}
            </div>
          </div>
        )}
        <div className="card-glow rounded-xl p-5 text-sm text-graphite">
          <span className="num text-ink">{int(p.loves_count)}</span> Sephora shoppers have loved this product.
          Ingredient list of <span className="num text-ink">{p.ingredients.length}</span> {p.ingredients.length === 1 ? "item" : "items"}.
        </div>
      </aside>
    </div>
  )
}

/* ----------------------------------------------------------- ingredients */

function Ingredients({ p }: { p: Detail }) {
  const flagged = new Map(p.flagged_ingredients.map((f) => [f.name, f]))
  return (
    <div className="grid gap-10 lg:grid-cols-12">
      <div className="lg:col-span-8">
        <h2 className="sr-only">Ingredient list</h2>
        <ol className="divide-y divide-rule border-y border-rule">
          {p.ingredients.map((i) => {
            const f = flagged.get(i.name)
            return (
              <li
                key={`${i.position}-${i.name}`}
                className={`grid grid-cols-[2.5rem_1fr] gap-3 py-2.5 pl-2 ${i.is_key_active ? "bg-tint" : f ? "bg-warn-bg/60" : ""}`}
              >
                <span className="num pt-0.5 text-sm text-stone">{i.position}</span>
                <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
                  <span className={i.is_key_active ? "font-medium text-ink" : "text-ink"}>{i.name}</span>
                  {i.is_key_active && <Chip tone="rose">Key active: {i.active_class}</Chip>}
                  {f && (
                    <Chip tone="warn">
                      <AlertTriangle className="mr-1 size-3" strokeWidth={1.5} aria-hidden />
                      {f.label}
                    </Chip>
                  )}
                  {i.is_key_active && (i.targets ?? []).length > 0 && (
                    <span className="text-xs text-graphite">targets {(i.targets ?? []).join(", ")}</span>
                  )}
                </div>
              </li>
            )
          })}
        </ol>
      </div>
      <aside className="space-y-4 text-sm text-graphite lg:col-span-4">
        <div className="card-glow rounded-xl p-5">
          <p className="font-medium text-ink">Reading the list</p>
          <p className="mt-2 leading-relaxed">
            Ingredients are listed from highest to lowest concentration. SkinSense counts the first ten in full and
            gives later ones less weight, except key actives, which count wherever they appear.
          </p>
          <ul className="mt-4 space-y-2">
            <li className="flex items-center gap-2">
              <span className="size-3 rounded-sm border border-tint-edge bg-tint" aria-hidden /> Key active
            </li>
            <li className="flex items-center gap-2">
              <span className="size-3 rounded-sm border border-warn-edge bg-warn-bg" aria-hidden /> Flagged: a common irritant for sensitive skin
            </li>
          </ul>
        </div>
        <p>
          Ingredient names are cleaned from Sephora’s listing; a few source lists are incomplete or merge two names.
        </p>
      </aside>
    </div>
  )
}

/* --------------------------------------------------------------- reviews */

const SKIN_LABEL: Record<string, string> = { dry: "Dry", oily: "Oily", combination: "Combination", normal: "Normal" }

function ReviewsInsight({ p }: { p: Detail }) {
  const rows = Object.entries(p.by_skin_type).map(([skin, s]) => ({
    skin: SKIN_LABEL[skin] ?? skin,
    sentiment: s.sentiment?.score ?? null,
    scored: s.sentiment?.n_reviews_scored ?? 0,
    rating: s.avg_rating,
    reviews: s.review_count,
  }))
  const chartRows = rows.filter((r) => r.sentiment != null)

  return (
    <div className="grid gap-10 lg:grid-cols-12">
      <section className="lg:col-span-7" aria-labelledby="rv-chart">
        <h2 id="rv-chart" className="text-2xl">
          Sentiment by skin type
        </h2>
        <p className="mt-2 text-sm text-graphite">
          Average sentiment of scored reviews, from −1 (negative) to +1 (positive). Overall:{" "}
          <span className="num text-ink">{p.sentiment.score?.toFixed(2) ?? "–"}</span> across{" "}
          <span className="num">{int(p.sentiment.n_reviews_scored)}</span> scored reviews,{" "}
          <span className="num">{pct(p.sentiment.pct_positive)}</span> positive.
        </p>
        {chartRows.length === 0 ? (
          <div className="mt-6">
            <EmptyState title="Not enough reviews by skin type">
              A skin type needs at least 10 scored reviews before its sentiment is shown.
            </EmptyState>
          </div>
        ) : (
          <div className="mt-6 h-64" role="img" aria-label={`Sentiment by skin type: ${chartRows.map((r) => `${r.skin} ${r.sentiment?.toFixed(2)}`).join(", ")}`}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartRows} layout="vertical" margin={{ top: 4, right: 48, bottom: 4, left: 8 }} barCategoryGap={14}>
                <XAxis type="number" domain={[-1, 1]} ticks={[-1, -0.5, 0, 0.5, 1]} tick={{ fontSize: 12, fill: "var(--chart-axis)" }} axisLine={false} tickLine={false} />
                <YAxis type="category" dataKey="skin" width={96} tick={{ fontSize: 13, fill: "var(--chart-ink)" }} axisLine={false} tickLine={false} />
                <ReferenceLine x={0} stroke="var(--chart-axis)" />
                <Tooltip
                  cursor={{ fill: "var(--chart-cursor)" }}
                  content={({ active, payload }) => {
                    const r = payload?.[0]?.payload as (typeof chartRows)[number] | undefined
                    if (!active || !r) return null
                    return (
                      <div className="rounded-md border border-rule bg-card px-3 py-2 text-xs shadow-sm">
                        <p className="font-medium text-ink">{r.skin} skin</p>
                        <p className="num text-graphite">Sentiment {r.sentiment?.toFixed(2)} from {r.scored} scored reviews</p>
                        <p className="num text-graphite">{r.rating?.toFixed(2) ?? "–"}★ from {int(r.reviews)} ratings</p>
                      </div>
                    )
                  }}
                />
                <Bar dataKey="sentiment" radius={4} isAnimationActive={false}>
                  {chartRows.map((r) => (
                    <Cell key={r.skin} fill={(r.sentiment ?? 0) >= 0 ? "var(--chart-rose)" : "var(--chart-neg)"} />
                  ))}
                  <LabelList dataKey="sentiment" position="right" formatter={(v: unknown) => (typeof v === "number" ? v.toFixed(2) : "")} style={{ fontSize: 12, fill: "var(--chart-ink)" }} />
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
        <table className="mt-6 w-full text-sm">
          <caption className="sr-only">Ratings and sentiment by skin type</caption>
          <thead>
            <tr className="border-b border-rule text-left text-graphite">
              <th className="py-2 font-normal">Skin type</th>
              <th className="py-2 text-right font-normal">Avg rating</th>
              <th className="py-2 text-right font-normal">Ratings</th>
              <th className="py-2 text-right font-normal">Scored reviews</th>
            </tr>
          </thead>
          <tbody className="num">
            {rows.map((r) => (
              <tr key={r.skin} className="border-b border-rule">
                <td className="py-2">{r.skin}</td>
                <td className="py-2 text-right">{r.rating?.toFixed(2) ?? "–"}</td>
                <td className="py-2 text-right">{int(r.reviews)}</td>
                <td className="py-2 text-right">{r.scored || "–"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section className="space-y-6 lg:col-span-5" aria-labelledby="rv-phrases">
        <h2 id="rv-phrases" className="text-2xl">
          What reviewers mention
        </h2>
        <PhraseList title="In positive reviews" items={p.pros} tone="rose" />
        <PhraseList title="In negative reviews" items={p.cons} tone="plain" />
        <p className="text-xs text-graphite">
          Phrases from Sephora reviews, extracted automatically from the scored sample. They show what people talk
          about, not verified claims.
        </p>
      </section>
    </div>
  )
}

function PhraseList({ title, items, tone }: { title: string; items: string[]; tone: "rose" | "plain" }) {
  return (
    <div className="card-glow rounded-xl p-5">
      <p className="text-sm font-medium text-ink">{title}</p>
      {items.length ? (
        <ul className="mt-3 flex flex-wrap gap-2">
          {items.map((t) => (
            <li key={t}>
              <Chip tone={tone}>“{t}”</Chip>
            </li>
          ))}
        </ul>
      ) : (
        <p className="mt-2 text-sm text-graphite">Not enough reviews to pick out phrases.</p>
      )}
    </div>
  )
}

/* --------------------------------------------------------------- similar */

const SKIN_OPTIONS: { value: SkinType | "any"; label: string }[] = [
  { value: "any", label: "Any skin" },
  { value: "dry", label: "Dry" },
  { value: "oily", label: "Oily" },
  { value: "combination", label: "Combination" },
  { value: "normal", label: "Normal" },
]

function Similar({ p }: { p: Detail }) {
  const [skin, setSkin] = useState<SkinType | "any">("any")
  const [sameCategory, setSameCategory] = useState(false)
  const similar = useSimilar(p.product_id, {
    k: 9,
    skin_type: skin === "any" ? null : skin,
    same_category: sameCategory,
  })
  return (
    <div>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="max-w-xl">
          <h2 className="text-2xl">Products with a similar formula</h2>
          <p className="mt-2 text-sm text-graphite">
            Ranked by ingredient similarity, then nudged up or down by review sentiment
            {skin !== "any" ? ` from ${skin}-skin reviewers` : ""}. At most two per brand.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-4">
          <div role="radiogroup" aria-label="Skin type for review sentiment" className="flex flex-wrap rounded-lg border border-rule p-0.5">
            {SKIN_OPTIONS.map((o) => (
              <button
                key={o.value}
                type="button"
                role="radio"
                aria-checked={skin === o.value}
                onClick={() => setSkin(o.value)}
                className={`rounded-md px-3 py-1.5 text-sm transition-colors ${
                  skin === o.value ? "bg-primary text-primary-foreground" : "text-graphite hover:text-ink"
                }`}
              >
                {o.label}
              </button>
            ))}
          </div>
          <label className="flex items-center gap-2 text-sm text-graphite">
            <input type="checkbox" checked={sameCategory} onChange={(e) => setSameCategory(e.target.checked)} className="size-4 accent-rose-500" />
            Same category only
          </label>
        </div>
      </div>
      <div className="mt-8">
        {similar.isError ? (
          <ErrorState error={similar.error} onRetry={() => similar.refetch()} />
        ) : !similar.data ? (
          <CardGridSkeleton />
        ) : similar.data.results.length === 0 ? (
          <EmptyState title="No close matches">This formula is unusual: no product shares enough of its ingredients.</EmptyState>
        ) : (
          <div className={`grid gap-4 sm:grid-cols-2 xl:grid-cols-3 ${similar.isPlaceholderData ? "opacity-60" : ""}`}>
            {similar.data.results.map((r) => (
              <ProductCard
                key={r.product_id}
                p={r}
                footer={
                  <div>
                    <div className="flex justify-between text-xs text-graphite">
                      <span>Ingredient similarity</span>
                      <span className="num text-ink">{(r.similarity * 100).toFixed(0)}%</span>
                    </div>
                    <p className="mt-2 text-xs text-graphite">Shares</p>
                    <div className="mt-1.5 flex flex-wrap gap-1.5">
                      {r.shared_ingredients.slice(0, 5).map((i) => (
                        <Chip key={i}>{i}</Chip>
                      ))}
                    </div>
                  </div>
                }
              />
            ))}
          </div>
        )}
      </div>
    </div>
  )
}

/* ----------------------------------------------------------------- dupes */

function Dupes({ p }: { p: Detail }) {
  const dupes = useDupes(p.product_id, 6)
  return (
    <div>
      <div className="max-w-xl">
        <h2 className="text-2xl">Cheaper alternatives</h2>
        <p className="mt-2 text-sm text-graphite">
          Products with a similar formula that cost less, compared per millilitre when both sizes are known.
        </p>
      </div>
      <div className="mt-8">
        {dupes.isError ? (
          <ErrorState error={dupes.error} onRetry={() => dupes.refetch()} />
        ) : !dupes.data ? (
          <CardGridSkeleton />
        ) : dupes.data.results.length === 0 ? (
          <EmptyState title="No cheaper dupes found">
            Nothing cheaper shares enough of this formula
            {p.price_usd < 20 ? `; at ${usd(p.price_usd)} it is already one of the more affordable options` : ""}.
          </EmptyState>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {dupes.data.results.map((r) => (
              <ProductCard
                key={r.product_id}
                p={r}
                footer={
                  <div>
                    <p className="flex items-baseline gap-2">
                      <span className="num font-semibold tracking-tight text-3xl text-accent-ink">{Math.round(r.savings_pct)}%</span>
                      <span className="text-sm text-graphite">
                        cheaper {r.compared_by === "price_per_ml" ? "per mL" : "on price"}
                      </span>
                    </p>
                    <div className="mt-2 flex justify-between text-xs text-graphite">
                      <span>Ingredient similarity</span>
                      <span className="num text-ink">{(r.similarity * 100).toFixed(0)}%</span>
                    </div>
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {r.shared_ingredients.slice(0, 4).map((i) => (
                        <Chip key={i}>{i}</Chip>
                      ))}
                    </div>
                  </div>
                }
              />
            ))}
          </div>
        )}
      </div>
    </div>
  )
}

function CardGridSkeleton() {
  return (
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
      {Array.from({ length: 6 }, (_, i) => (
        <ProductCardSkeleton key={i} />
      ))}
    </div>
  )
}
