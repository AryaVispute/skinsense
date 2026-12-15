import { useMemo, useState, useSyncExternalStore } from "react"
import { Link } from "react-router"
import { motion, useReducedMotion } from "motion/react"
import { Scatter, ScatterChart, ResponsiveContainer, XAxis, YAxis, ZAxis } from "recharts"

import { useClusterMap, useClusters, useDupes, useMeta, useProduct } from "@/api/hooks"
import { ErrorState } from "@/components/common/States"
import MaskedHeading from "@/components/masked-heading/MaskedHeading"
import { RoseMosaic } from "@/components/holo-mosaic/RoseMosaic"
import { useTheme } from "@/lib/theme"
import { MARBLE_SRC } from "@/components/masked-heading/marble"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { clusterColor } from "@/lib/clusters"
import { int, usd } from "@/lib/format"

import { DataDashboard } from "./landing/DataDashboard"

/** Curated example: pure argan oil vs pure argan oil. The numbers are fetched live. */
const DUPE_EXAMPLE = "P218700"

export function Landing() {
  return (
    <>
      <Hero />
      <DataDashboard />
      <Steps />
      <ShelfPreview />
      <Closing />
    </>
  )
}

/* ------------------------------------------------------------------ hero */

function useNarrow() {
  return useSyncExternalStore(
    (cb) => {
      const mq = window.matchMedia("(max-width: 640px)")
      mq.addEventListener("change", cb)
      return () => mq.removeEventListener("change", cb)
    },
    () => window.matchMedia("(max-width: 640px)").matches,
    () => false,
  )
}

function Hero() {
  const meta = useMeta()
  const s = meta.data?.stats
  const narrow = useNarrow()
  const { theme } = useTheme()
  const dark = theme === "dark"
  return (
    <section className="rose-wash border-b border-rule">
      <div className="container-page pt-14 pb-16 md:pt-20 md:pb-24">
        {/* React Bits Masked Heading, tinted demo settings with our rose instead of #ec4899 */}
        <MaskedHeading
          tag="h1"
          text="Know what’s in it."
          mediaType="image"
          src={MARBLE_SRC}
          tint="#cb7087"
          reveal="blur"
          duration={1.4}
          stagger={0.09}
          trigger="view"
          parallax={26}
          drift={30}
          fillScale={1.25}
          brightness={dark ? 1.1 : 0.95}
          weight={700}
          tracking={-0.02}
          lineHeight={1.06}
          textScale={narrow ? 0.17 : 0.115}
          className="mx-auto max-w-6xl text-ink"
        />
        <p className="mx-auto mt-8 max-w-2xl text-center text-lg leading-relaxed text-graphite md:text-xl">
          SkinSense compares the ingredient lists of{" "}
          {s ? <span className="num font-semibold text-accent-ink">{int(s.n_products)}</span> : <InlineSkeleton w="3rem" />} Sephora
          skincare products and reads{" "}
          {s ? <span className="num font-semibold text-accent-ink">{int(s.n_reviews_scored)}</span> : <InlineSkeleton w="4rem" />} of
          their reviews, so you can find what suits your skin, or the same formula for less.
        </p>
        <div className="mt-9 flex flex-wrap justify-center gap-3">
          <Button asChild size="lg" className="h-11 rounded-full px-6 text-base shadow-[0_10px_30px_-12px_var(--glow)]">
            <Link to="/recommend">Find my match</Link>
          </Button>
          <Button asChild size="lg" variant="outline" className="h-11 rounded-full px-6 text-base">
            <Link to="/analyze">Check an ingredient list</Link>
          </Button>
        </div>
        <div className="mt-16 grid gap-5 md:mt-20 lg:grid-cols-12">
          <MosaicCard reviews={s?.n_reviews_scored} />
          <div className="lg:col-span-7">
            <DupeSpecimen />
          </div>
        </div>
      </div>
    </section>
  )
}

