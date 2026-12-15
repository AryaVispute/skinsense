import type { ReactNode } from "react"

import { useInsights, useMeta } from "@/api/hooks"
import { ErrorState } from "@/components/common/States"
import { MagicBento, type MagicBentoItem } from "@/components/magic-bento/MagicBento"
import { Skeleton } from "@/components/ui/skeleton"
import { int } from "@/lib/format"

/** "The data behind it": every number comes from /meta and /insights. */
export function DataDashboard() {
  const meta = useMeta()
  const insights = useInsights()
  const s = meta.data?.stats
  const ins = insights.data

  if (meta.isError || insights.isError) {
    return (
      <Section>
        <ErrorState
          error={meta.error ?? insights.error}
          onRetry={() => {
            meta.refetch()
            insights.refetch()
          }}
        />
      </Section>
    )
  }
  if (!s || !ins) {
    return (
      <Section>
        <div className="grid gap-3 md:grid-cols-4" aria-busy>
          <Skeleton className="h-[372px] md:col-span-2 md:row-span-2" />
          {[0, 1, 2, 3].map((i) => (
            <Skeleton key={i} className="h-[180px]" />
          ))}
        </div>
      </Section>
    )
  }

  const groups = ins.group_importance.filter((g) => g.importance_pct > 0)
  const zero = ins.group_importance.filter((g) => g.importance_pct <= 0).map((g) => g.group)
  const top = Math.max(...groups.map((g) => g.importance_pct))
  const gb = ins.metrics["gradient boosting"]
  const base = ins.metrics["baseline (mean)"]
  const gain = base && gb ? Math.round((1 - gb.mae / base.mae) * 100) : null

  const items: MagicBentoItem[] = [
    {
      id: "drivers",
      to: "/insights",
      label: "What drives a product's rating: open Insights",
      colSpan: 2,
      rowSpan: 2,
      content: (
        <>
          <CardLabel>What drives a product’s rating</CardLabel>
          <p className="mt-1 max-w-sm text-sm text-graphite">
            Share of the ratings model’s accuracy each group of facts accounts for, across{" "}
            <span className="num">{int(ins.n_products)}</span> products with {ins.min_reviews}+ reviews.
          </p>
          <ul className="mt-auto space-y-3 pt-6">
            {groups.map((g) => (
              <li key={g.group}>
                <div className="flex justify-between gap-4 text-sm">
                  <span className="text-ink first-letter:uppercase">{g.group}</span>
                  <span className="num text-graphite">{g.importance_pct.toFixed(0)}%</span>
                </div>
                <div className="mt-1.5 h-1.5 rounded-full bg-mist" aria-hidden>
                  <div className="h-full rounded-full bg-rose-500" style={{ width: `${(g.importance_pct / top) * 100}%` }} />
                </div>
              </li>
            ))}
          </ul>
          {zero.length > 0 && (
            <p className="mt-4 text-sm text-graphite">
              <span className="inline-block first-letter:uppercase">{zero.join(" and ")}</span>: 0%. The formula
              alone barely moves the stars.
            </p>
          )}
        </>
      ),
    },
    stat("products", "/products", "Products analysed", int(s.n_products), `Skincare from ${int(s.n_brands)} brands`),
    stat("reviews", "/how-it-works", "Reviews scored", int(s.n_reviews_scored), `Sampled from ${int(s.n_reviews)} reviews`),
    stat("ingredients", "/analyze", "Ingredients indexed", int(s.n_unique_ingredients), "Check any list against them"),
    stat("groups", "/map", "Product groups", int(s.n_clusters), "Clustered by formula, claims and price"),
    {
      id: "model",
      to: "/insights",
      label: "Ratings model accuracy: open Insights",
      colSpan: 4,
      content: (
        <div className="grid h-full gap-6 md:grid-cols-2 md:items-end">
          <div>
            <CardLabel>Predicting average stars</CardLabel>
            <p className="mt-3 font-semibold tracking-tight text-4xl leading-none text-ink [&_.num]:text-accent-ink">
              {gain != null ? (
                <>
                  <span className="num">{gain}%</span> smaller error
                </>
              ) : (
                "–"
              )}
            </p>
            <p className="mt-2 max-w-sm text-sm text-graphite">
              than guessing the catalogue average, with gradient boosting and 5-fold cross-validation.
            </p>
          </div>
          <dl className="space-y-3 text-sm">
            {base && <ErrorBar name="Guess the average" mae={base.mae} max={base.mae} tone="bg-stone" />}
            {gb && <ErrorBar name="Gradient boosting" mae={gb.mae} max={base?.mae ?? gb.mae} tone="bg-rose-500" />}
          </dl>
        </div>
      ),
    },
  ]

  return (
    <Section>
      <MagicBento items={items} columns={4} rowHeight={180} gap={12} radius={12} glowColor="#cb7087" spotlightRadius={280} />
    </Section>
  )
}

function stat(id: string, to: string, label: string, value: string, note: string): MagicBentoItem {
  return {
    id,
    to,
    label: `${label}: ${value}`,
    content: (
      <>
        <CardLabel>{label}</CardLabel>
        <p className="num mt-auto font-semibold tracking-tight text-5xl leading-none text-ink">{value}</p>
        <p className="mt-2 text-sm text-graphite">{note}</p>
      </>
    ),
  }
}

function ErrorBar({ name, mae, max, tone }: { name: string; mae: number; max: number; tone: string }) {
  return (
    <div>
      <div className="flex justify-between gap-4">
        <dt className="text-ink">{name}</dt>
        <dd className="num text-graphite">off by {mae.toFixed(3)} stars on average</dd>
      </div>
      <div className="mt-1.5 h-1.5 rounded-full bg-mist" aria-hidden>
        <div className={`h-full rounded-full ${tone}`} style={{ width: `${(mae / max) * 100}%` }} />
      </div>
    </div>
  )
}

function CardLabel({ children }: { children: ReactNode }) {
  return <h3 className="font-sans text-sm font-medium tracking-normal text-ink">{children}</h3>
}

function Section({ children }: { children: ReactNode }) {
  return (
    <section aria-labelledby="glance-title" className="border-b border-rule">
      <div className="container-page py-16 md:py-20">
        <div className="mb-10 grid gap-4 md:grid-cols-12">
          <h2 id="glance-title" className="text-3xl md:col-span-5 md:text-4xl">
            The data behind it
          </h2>
          <p className="text-graphite md:col-span-5 md:col-start-8 md:pt-2">
            Every figure here is read from the live API, built from the Kaggle Sephora dataset.
          </p>
        </div>
        {children}
      </div>
    </section>
  )
}
