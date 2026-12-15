import type { ReactNode } from "react"
import { Link } from "react-router"
import {
  Droplet,
  Eye,
  FlaskConical,
  Heart,
  Layers,
  type LucideIcon,
  Palette,
  Package,
  Smile,
  Sun,
  Waves,
} from "lucide-react"

import { clusterColor } from "@/lib/clusters"
import { int, usd } from "@/lib/format"
import { useSaved } from "@/lib/saved"

const CATEGORY_ICON: Record<string, LucideIcon> = {
  Moisturizers: Droplet,
  Treatments: FlaskConical,
  Cleansers: Waves,
  "Eye Care": Eye,
  Masks: Layers,
  Sunscreen: Sun,
  "Lip Balms & Treatments": Smile,
  "Self Tanners": Palette,
}

export function CategoryIcon({ category, className = "size-4" }: { category?: string | null; className?: string }) {
  const Icon = (category && CATEGORY_ICON[category]) || Package
  return <Icon className={className} strokeWidth={1.5} aria-hidden />
}

/** Fields every product-like API item shares. */
export interface CardProduct {
  product_id: string
  name: string
  brand: string
  price_usd: number
  size?: string | null
  secondary_category?: string | null
  tertiary_category?: string | null
  rating?: number | null
  review_count: number
  sentiment_score?: number | null
  cluster_id: number
  cluster_name: string
}

export function SaveButton({ id, name, className = "" }: { id: string; name: string; className?: string }) {
  const { isSaved, toggle } = useSaved()
  const saved = isSaved(id)
  return (
    <button
      type="button"
      onClick={(e) => {
        e.preventDefault()
        e.stopPropagation()
        toggle(id)
      }}
      aria-pressed={saved}
      aria-label={saved ? `Remove ${name} from saved` : `Save ${name}`}
      className={`relative z-10 grid size-9 shrink-0 place-items-center rounded-full text-graphite transition-colors hover:bg-rose-50 hover:text-rose-700 ${className}`}
    >
      <Heart className={`size-[18px] ${saved ? "fill-rose-500 text-rose-600" : ""}`} strokeWidth={1.5} />
    </button>
  )
}

/** Review sentiment, -1..1, as a bar from the midpoint: rose for positive, grey for negative. */
export function SentimentBar({ score, label = true }: { score?: number | null; label?: boolean }) {
  if (score == null) return <p className="text-xs text-graphite">Not enough reviews to score</p>
  const pos = score >= 0
  const width = Math.min(50, Math.abs(score) * 50)
  return (
    <div>
      {label && (
        <div className="flex justify-between text-xs text-graphite">
          <span>Review sentiment</span>
          <span className="num text-ink">
            {score > 0 ? "+" : ""}
            {score.toFixed(2)}
          </span>
        </div>
      )}
      <div
        className="relative mt-1.5 h-1.5 rounded-full bg-mist"
        role="img"
        aria-label={`Review sentiment ${score.toFixed(2)} on a scale from -1 to +1`}
      >
        <span className="absolute inset-y-[-2px] left-1/2 w-px bg-stone" aria-hidden />
        <span
          className={`absolute inset-y-0 rounded-full ${pos ? "bg-rose-500" : "bg-graphite"}`}
          style={pos ? { left: "50%", width: `${width}%` } : { right: "50%", width: `${width}%` }}
        />
      </div>
    </div>
  )
}

export function ClusterTag({ id, name }: { id: number; name: string }) {
  return (
    <span className="inline-flex items-center gap-1.5 text-xs text-graphite">
      <span className="size-2 rounded-full" style={{ background: clusterColor(name, id) }} aria-hidden />
      {name}
    </span>
  )
}

export function Rating({ rating, count }: { rating?: number | null; count: number }) {
  if (rating == null) return <span className="text-sm text-graphite">No ratings yet</span>
  return (
    <span className="num text-sm text-ink">
      {rating.toFixed(1)}
      <span className="text-rose-600" aria-hidden>
        {" "}★
      </span>
      <span className="sr-only"> out of 5</span>
      <span className="text-graphite"> ({int(count)})</span>
    </span>
  )
}

export function ProductCard({ p, children, footer }: { p: CardProduct; children?: ReactNode; footer?: ReactNode }) {
  return (
    <article className="group relative flex h-full flex-col rounded-xl border border-rule bg-white p-5 transition-colors hover:border-stone">
      <div className="flex items-start justify-between gap-3">
        <span className="inline-flex items-center gap-1.5 text-xs text-graphite">
          <CategoryIcon category={p.secondary_category} className="size-3.5" />
          {p.tertiary_category ?? p.secondary_category ?? "Skincare"}
        </span>
        <SaveButton id={p.product_id} name={p.name} className="-mt-2 -mr-2" />
      </div>
      <p className="mt-2 text-sm text-ink">{p.brand}</p>
      <h3 className="mt-0.5 text-xl leading-snug">
        <Link
          to={`/products/${p.product_id}`}
          className="after:absolute after:inset-0 after:rounded-xl focus-visible:outline-none"
        >
          {p.name}
        </Link>
      </h3>
      {children && <div className="relative mt-3">{children}</div>}
      <div className="mt-auto pt-5">
        <div className="flex items-baseline justify-between gap-3">
          <span className="num font-serif text-2xl text-ink">{usd(p.price_usd)}</span>
          <Rating rating={p.rating} count={p.review_count} />
        </div>
        <div className="mt-3">
          <SentimentBar score={p.sentiment_score} />
        </div>
        <div className="mt-3 flex items-center justify-between gap-2">
          <ClusterTag id={p.cluster_id} name={p.cluster_name} />
          {p.size && <span className="truncate text-xs text-graphite">{p.size}</span>}
        </div>
        {footer && <div className="relative mt-4 border-t border-rule pt-4">{footer}</div>}
      </div>
    </article>
  )
}

export function ProductCardSkeleton() {
  return (
    <div className="flex h-[300px] flex-col gap-3 rounded-xl border border-rule p-5" aria-hidden>
      <div className="h-3 w-24 animate-pulse rounded bg-mist" />
      <div className="h-3 w-20 animate-pulse rounded bg-mist" />
      <div className="h-6 w-4/5 animate-pulse rounded bg-mist" />
      <div className="mt-auto h-7 w-16 animate-pulse rounded bg-mist" />
      <div className="h-2 w-full animate-pulse rounded bg-mist" />
    </div>
  )
}

export function Chip({ children, tone = "plain" }: { children: ReactNode; tone?: "plain" | "rose" | "warn" }) {
  const cls =
    tone === "rose"
      ? "border-rose-200 bg-rose-50 text-rose-900"
      : tone === "warn"
        ? "border-amber-300 bg-amber-50 text-amber-900"
        : "border-rule text-ink"
  return <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs ${cls}`}>{children}</span>
}