function MosaicCard({ reviews }: { reviews?: number }) {
  return (
    <div className="card-glow relative min-h-80 overflow-hidden rounded-2xl lg:col-span-5" data-testid="mosaic-card">
      <RoseMosaic className="absolute inset-0" />
      <div className="relative flex h-full min-h-80 flex-col justify-end bg-gradient-to-t from-rose-950/85 via-rose-950/30 to-transparent p-6 text-white">
        <p className="num text-5xl font-semibold tracking-tight md:text-6xl">{reviews ? int(reviews) : "–"}</p>
        <p className="mt-2 max-w-xs text-white/90">reviews read by a language model, so the ranking reflects what people actually wrote.</p>
        <Link
          to="/how-it-works#sentiment"
          className="mt-5 inline-flex w-fit items-center rounded-full bg-white/90 px-4 py-2 text-sm font-medium text-rose-900 transition-colors hover:bg-white"
        >
          How reviews are scored
        </Link>
      </div>
    </div>
  )
}

function DupeSpecimen() {
  const original = useProduct(DUPE_EXAMPLE)
  const dupes = useDupes(DUPE_EXAMPLE, 1)
  const reduce = useReducedMotion()
  const dupe = dupes.data?.results[0]

  if (original.isError || dupes.isError) {
    return <ErrorState title="The live example didn't load" error={original.error ?? dupes.error}
                       onRetry={() => { original.refetch(); dupes.refetch() }} />
  }
  const loading = !original.data || !dupes.data
  const o = original.data

  return (
    <figure className="card-glow rounded-xl" aria-busy={loading}>
      <figcaption className="flex items-baseline justify-between gap-4 border-b border-rule px-5 py-3.5 text-sm">
        <span className="text-ink">Same formula, different price</span>
        <span className="hidden text-graphite sm:inline">Live from the catalogue</span>
      </figcaption>

      <div className="grid grid-cols-2">
        <SpecimenSide
          label="Original"
          brand={o?.brand} name={o?.name} price={o?.price_usd} size={o?.size} perMl={o?.price_per_ml}
          href={o ? `/products/${o.product_id}` : undefined}
        />
        <SpecimenSide
          label="Cheaper match"
          brand={dupe?.brand} name={dupe?.name} price={dupe?.price_usd} size={dupe?.size} perMl={dupe?.price_per_ml}
          href={dupe ? `/products/${dupe.product_id}` : undefined}
          divider
        />
      </div>

      <div className="border-t border-rule px-5 py-5">
        {loading || !dupe ? (
          <Skeleton className="h-16 w-full" />
        ) : (
          <>
            <motion.p
              className="flex items-baseline gap-3"
              initial={reduce ? false : { opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.5, delay: 0.15, ease: [0.2, 0.7, 0.2, 1] }}
            >
              <span className="num font-semibold tracking-tight text-6xl leading-none text-accent-ink">{Math.round(dupe.savings_pct)}%</span>
              <span className="text-graphite">
                cheaper {dupe.compared_by === "price_per_ml" ? "per millilitre" : "on price"}
              </span>
            </motion.p>
            <div className="mt-5">
              <div className="flex justify-between text-sm">
                <span className="text-graphite">Ingredient similarity</span>
                <span className="num text-ink">{dupe.similarity.toFixed(2)}</span>
              </div>
              <div className="mt-2 h-1.5 rounded-full bg-mist" role="img"
                   aria-label={`Ingredient similarity ${dupe.similarity.toFixed(2)} out of 1`}>
                <motion.div
                  className="h-full rounded-full bg-gradient-to-r from-rose-600 to-rose-400"
                  initial={reduce ? false : { width: 0 }}
                  animate={{ width: `${dupe.similarity * 100}%` }}
                  transition={{ duration: 0.9, delay: 0.25, ease: [0.2, 0.7, 0.2, 1] }}
                />
              </div>
            </div>
            <p className="mt-5 text-sm text-graphite">
              Shared ingredients:{" "}
              {dupe.shared_ingredients.map((i) => (
                <span key={i} className="mr-1.5 inline-block rounded-full border border-rule px-2.5 py-0.5 text-ink">{i}</span>
              ))}
            </p>
          </>
        )}
      </div>
      <div className="border-t border-rule px-5 py-3.5 text-sm">
        <Link to={`/products/${DUPE_EXAMPLE}?tab=dupes`} className="text-accent-ink underline decoration-tint-edge underline-offset-4 hover:decoration-accent-ink">
          See every cheaper match for this oil
        </Link>
      </div>
    </figure>
  )
}

