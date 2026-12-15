import { useMemo } from "react"
import { Link, useNavigate, useSearchParams } from "react-router"
import { ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis, ZAxis } from "recharts"

import type { MapPoint } from "@/api/client"
import { useClusterMap, useClusters } from "@/api/hooks"
import { PageHeader } from "@/components/common/PageHeader"
import { ErrorState } from "@/components/common/States"
import { Skeleton } from "@/components/ui/skeleton"
import { clusterColor } from "@/lib/clusters"
import { usd } from "@/lib/format"

const MUTED = "var(--chart-muted)"

export function ProductMap() {
  const map = useClusterMap()
  const clusters = useClusters()
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const selected = params.get("cluster") != null ? Number(params.get("cluster")) : null
  const focus = params.get("focus")

  const select = (id: number | null) => {
    const next = new URLSearchParams(params)
    next.delete("focus")
    if (id == null || id === selected) next.delete("cluster")
    else next.set("cluster", String(id))
    setParams(next, { replace: true })
  }

  const byCluster = useMemo(() => {
    const groups = new Map<number, MapPoint[]>()
    for (const p of map.data ?? []) {
      const g = groups.get(p.cluster_id) ?? []
      g.push(p)
      groups.set(p.cluster_id, g)
    }
    return groups
  }, [map.data])
  const labels = useMemo(() => {
    const pts = map.data ?? []
    if (!pts.length) return []
    const xs = pts.map((p) => p.x), ys = pts.map((p) => p.y)
    const x0 = Math.min(...xs) - 2, x1 = Math.max(...xs) + 2, y0 = Math.min(...ys) - 2, y1 = Math.max(...ys) + 2
    const median = (v: number[]) => [...v].sort((a, b) => a - b)[Math.floor(v.length / 2)]
    const out = [...byCluster.entries()].map(([id, g]) => ({
      id,
      name: g[0].cluster_name,
      left: ((median(g.map((p) => p.x)) - x0) / (x1 - x0)) * 100,
      top: (1 - (median(g.map((p) => p.y)) - y0) / (y1 - y0)) * 100,
    }))
    // nudge labels that would overlap (centres of mixed groups can coincide)
    out.sort((a, b) => a.top - b.top)
    for (let i = 0; i < out.length; i++)
      for (let j = 0; j < i; j++)
        if (Math.abs(out[i].top - out[j].top) < 5 && Math.abs(out[i].left - out[j].left) < 22) out[i].top = out[j].top + 5
    return out
  }, [map.data, byCluster])
  const focusPoint = focus ? map.data?.find((p) => p.product_id === focus) : undefined
  const list = clusters.data?.clusters ?? []
  const sel = list.find((c) => c.id === selected)

  return (
    <>
      <PageHeader
        crumbs={[{ label: "Home", to: "/" }, { label: "Product map" }]}
        title="Product map"
        lede="Every product, placed so that similar formulas sit close together. Ten groups were found by clustering ingredients, Sephora highlights, price and review quality. Hover a dot for the product, click to open it."
      />
      <div className="container-page grid gap-8 py-10 lg:grid-cols-12">
        <div className="lg:col-span-8">
          <div
            className="card-glow relative aspect-square w-full rounded-xl p-2 sm:aspect-[4/3]"
            role="img"
            aria-label={`Scatter map of ${map.data?.length ?? ""} products coloured by product group${sel ? `, ${sel.name} highlighted` : ""}. Use the group list to filter, or browse groups as lists in Explore.`}
          >
            {map.isError ? (
              <ErrorState error={map.error} onRetry={() => map.refetch()} />
            ) : !map.data ? (
              <Skeleton className="size-full" />
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <ScatterChart margin={{ top: 10, right: 10, bottom: 10, left: 10 }}>
                  <XAxis type="number" dataKey="x" hide domain={["dataMin - 2", "dataMax + 2"]} />
                  <YAxis type="number" dataKey="y" hide domain={["dataMin - 2", "dataMax + 2"]} />
                  <ZAxis range={[22, 22]} />
                  <Tooltip
                    cursor={false}
                    isAnimationActive={false}
                    content={({ active, payload }) => {
                      const p = payload?.[0]?.payload as MapPoint | undefined
                      if (!active || !p) return null
                      return (
                        <div className="max-w-64 rounded-md border border-rule bg-card px-3 py-2 text-xs shadow-sm">
                          <p className="text-graphite">{p.brand}</p>
                          <p className="font-medium text-ink">{p.name}</p>
                          <p className="mt-1 flex items-center gap-1.5 text-graphite">
                            <span className="size-2 rounded-full" style={{ background: clusterColor(p.cluster_name, p.cluster_id) }} />
                            {p.cluster_name}, <span className="num">{usd(p.price_usd)}</span>
                          </p>
                        </div>
                      )
                    }}
                  />
                  {[...byCluster.entries()].map(([id, pts]) => {
                    const dim = selected != null && id !== selected
                    return (
                      <Scatter
                        key={id}
                        name={pts[0]?.cluster_name}
                        data={pts}
                        fill={dim ? MUTED : clusterColor(pts[0]?.cluster_name, id)}
                        fillOpacity={dim ? 0.7 : 0.9}
                        stroke="var(--chart-stroke)"
                        strokeWidth={0.5}
                        isAnimationActive={false}
                        cursor="pointer"
                        onClick={(d: unknown) => {
                          const pid = (d as { payload?: MapPoint; product_id?: string })?.payload?.product_id ?? (d as MapPoint).product_id
                          if (pid) navigate(`/products/${pid}`)
                        }}
                      />
                    )
                  })}
                  {/* the selected group is drawn last so it sits on top */}
                  {selected != null && byCluster.get(selected) && (
                    <Scatter
                      data={byCluster.get(selected)}
                      fill={clusterColor(sel?.name, selected)}
                      stroke="var(--chart-stroke)"
                      strokeWidth={0.5}
                      isAnimationActive={false}
                      cursor="pointer"
                      onClick={(d: unknown) => {
                        const pid = (d as { payload?: MapPoint })?.payload?.product_id ?? (d as MapPoint).product_id
                        if (pid) navigate(`/products/${pid}`)
                      }}
                    />
                  )}
                  {focusPoint && (
                    <Scatter data={[focusPoint]} fill="var(--chart-ink)" stroke="var(--chart-stroke)" strokeWidth={2} isAnimationActive={false} shape="diamond" />
                  )}
                </ScatterChart>
              </ResponsiveContainer>
            )}
            {map.data && (
              <div className="pointer-events-none absolute inset-[18px] hidden sm:block" aria-hidden>
                {labels
                  .filter((l) => selected == null || l.id === selected)
                  .map((l) => (
                    <span
                      key={l.id}
                      className="absolute -translate-x-1/2 -translate-y-1/2 rounded-full border border-rule bg-background/85 px-2 py-0.5 text-[11px] whitespace-nowrap text-ink shadow-sm"
                      style={{ left: `${l.left}%`, top: `${l.top}%` }}
                    >
                      {l.name}
                    </span>
                  ))}
              </div>
            )}
          </div>
          <p className="mt-3 text-sm text-graphite">
            Position comes from t-SNE, which keeps neighbours together but doesn’t preserve distances between far-apart groups.
            {focusPoint && (
              <>
                {" "}The black diamond is{" "}
                <Link to={`/products/${focusPoint.product_id}`} className="text-ink underline underline-offset-4">
                  {focusPoint.name}
                </Link>
                .
              </>
            )}
          </p>
        </div>

        <aside className="lg:col-span-4" aria-label="Product groups">
          <div className="flex items-baseline justify-between">
            <h2 className="text-2xl">Groups</h2>
            {selected != null && (
              <button type="button" onClick={() => select(null)} className="text-sm text-accent-ink underline underline-offset-4">
                Show all
              </button>
            )}
          </div>
          {clusters.isError ? (
            <div className="mt-4"><ErrorState error={clusters.error} onRetry={() => clusters.refetch()} /></div>
          ) : (
            <ul className="mt-4 space-y-1">
              {(list.length ? list : Array.from({ length: 10 }, () => null)).map((c, i) =>
                c ? (
                  <li key={c.id}>
                    <button
                      type="button"
                      aria-pressed={c.id === selected}
                      onClick={() => select(c.id)}
                      className={`w-full rounded-lg px-3 py-2.5 text-left transition-colors ${
                        c.id === selected ? "bg-tint" : "hover:bg-mist"
                      }`}
                    >
                      <span className="flex items-center gap-2.5">
                        <span className="size-3 shrink-0 rounded-full" style={{ background: clusterColor(c.name, c.id) }} aria-hidden />
                        <span className="flex-1 text-ink">{c.name}</span>
                        <span className="num text-xs text-graphite">{c.size}</span>
                      </span>
                      {c.id === selected && (
                        <span className="mt-2 block pl-5.5 text-sm leading-relaxed text-graphite">
                          {c.description}
                          <span className="mt-2 block text-xs">
                            Median price <span className="num text-ink">{usd(c.median_price)}</span>, average rating{" "}
                            <span className="num text-ink">{c.avg_rating.toFixed(2)}★</span>. Most common:{" "}
                            {c.top_ingredients.slice(0, 3).map((t) => t.ingredient).join(", ")}.
                          </span>
                        </span>
                      )}
                    </button>
                    {c.id === selected && (
                      <Link to={`/products?cluster=${c.id}`} className="mt-1 mb-2 block pl-8.5 text-sm text-accent-ink underline decoration-tint-edge underline-offset-4">
                        Browse these {c.size} products
                      </Link>
                    )}
                  </li>
                ) : (
                  <li key={i}><Skeleton className="my-1 h-9 w-full" /></li>
                ),
              )}
            </ul>
          )}
        </aside>
      </div>
    </>
  )
}
