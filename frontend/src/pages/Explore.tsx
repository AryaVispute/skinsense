import { useEffect, useMemo, useState } from "react"
import { useSearchParams } from "react-router"
import { SlidersHorizontal, X } from "lucide-react"

import { useMeta, useProducts } from "@/api/hooks"
import { PageHeader, Pager } from "@/components/common/PageHeader"
import { EmptyState, ErrorState } from "@/components/common/States"
import { ProductCard, ProductCardSkeleton } from "@/components/product/ProductCard"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { Sheet, SheetContent, SheetHeader, SheetTitle, SheetTrigger } from "@/components/ui/sheet"
import { Slider } from "@/components/ui/slider"
import { clusterColor } from "@/lib/clusters"
import { int, usd } from "@/lib/format"

const SORTS = [
  { value: "popularity", label: "Most loved" },
  { value: "rating", label: "Best rated" },
  { value: "sentiment", label: "Best reviewed (sentiment)" },
  { value: "price", label: "Price: low to high" },
  { value: "price_desc", label: "Price: high to low" },
] as const
const PAGE_SIZE = 24
const PRICE_MAX = 425

type Sort = "popularity" | "rating" | "sentiment" | "price"

export function Explore() {
  const [params, setParams] = useSearchParams()
  const meta = useMeta()

  const q = params.get("q") ?? ""
  const category = params.get("category") ?? ""
  const brand = params.get("brand") ?? ""
  const cluster = params.get("cluster")
  const highlights = params.getAll("highlight")
  const minPrice = Number(params.get("min") ?? 0)
  const maxPrice = Number(params.get("max") ?? PRICE_MAX)
  const sortKey = params.get("sort") ?? "popularity"
  const page = Math.max(1, Number(params.get("page") ?? 1))

  const update = (changes: Record<string, string | string[] | null>, keepPage = false) => {
    // start from the live URL (see Recommend: navigations commit in a transition)
    const next = new URLSearchParams(window.location.search)
    for (const [k, v] of Object.entries(changes)) {
      next.delete(k)
      if (Array.isArray(v)) v.forEach((x) => next.append(k, x))
      else if (v != null && v !== "") next.set(k, v)
    }
    if (!keepPage) next.delete("page")
    setParams(next, { replace: !keepPage })
  }

  const [qDraft, setQDraft] = useState(q)
  const [qSeen, setQSeen] = useState(q)
  if (q !== qSeen) {
    setQSeen(q)
    setQDraft(q)
  }
  useEffect(() => {
    const t = setTimeout(() => {
      if (qDraft.trim() !== q) update({ q: qDraft.trim() || null })
    }, 300)
    return () => clearTimeout(t)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [qDraft])

  const sort: Sort = sortKey === "price_desc" ? "price" : (sortKey as Sort)
  const query = {
    q: q || null,
    category: category || null,
    brand: brand || null,
    cluster_id: cluster != null ? Number(cluster) : null,
    highlight: highlights.length ? highlights : null,
    min_price: minPrice > 0 ? minPrice : null,
    max_price: maxPrice < PRICE_MAX ? maxPrice : null,
    sort,
    order: sortKey === "price_desc" ? ("desc" as const) : null,
    page,
    limit: PAGE_SIZE,
  }
  const products = useProducts(query)

  const activeFilters = useMemo(() => {
    const out: { label: string; clear: Record<string, string | string[] | null> }[] = []
    if (q) out.push({ label: `“${q}”`, clear: { q: null } })
    if (category) out.push({ label: category, clear: { category: null } })
    if (brand) out.push({ label: brand, clear: { brand: null } })
    if (cluster != null) {
      const c = meta.data?.clusters.find((x) => x.id === Number(cluster))
      out.push({ label: c?.name ?? `Group ${cluster}`, clear: { cluster: null } })
    }
    for (const h of highlights) {
      const opt = meta.data?.highlights.find((x) => x.key === h)
      out.push({ label: opt?.label ?? h, clear: { highlight: highlights.filter((x) => x !== h) } })
    }
    if (minPrice > 0 || maxPrice < PRICE_MAX)
      out.push({ label: `${usd(minPrice)} – ${maxPrice >= PRICE_MAX ? "any" : usd(maxPrice)}`, clear: { min: null, max: null } })
    return out
  }, [q, category, brand, cluster, highlights, minPrice, maxPrice, meta.data])

  const filters = (
    <Filters
      category={category}
      brand={brand}
      cluster={cluster}
      highlights={highlights}
      minPrice={minPrice}
      maxPrice={maxPrice}
      update={update}
    />
  )

  return (
    <>
      <PageHeader
        crumbs={[{ label: "Home", to: "/" }, { label: "Explore" }]}
        title="Explore the shelf"
        lede={
          meta.data
            ? `All ${int(meta.data.n_products)} skincare products with a full ingredient list, from ${int(meta.data.stats.n_brands)} brands.`
            : "Every skincare product with a full ingredient list."
        }
      />
      <div className="container-page grid gap-10 py-10 lg:grid-cols-[16rem_1fr]">
        <aside className="hidden lg:block" aria-label="Filters">
          {filters}
        </aside>

        <section aria-label="Products">
          <div className="flex flex-wrap items-center gap-3">
            <div className="relative min-w-0 flex-1 basis-64">
              <label htmlFor="explore-q" className="sr-only">
                Search by brand or product name
              </label>
              <Input
                id="explore-q"
                value={qDraft}
                onChange={(e) => setQDraft(e.target.value)}
                placeholder="Search by brand or product name"
                className="h-10"
              />
            </div>
            <label className="flex items-center gap-2 text-sm text-graphite">
              Sort
              <select
                value={sortKey}
                onChange={(e) => update({ sort: e.target.value === "popularity" ? null : e.target.value })}
                className="h-10 rounded-md border border-input bg-card px-3 text-sm text-ink"
              >
                {SORTS.map((s) => (
                  <option key={s.value} value={s.value}>
                    {s.label}
                  </option>
                ))}
              </select>
            </label>
            <Sheet>
              <SheetTrigger asChild>
                <Button variant="outline" className="h-10 lg:hidden">
                  <SlidersHorizontal className="size-4" strokeWidth={1.5} aria-hidden />
                  Filters{activeFilters.length ? ` (${activeFilters.length})` : ""}
                </Button>
              </SheetTrigger>
              <SheetContent side="left" className="w-[min(22rem,90vw)] overflow-y-auto">
                <SheetHeader>
                  <SheetTitle className="font-semibold tracking-tight text-2xl">Filters</SheetTitle>
                </SheetHeader>
                <div className="px-4 pb-8">{filters}</div>
              </SheetContent>
            </Sheet>
          </div>

          <div className="mt-4 flex min-h-8 flex-wrap items-center gap-2" aria-live="polite">
            <span className="num text-sm text-graphite">
              {products.data ? `${int(products.data.total)} products` : "Loading products"}
            </span>
            {activeFilters.map((f) => (
              <button
                key={f.label}
                type="button"
                onClick={() => update(f.clear)}
                className="inline-flex items-center gap-1 rounded-full border border-rule px-2.5 py-0.5 text-xs text-ink hover:border-stone"
                aria-label={`Remove filter ${f.label}`}
              >
                {f.label}
                <X className="size-3" strokeWidth={1.5} aria-hidden />
              </button>
            ))}
            {activeFilters.length > 1 && (
              <button type="button" onClick={() => setParams({})} className="text-xs text-accent-ink underline underline-offset-4">
                Clear all
              </button>
            )}
          </div>

          <div className="mt-6">
            {products.isError ? (
              <ErrorState error={products.error} onRetry={() => products.refetch()} />
            ) : !products.data ? (
              <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
                {Array.from({ length: 9 }, (_, i) => (
                  <ProductCardSkeleton key={i} />
                ))}
              </div>
            ) : products.data.items.length === 0 ? (
              <EmptyState
                title="Nothing matches these filters"
                action={
                  <Button variant="outline" onClick={() => setParams({})}>
                    Clear all filters
                  </Button>
                }
              >
                Try removing a filter or searching for a brand name instead.
              </EmptyState>
            ) : (
              <div
                className={`grid gap-4 sm:grid-cols-2 xl:grid-cols-3 ${products.isPlaceholderData ? "opacity-60" : ""}`}
              >
                {products.data.items.map((p) => (
                  <ProductCard key={p.product_id} p={p} />
                ))}
              </div>
            )}
            {products.data && (
              <Pager
                page={products.data.page}
                pages={products.data.pages}
                onPage={(n) => {
                  update({ page: String(n) }, true)
                  window.scrollTo({ top: 0 })
                }}
              />
            )}
          </div>
        </section>
      </div>
    </>
  )
}

function Filters(props: {
  category: string
  brand: string
  cluster: string | null
  highlights: string[]
  minPrice: number
  maxPrice: number
  update: (c: Record<string, string | string[] | null>) => void
}) {
  const { category, brand, cluster, highlights, minPrice, maxPrice, update } = props
  const meta = useMeta()
  const [price, setPrice] = useState<[number, number]>([minPrice, maxPrice])
  const [priceSeen, setPriceSeen] = useState(`${minPrice}-${maxPrice}`)
  if (priceSeen !== `${minPrice}-${maxPrice}`) {
    setPriceSeen(`${minPrice}-${maxPrice}`)
    setPrice([minPrice, maxPrice])
  }

  if (meta.isError) return <ErrorState error={meta.error} onRetry={() => meta.refetch()} />
  if (!meta.data) return <div className="h-96 animate-pulse rounded-lg bg-mist" />
  const m = meta.data

  return (
    <div className="space-y-8 text-sm">
      <fieldset>
        <legend className="font-medium text-ink">Category</legend>
        <select
          aria-label="Category"
          value={category}
          onChange={(e) => update({ category: e.target.value || null })}
          className="mt-3 h-9 w-full rounded-md border border-input bg-card px-2 text-sm"
        >
          <option value="">All categories</option>
          {m.categories
            .filter((c) => c.count > 1)
            .map((c) => (
              <optgroup key={c.name} label={c.name}>
                <option value={c.name}>All {c.name.toLowerCase()} ({c.count})</option>
                {c.subcategories
                  .filter((s) => s.name !== c.name)
                  .map((s) => (
                    <option key={s.name} value={s.name}>
                      {s.name} ({s.count})
                    </option>
                  ))}
              </optgroup>
            ))}
        </select>
      </fieldset>

      <fieldset>
        <legend className="font-medium text-ink">Brand</legend>
        <select
          aria-label="Brand"
          value={brand}
          onChange={(e) => update({ brand: e.target.value || null })}
          className="mt-3 h-9 w-full rounded-md border border-input bg-card px-2 text-sm"
        >
          <option value="">All brands</option>
          {m.brands.map((b) => (
            <option key={b.name} value={b.name}>
              {b.name} ({b.count})
            </option>
          ))}
        </select>
      </fieldset>

      <fieldset>
        <legend className="flex w-full justify-between font-medium text-ink">
          Price
          <span className="num font-normal text-graphite">
            {usd(price[0])} – {price[1] >= PRICE_MAX ? `${usd(PRICE_MAX)}` : usd(price[1])}
          </span>
        </legend>
        <Slider
          className="mt-4"
          min={0}
          max={PRICE_MAX}
          step={5}
          value={price}
          onValueChange={(v) => setPrice([v[0], v[1]] as [number, number])}
          onValueCommit={(v) =>
            update({ min: v[0] > 0 ? String(v[0]) : null, max: v[1] < PRICE_MAX ? String(v[1]) : null })
          }
          aria-label="Price range"
        />
      </fieldset>

      <fieldset>
        <legend className="font-medium text-ink">Highlights</legend>
        <div className="mt-3 space-y-2.5">
          {m.highlights.map((h) => {
            const checked = highlights.includes(h.key)
            return (
              <label key={h.key} className="flex cursor-pointer items-center gap-2.5 text-graphite hover:text-ink">
                <Checkbox
                  checked={checked}
                  onCheckedChange={() =>
                    update({ highlight: checked ? highlights.filter((x) => x !== h.key) : [...highlights, h.key] })
                  }
                />
                <span className="flex-1">{h.label}</span>
                <span className="num text-xs text-stone">{h.count}</span>
              </label>
            )
          })}
        </div>
      </fieldset>

      <fieldset>
        <legend className="font-medium text-ink">Product group</legend>
        <div className="mt-3 space-y-1">
          {m.clusters.map((c) => {
            const on = cluster === String(c.id)
            return (
              <button
                key={c.id}
                type="button"
                aria-pressed={on}
                onClick={() => update({ cluster: on ? null : String(c.id) })}
                className={`flex w-full items-center gap-2.5 rounded-md px-2 py-1.5 text-left transition-colors ${
                  on ? "bg-tint text-ink" : "text-graphite hover:bg-mist hover:text-ink"
                }`}
              >
                <span className="size-2.5 rounded-full" style={{ background: clusterColor(c.name, c.id) }} aria-hidden />
                {c.name}
              </button>
            )
          })}
        </div>
      </fieldset>
    </div>
  )
}
