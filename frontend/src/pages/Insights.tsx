import type { ReactNode } from "react"
import { Bar, BarChart, Cell, LabelList, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"

import type { Insights as InsightsData } from "@/api/client"
import { useInsights, useMeta } from "@/api/hooks"
import { PageHeader } from "@/components/common/PageHeader"
import { ErrorState } from "@/components/common/States"
import { Skeleton } from "@/components/ui/skeleton"
import { int } from "@/lib/format"

const AXIS = { fontSize: 12, fill: "var(--chart-axis)" }
const LABEL = { fontSize: 13, fill: "var(--chart-ink)" }

export function Insights() {
  const insights = useInsights()
  const ins = insights.data
  return (
    <>
      <PageHeader
        crumbs={[{ label: "Home", to: "/" }, { label: "Insights" }]}
        title="What drives ratings"
        lede={
          ins
            ? `A gradient boosting model was trained to predict each product’s average star rating from facts about it, across ${int(ins.n_products)} products with at least ${ins.min_reviews} reviews. Here is what it learned.`
            : "A gradient boosting model predicts each product’s average star rating from facts about it. Here is what it learned."
        }
      />
      <div className="container-page py-10">
        {insights.isError ? (
          <ErrorState error={insights.error} onRetry={() => insights.refetch()} />
        ) : !ins ? (
          <div className="grid gap-6 lg:grid-cols-2">
            <Skeleton className="h-80" />
            <Skeleton className="h-80" />
          </div>
        ) : (
          <InsightsBody ins={ins} />
        )}
      </div>
    </>
  )
}

function InsightsBody({ ins }: { ins: InsightsData }) {
  const meta = useMeta()
  const hlLabel = new Map((meta.data?.highlights ?? []).map((h) => [h.key, h.label]))
  const features = ins.top_features.filter((f) => f.importance_pct > 0).slice(0, 10)
  const groups = ins.group_importance
  const metrics = Object.entries(ins.metrics).map(([name, m]) => ({ name, ...m }))
  const baseline = metrics.find((m) => m.name.startsWith("baseline"))
  const effects = Object.entries(ins.highlight_effects)
    .map(([k, v]) => ({ label: hlLabel.get(k) ?? k.replace(/_/g, " "), effect: v }))
    .sort((a, b) => b.effect - a.effect)

  return (
    <div className="space-y-16">
      <section aria-labelledby="findings" className="grid gap-8 lg:grid-cols-12">
        <h2 id="findings" className="text-3xl lg:col-span-4">In plain English</h2>
        <ol className="space-y-5 lg:col-span-8">
          {ins.findings.map((f, i) => (
            <li key={i} className="grid grid-cols-[2rem_1fr] gap-3 border-t border-rule pt-4">
              <span className="num font-semibold tracking-tight text-xl text-accent-ink">{i + 1}</span>
              <p className="leading-relaxed text-ink">{f}</p>
            </li>
          ))}
        </ol>
      </section>

      <div className="grid gap-10 lg:grid-cols-2">
        <ChartCard
          id="groups"
          title="Importance by group"
          note="How much accuracy the model loses when each group of features is shuffled, as a share of the total."
        >
          <div className="h-72" role="img" aria-label={groups.map((g) => `${g.group} ${g.importance_pct}%`).join(", ")}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={groups} layout="vertical" margin={{ left: 8, right: 48 }} barCategoryGap={10}>
                <XAxis type="number" hide domain={[0, "dataMax"]} />
                <YAxis type="category" dataKey="group" width={150} tick={LABEL} axisLine={false} tickLine={false} tickFormatter={cap} />
                <Tooltip cursor={{ fill: "var(--chart-cursor)" }} content={<Tip render={(d: { group: string; importance_pct: number; r2_drop: number }) => `${cap(d.group)}: ${d.importance_pct}% (R² drops by ${d.r2_drop.toFixed(3)} without it)`} />} />
                <Bar dataKey="importance_pct" fill="var(--chart-rose)" radius={4} minPointSize={2} isAnimationActive={false}>
                  <LabelList dataKey="importance_pct" position="right" formatter={(v: unknown) => `${v}%`} style={LABEL} />
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>

        <ChartCard id="features" title="Top individual features" note="Permutation importance of single features, out-of-fold.">
          <div className="h-72" role="img" aria-label={features.map((f) => `${f.label} ${f.importance_pct}%`).join(", ")}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={features} layout="vertical" margin={{ left: 8, right: 48 }} barCategoryGap={6}>
                <XAxis type="number" hide domain={[0, "dataMax"]} />
                <YAxis type="category" dataKey="label" width={190} tick={{ ...LABEL, fontSize: 12 }} axisLine={false} tickLine={false} />
                <Tooltip cursor={{ fill: "var(--chart-cursor)" }} content={<Tip render={(d: { label: string; importance_pct: number }) => `${d.label}: ${d.importance_pct}%`} />} />
                <Bar dataKey="importance_pct" fill="var(--chart-rose-strong)" radius={4} isAnimationActive={false}>
                  <LabelList dataKey="importance_pct" position="right" formatter={(v: unknown) => `${v}%`} style={{ ...LABEL, fontSize: 12 }} />
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>
      </div>

      <section aria-labelledby="metrics" className="grid gap-8 lg:grid-cols-12">
        <div className="lg:col-span-4">
          <h2 id="metrics" className="text-3xl">Model vs baseline</h2>
          <p className="mt-3 text-graphite">
            MAE is the typical error in stars (lower is better). R² is the share of differences between products the
            model explains. Measured with {ins.cv}, so products and their size variants never appear in both training
            and test data.
          </p>
        </div>
        <div className="overflow-x-auto lg:col-span-8">
          <table className="w-full min-w-[32rem] text-sm">
            <caption className="sr-only">Cross-validated metrics</caption>
            <thead>
              <tr className="border-b border-ink text-left">
                <th className="py-2 font-medium">Model</th>
                <th className="py-2 text-right font-medium">MAE (stars)</th>
                <th className="py-2 text-right font-medium">vs baseline</th>
                <th className="py-2 text-right font-medium">R²</th>
              </tr>
            </thead>
            <tbody className="num">
              {metrics.map((m) => (
                <tr key={m.name} className="border-b border-rule">
                  <td className="py-3 capitalize">{m.name}</td>
                  <td className="py-3 text-right">{m.mae.toFixed(3)} <span className="text-graphite">± {m.mae_std.toFixed(3)}</span></td>
                  <td className="py-3 text-right">{baseline && m !== baseline ? `${((1 - m.mae / baseline.mae) * 100).toFixed(0)}% lower` : "–"}</td>
                  <td className="py-3 text-right">{m.r2.toFixed(2)} <span className="text-graphite">± {m.r2_std.toFixed(2)}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
          {ins.metrics_product_facts_only && (
            <p className="mt-3 text-sm text-graphite">
              Using only listing facts (no review-based features such as review count or helpfulness), the best R² is{" "}
              <span className="num text-ink">
                {Math.max(...Object.values(ins.metrics_product_facts_only).map((m) => m.r2)).toFixed(2)}
              </span>
              . Review sentiment is left out entirely: it alone would give R² 0.74, because it is another way of measuring the rating.
            </p>
          )}
        </div>
      </section>

      <ChartCard
        id="highlights"
        title="Highlights and rating"
        note="Difference in average stars between products with and without each Sephora highlight. A raw comparison, not a causal effect."
      >
        <div className="h-[26rem]" role="img" aria-label={effects.map((e) => `${e.label} ${e.effect > 0 ? "+" : ""}${e.effect.toFixed(2)} stars`).join(", ")}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={effects} layout="vertical" margin={{ left: 8, right: 56 }} barCategoryGap={6}>
              <XAxis type="number" tick={AXIS} axisLine={false} tickLine={false} domain={[-0.1, 0.2]} ticks={[-0.1, -0.05, 0, 0.05, 0.1, 0.15, 0.2]} tickFormatter={(v: number) => (v > 0 ? `+${v}` : `${v}`)} />
              <YAxis type="category" dataKey="label" width={140} tick={LABEL} axisLine={false} tickLine={false} />
              <ReferenceLine x={0} stroke="var(--chart-axis)" />
              <Tooltip cursor={{ fill: "var(--chart-cursor)" }} content={<Tip render={(d: { label: string; effect: number }) => `${d.label}: ${d.effect > 0 ? "+" : ""}${d.effect.toFixed(3)} stars`} />} />
              <Bar dataKey="effect" radius={4} isAnimationActive={false}>
                {effects.map((e) => (
                  <Cell key={e.label} fill={e.effect >= 0 ? "var(--chart-rose)" : "var(--chart-neg)"} />
                ))}
                <LabelList dataKey="effect" position="right" formatter={(v: unknown) => (typeof v === "number" ? `${v > 0 ? "+" : ""}${v.toFixed(2)}` : "")} style={{ ...LABEL, fontSize: 12 }} />
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </ChartCard>
    </div>
  )
}

const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1)

function ChartCard({ id, title, note, children }: { id: string; title: string; note: string; children: ReactNode }) {
  return (
    <section aria-labelledby={id} className="card-glow rounded-xl p-5 md:p-6">
      <h2 id={id} className="text-2xl">{title}</h2>
      <p className="mt-2 text-sm text-graphite">{note}</p>
      <div className="mt-6">{children}</div>
    </section>
  )
}

// eslint-disable-next-line @typescript-eslint/no-explicit-any
function Tip({ active, payload, render }: { active?: boolean; payload?: { payload: any }[]; render: (d: any) => string }) {
  if (!active || !payload?.[0]) return null
  return <div className="rounded-md border border-rule bg-card px-3 py-2 text-xs text-ink shadow-sm">{render(payload[0].payload)}</div>
}
