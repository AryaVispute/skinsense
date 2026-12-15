import { useState } from "react"
import { useMutation } from "@tanstack/react-query"
import { AlertTriangle } from "lucide-react"

import { api, unwrap, type AnalyzeResponse } from "@/api/client"
import { PageHeader } from "@/components/common/PageHeader"
import { EmptyState, ErrorState } from "@/components/common/States"
import { Chip, ProductCard } from "@/components/product/ProductCard"
import { Button } from "@/components/ui/button"
import { Textarea } from "@/components/ui/textarea"

/** Example lists written for this demo (typical formulas, not copied from a product). */
const EXAMPLES = [
  {
    label: "Retinol night serum",
    text: "Water, Squalane, Caprylic/Capric Triglyceride, Glycerin, Retinol, Bisabolol, Tocopherol, Sodium Hyaluronate, Ceramide NP, Panthenol, Carbomer, Sodium Hydroxide, Phenoxyethanol, Ethylhexylglycerin",
  },
  {
    label: "Vitamin C brightening serum",
    text: "Water, Ascorbic Acid, Propylene Glycol, Glycerin, Ferulic Acid, Tocopherol, Niacinamide, Sodium Hyaluronate, Citrus Aurantium Dulcis (Orange) Peel Oil, Limonene, Linalool, Fragrance, Phenoxyethanol",
  },
  {
    label: "Salicylic acid cleanser",
    text: "Water, Cocamidopropyl Betaine, Sodium Lauroyl Sarcosinate, Salicylic Acid, Niacinamide, Glycerin, Alcohol Denat., Aloe Barbadensis Leaf Juice, Allantoin, Citric Acid, Sodium Benzoate",
  },
]

export function Analyze() {
  const [text, setText] = useState("")
  const analyze = useMutation({
    mutationFn: async (ingredients: string) =>
      unwrap(await api.POST("/analyze-ingredients", { body: { ingredients, k: 6, max_per_brand: 2 } })),
  })
  const run = (t: string) => {
    if (t.trim()) analyze.mutate(t)
  }

  return (
    <>
      <PageHeader
        crumbs={[{ label: "Home", to: "/" }, { label: "Ingredient checker" }]}
        title="Ingredient checker"
        lede="Paste any ingredient list, from a product you own or one you’re considering. SkinSense picks out the key actives, flags common irritants and finds the Sephora products with the closest formula."
      />
      <div className="container-page grid gap-10 py-10 lg:grid-cols-12">
        <section className="lg:col-span-5" aria-label="Ingredient list input">
          <form
            onSubmit={(e) => {
              e.preventDefault()
              run(text)
            }}
          >
            <label htmlFor="ingredients" className="font-medium text-ink">
              Ingredient list
            </label>
            <p id="ingredients-hint" className="mt-1 text-sm text-graphite">
              Comma-separated, in the order printed on the pack.
            </p>
            <Textarea
              id="ingredients"
              aria-describedby="ingredients-hint"
              value={text}
              onChange={(e) => setText(e.target.value)}
              rows={9}
              placeholder="Water, Glycerin, Niacinamide, ..."
              className="mt-3 min-h-48 font-sans text-sm leading-relaxed"
            />
            <div className="mt-4 flex flex-wrap gap-3">
              <Button type="submit" size="lg" disabled={!text.trim() || analyze.isPending}>
                {analyze.isPending ? "Checking" : "Check ingredients"}
              </Button>
              {text && (
                <Button type="button" variant="ghost" size="lg" onClick={() => (setText(""), analyze.reset())}>
                  Clear
                </Button>
              )}
            </div>
          </form>
          <div className="mt-8">
            <p className="text-sm font-medium text-ink">Try an example</p>
            <div className="mt-3 flex flex-wrap gap-2">
              {EXAMPLES.map((ex) => (
                <button
                  key={ex.label}
                  type="button"
                  onClick={() => {
                    setText(ex.text)
                    run(ex.text)
                  }}
                  className="rounded-full border border-rule px-3.5 py-1.5 text-sm transition-colors hover:border-ink"
                >
                  {ex.label}
                </button>
              ))}
            </div>
            <p className="mt-3 text-xs text-graphite">Examples are typical formulas written for this demo, not copied from a product.</p>
          </div>
        </section>

        <section className="lg:col-span-7" aria-live="polite" aria-label="Results">
          {analyze.isError ? (
            <ErrorState error={analyze.error} onRetry={() => run(text)} />
          ) : analyze.isPending ? (
            <div className="space-y-4" aria-busy>
              <div className="h-24 animate-pulse rounded-xl bg-mist" />
              <div className="h-24 animate-pulse rounded-xl bg-mist" />
              <div className="h-64 animate-pulse rounded-xl bg-mist" />
            </div>
          ) : analyze.data ? (
            <AnalyzeResults r={analyze.data} />
          ) : (
            <EmptyState title="Results appear here">
              Paste a list on the left, or try one of the examples.
            </EmptyState>
          )}
        </section>
      </div>
    </>
  )
}

function AnalyzeResults({ r }: { r: AnalyzeResponse }) {
  return (
    <div className="space-y-10">
      <p className="text-sm text-graphite">
        Read <span className="num text-ink">{r.n_parsed}</span> ingredients
        {r.n_unknown > 0 && (
          <>
            ; <span className="num text-ink">{r.n_unknown}</span> aren’t in any Sephora list we have, so they don’t count
            towards similarity
          </>
        )}
        .
      </p>

      <div>
        <h2 className="text-2xl">Key actives</h2>
        {r.key_actives.length ? (
          <ul className="mt-4 divide-y divide-rule border-y border-rule">
            {r.key_actives.map((a) => (
              <li key={a.name} className="flex flex-wrap items-baseline justify-between gap-2 py-3">
                <span>
                  <span className="text-ink">{a.name}</span> <span className="text-sm text-graphite">({a.active_class})</span>
                </span>
                {a.targets.length > 0 && <span className="text-sm text-graphite">targets {a.targets.join(", ")}</span>}
              </li>
            ))}
          </ul>
        ) : (
          <p className="mt-2 text-graphite">No headline actives found (retinoids, acids, vitamin C, niacinamide, UV filters and so on).</p>
        )}
      </div>

      <div>
        <h2 className="text-2xl">Flagged ingredients</h2>
        {r.flagged.length ? (
          <ul className="mt-4 space-y-3">
            {r.flagged.map((f) => (
              <li key={f.name} className="flex gap-3">
                <AlertTriangle className="mt-0.5 size-4 shrink-0 text-amber-700" strokeWidth={1.5} aria-hidden />
                <span>
                  <span className="text-ink">{f.name}</span> <Chip tone="warn">{f.label}</Chip>{" "}
                  <span className="text-sm text-graphite">{f.reason}</span>
                </span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="mt-2 text-graphite">Nothing flagged: no fragrance, essential oils, drying alcohols or other common irritants.</p>
        )}
      </div>

      <div>
        <h2 className="text-2xl">Closest Sephora products</h2>
        {r.similar.length ? (
          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            {r.similar.map((m) => (
              <ProductCard
                key={m.product_id}
                p={m}
                footer={
                  <div>
                    <div className="flex justify-between text-xs text-graphite">
                      <span>Ingredient similarity</span>
                      <span className="num text-ink">{(m.similarity * 100).toFixed(0)}%</span>
                    </div>
                    <p className="mt-2 text-xs text-graphite">{m.explanation}</p>
                  </div>
                }
              />
            ))}
          </div>
        ) : (
          <p className="mt-2 text-graphite">No product shares enough of these ingredients.</p>
        )}
      </div>
    </div>
  )
}