function SpecimenSide(props: {
  label: string; brand?: string; name?: string; price?: number; size?: string | null; perMl?: number | null
  href?: string; divider?: boolean
}) {
  const { label, brand, name, price, size, perMl, href, divider } = props
  return (
    <div className={`flex flex-col px-5 py-5 ${divider ? "border-l border-rule" : ""}`}>
      <span className="text-sm text-graphite">{label}</span>
      {name ? (
        <>
          <span className="mt-4 text-sm text-ink">{brand}</span>
          <Link to={href ?? "#"} className="mt-1 font-semibold tracking-tight text-xl leading-snug text-ink hover:underline hover:decoration-rule hover:underline-offset-4">
            {name}
          </Link>
          <span className="num mt-auto pt-6 font-semibold tracking-tight text-4xl text-ink">{usd(price)}</span>
          <span className="num mt-1 text-sm text-graphite">
            {size ?? "size not listed"}
            {perMl != null && <><br />{usd(perMl, 2)} per mL</>}
          </span>
        </>
      ) : (
        <div className="mt-4 space-y-2">
          <Skeleton className="h-4 w-20" />
          <Skeleton className="h-6 w-full" />
          <Skeleton className="mt-8 h-9 w-24" />
        </div>
      )}
    </div>
  )
}

function InlineSkeleton({ w }: { w: string }) {
  return <span aria-hidden className="inline-block h-4 animate-pulse rounded bg-mist align-middle" style={{ width: w }} />
}

/* ----------------------------------------------------------------- steps */

function Steps() {
  const meta = useMeta()
  const s = meta.data?.stats
  const steps = [
    {
      title: "Read the ingredient list",
      body: "Lists are ordered by concentration, so the first ten ingredients count in full and later ones count less. Actives like retinol or salicylic acid count wherever they appear, because they work at low doses.",
    },
    {
      title: "Read the reviews",
      body: `A RoBERTa language model scored ${s ? int(s.n_reviews_scored) : "200,000+"} reviews. On clear one- and five-star reviews it agrees with the stars 93% of the time, and scores are kept per skin type.`,
    },
    {
      title: "Match it to you",
      body: "Tell us your skin type, concerns, budget and what you avoid. Every suggestion lists the ingredients and review results it was picked for.",
    },
  ]
  return (
    <section aria-labelledby="steps-title" className="border-b border-rule bg-section">
      <div className="container-page py-16 md:py-20">
        <div className="grid gap-6 md:grid-cols-12">
          <h2 id="steps-title" className="text-3xl md:col-span-4 md:text-4xl">How a recommendation is made</h2>
          <p className="text-graphite md:col-span-5 md:col-start-8 md:pt-2">
            No sponsored placements and no trend lists: three steps, all on public data.{" "}
            <Link to="/how-it-works" className="text-ink underline decoration-rule underline-offset-4 hover:decoration-ink">
              Read the full method
            </Link>
          </p>
        </div>
        <ol className="mt-12 grid gap-10 md:grid-cols-3 md:gap-8">
          {steps.map((step, i) => (
            <li key={step.title} className="border-t border-ink pt-5">
              <span className="num font-semibold tracking-tight text-2xl text-accent-ink" aria-hidden>{i + 1}</span>
              <h3 className="mt-3 text-2xl">{step.title}</h3>
              <p className="mt-3 leading-relaxed text-graphite">{step.body}</p>
            </li>
          ))}
        </ol>
      </div>
    </section>
  )
}

/* ---------------------------------------------------------- shelf preview */

function ShelfPreview() {
  const map = useClusterMap()
  const clusters = useClusters()
  const [selected, setSelected] = useState<number | null>(null)
  const list = clusters.data?.clusters ?? []
  const active = selected ?? list.find((c) => c.name === "Sunscreens & SPF")?.id ?? list[0]?.id

  const [inside, outside] = useMemo(() => {
    const pts = map.data ?? []
    return [pts.filter((p) => p.cluster_id === active), pts.filter((p) => p.cluster_id !== active)]
  }, [map.data, active])
  const activeCluster = list.find((c) => c.id === active)

  return (
    <section aria-labelledby="shelf-title" className="border-b border-rule">
      <div className="container-page grid gap-10 py-16 md:py-20 lg:grid-cols-12">
        <div className="lg:col-span-4">
          <h2 id="shelf-title" className="text-3xl md:text-4xl">The whole shelf, grouped by formula</h2>
          <p className="mt-4 leading-relaxed text-graphite">
            Every product sits on one map. Products close together have similar ingredients, claims
            and price. Pick a group to see where it sits.
          </p>
          {clusters.isError ? (
            <div className="mt-6"><ErrorState error={clusters.error} onRetry={() => clusters.refetch()} /></div>
          ) : (
            <ul className="mt-6 grid grid-cols-1 gap-px sm:grid-cols-2 lg:grid-cols-1" aria-label="Product groups">
              {(list.length ? list : Array.from({ length: 10 }, () => null)).map((c, i) =>
                c ? (
                  <li key={c.id}>
                    <button
                      type="button"
                      onClick={() => setSelected(c.id)}
                      aria-pressed={c.id === active}
                      className={`flex w-full items-center gap-3 rounded-md px-2.5 py-1.5 text-left text-sm transition-colors ${
                        c.id === active ? "bg-tint text-ink" : "text-graphite hover:bg-mist hover:text-ink"
                      }`}
                    >
                      <span className="size-2.5 shrink-0 rounded-full" style={{ background: clusterColor(c.name, c.id) }} aria-hidden />
                      <span className="flex-1">{c.name}</span>
                      <span className="num text-stone">{c.size}</span>
                    </button>
                  </li>
                ) : (
                  <li key={i}><Skeleton className="my-1 h-6 w-full" /></li>
                ),
              )}
            </ul>
          )}
        </div>

        <div className="lg:col-span-7 lg:col-start-6">
          <div className="card-glow aspect-[4/3] w-full rounded-xl p-2"
               role="img"
               aria-label={activeCluster ? `Map of all products with ${activeCluster.name} highlighted` : "Map of all products"}>
            {map.isError ? (
              <ErrorState error={map.error} onRetry={() => map.refetch()} />
            ) : !map.data ? (
              <Skeleton className="size-full" />
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <ScatterChart margin={{ top: 8, right: 8, bottom: 8, left: 8 }}>
                  <XAxis type="number" dataKey="x" hide domain={["dataMin", "dataMax"]} />
                  <YAxis type="number" dataKey="y" hide domain={["dataMin", "dataMax"]} />
                  <ZAxis range={[14, 14]} />
                  <Scatter data={outside} fill="var(--chart-muted)" isAnimationActive={false} />
                  <Scatter data={inside} fill={clusterColor(activeCluster?.name, active)} stroke="var(--chart-stroke)" strokeWidth={0.6}
                           isAnimationActive={false} />
                </ScatterChart>
              </ResponsiveContainer>
            )}
          </div>
          {activeCluster && (
            <div className="mt-4 flex flex-wrap items-baseline justify-between gap-x-6 gap-y-2 text-sm">
              <p className="max-w-lg text-graphite">
                <span className="text-ink">{activeCluster.name}.</span> {activeCluster.description}
              </p>
              <Link to="/map" className="text-accent-ink underline decoration-tint-edge underline-offset-4 hover:decoration-accent-ink">
                Open the product map
              </Link>
            </div>
          )}
        </div>
      </div>
    </section>
  )
}

/* --------------------------------------------------------------- closing */

function Closing() {
  return (
    <section className="container-page py-16 md:py-20">
     <div className="grid gap-8 overflow-hidden rounded-3xl border border-tint-edge bg-[linear-gradient(120deg,#ffd6dc,#fff1e4_55%,#edbeca)] p-8 md:grid-cols-12 md:p-14 dark:bg-[linear-gradient(120deg,#3a1624,#1a0b11_55%,#4a1d2e)]">
      <h2 className="text-3xl md:col-span-6 md:text-5xl">Start with your skin, <span className="text-gradient-rose">not with a brand.</span></h2>
      <div className="md:col-span-5 md:col-start-8">
        <p className="leading-relaxed text-graphite">
          Four questions: skin type, concerns, budget and ingredients you avoid. The answers stay in the
          link, so you can share your results.
        </p>
        <Button asChild size="lg" className="mt-6 h-11 rounded-full px-6 text-base shadow-[0_10px_30px_-12px_var(--glow)]">
          <Link to="/recommend">Find my match</Link>
        </Button>
      </div>
     </div>
    </section>
  )
}
