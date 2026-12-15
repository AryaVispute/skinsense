import { useState, type ReactNode } from "react"
import { Link, useSearchParams } from "react-router"
import { useQuery } from "@tanstack/react-query"
import { AlertTriangle, Check, Link2, Pencil } from "lucide-react"
import { AnimatePresence, motion, useReducedMotion } from "motion/react"
import Avatar from "persona-avatars"

import { api, unwrap, type ConcernKey, type RecommendRequest, type SkinType } from "@/api/client"
import { useMeta } from "@/api/hooks"
import { PageHeader } from "@/components/common/PageHeader"
import { EmptyState, ErrorState } from "@/components/common/States"
import { Chip, ProductCard, ProductCardSkeleton } from "@/components/product/ProductCard"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Slider } from "@/components/ui/slider"
import { int, usd } from "@/lib/format"

/* Skin-type personas. "Sensitive" isn't a skin type in the review data, so it ranks
   by overall review sentiment and adds the sensitivity concern instead. */
type Persona = "dry" | "oily" | "combination" | "normal" | "sensitive"
const PERSONAS: { key: Persona; label: string; blurb: string; avatar: string }[] = [
  { key: "dry", label: "Dry", blurb: "Feels tight, can flake, rarely shiny", avatar: "executive/ingrid" },
  { key: "oily", label: "Oily", blurb: "Shiny by midday, visible pores", avatar: "executive/kwame" },
  { key: "combination", label: "Combination", blurb: "Oily T-zone, drier cheeks", avatar: "executive/priya" },
  { key: "normal", label: "Normal", blurb: "Mostly balanced, few reactions", avatar: "executive/kenji" },
  { key: "sensitive", label: "Sensitive", blurb: "Reacts easily: redness, stinging", avatar: "executive/amara" },
]
const AVATAR_COLORS = ["#ffeff4", "#fbcfd8", "#cb7087", "#8c4258", "#fff1e4"]

const STEPS = ["Skin type", "Concerns", "Category & budget", "Avoid", "Results"] as const
const PRICE_MAX = 425

interface Answers {
  skin: Persona | null
  concerns: ConcernKey[]
  category: string | null
  max: number | null
  avoid: string[]
}

function readAnswers(p: URLSearchParams): Answers {
  const list = (k: string) => (p.get(k) ?? "").split(",").map((s) => s.trim()).filter(Boolean)
  const skin = p.get("skin") as Persona | null
  const max = p.get("max")
  return {
    skin: skin && PERSONAS.some((x) => x.key === skin) ? skin : null,
    concerns: list("concerns") as ConcernKey[],
    category: p.get("category"),
    max: max && Number(max) > 0 ? Number(max) : null,
    avoid: list("avoid"),
  }
}

function toRequest(a: Answers): RecommendRequest {
  const concerns = new Set(a.concerns)
  if (a.skin === "sensitive") concerns.add("sensitivity")
  return {
    skin_type: a.skin && a.skin !== "sensitive" ? (a.skin as SkinType) : null,
    concerns: [...concerns],
    category: a.category,
    max_price: a.max,
    avoid_ingredients: a.avoid,
    k: 12,
    max_per_brand: 2,
  }
}

export function Recommend() {
  const [params, setParams] = useSearchParams()
  const answers = readAnswers(params)
  const stepIdx = Math.min(STEPS.length - 1, Math.max(0, Number(params.get("step") ?? 0)))
  const reduce = useReducedMotion()

  const set = (changes: Partial<Answers>, step?: number) => {
    // Read the live URL, not this render's answers: router navigations commit in a
    // transition, so a quick second change (e.g. slider keys right after picking a
    // category) would otherwise start from stale answers and drop the first change.
    const live = new URLSearchParams(window.location.search)
    const a = { ...readAnswers(live), ...changes }
    const next = new URLSearchParams()
    if (a.skin) next.set("skin", a.skin)
    if (a.concerns.length) next.set("concerns", a.concerns.join(","))
    if (a.category) next.set("category", a.category)
    if (a.max) next.set("max", String(a.max))
    if (a.avoid.length) next.set("avoid", a.avoid.join(","))
    const s = step ?? Number(live.get("step") ?? 0)
    if (s) next.set("step", String(s))
    setParams(next, { replace: step === undefined })
  }
  const go = (s: number) => {
    set({}, s)
    window.scrollTo({ top: 0, behavior: reduce ? "auto" : "smooth" })
  }

  return (
    <>
      <PageHeader
        crumbs={[{ label: "Home", to: "/" }, { label: "Find my match" }]}
        title="Find my match"
        lede="Four quick questions. Your answers stay in the page link, so you can come back to them or share your results."
      />
      <div className="container-page py-10">
        <ol className="flex flex-wrap gap-x-6 gap-y-2 border-b border-rule pb-4 text-sm" aria-label="Quiz progress">
          {STEPS.map((s, i) => (
            <li key={s}>
              <button
                type="button"
                onClick={() => go(i)}
                disabled={i === 4 && !answers.skin}
                aria-current={i === stepIdx ? "step" : undefined}
                className={`flex items-center gap-2 disabled:opacity-40 ${i === stepIdx ? "text-ink" : "text-graphite hover:text-ink"}`}
              >
                <span
                  className={`num grid size-6 place-items-center rounded-full border text-xs ${
                    i === stepIdx ? "border-primary bg-primary text-primary-foreground" : i < stepIdx ? "border-tint-edge bg-tint text-ink" : "border-rule"
                  }`}
                >
                  {i < stepIdx ? <Check className="size-3.5" strokeWidth={2} aria-hidden /> : i + 1}
                </span>
                {s}
              </button>
            </li>
          ))}
        </ol>

        <AnimatePresence mode="wait" initial={false}>
          <motion.div
            key={stepIdx}
            initial={reduce ? false : { opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={reduce ? undefined : { opacity: 0, y: -8 }}
            transition={{ duration: 0.2 }}
            className="pt-10"
          >
            {stepIdx === 0 && <SkinStep answers={answers} set={set} next={() => go(1)} />}
            {stepIdx === 1 && <ConcernStep answers={answers} set={set} back={() => go(0)} next={() => go(2)} />}
            {stepIdx === 2 && <BudgetStep answers={answers} set={set} back={() => go(1)} next={() => go(3)} />}
            {stepIdx === 3 && <AvoidStep answers={answers} set={set} back={() => go(2)} next={() => go(4)} />}
            {stepIdx === 4 && <Results answers={answers} edit={go} />}
          </motion.div>
        </AnimatePresence>
      </div>
    </>
  )
}

type StepProps = { answers: Answers; set: (c: Partial<Answers>) => void; back?: () => void; next?: () => void }

function StepShell({ title, hint, children, back, next, nextLabel = "Continue", nextDisabled }: {
  title: string; hint?: string; children: ReactNode; back?: () => void; next?: () => void; nextLabel?: string; nextDisabled?: boolean
}) {
  return (
    <section aria-labelledby="step-title">
      <h2 id="step-title" className="text-3xl md:text-4xl">{title}</h2>
      {hint && <p className="mt-2 max-w-2xl text-graphite">{hint}</p>}
      <div className="mt-8">{children}</div>
      <div className="mt-10 flex gap-3">
        {back && <Button variant="outline" size="lg" onClick={back}>Back</Button>}
        {next && <Button size="lg" onClick={next} disabled={nextDisabled}>{nextLabel}</Button>}
      </div>
    </section>
  )
}

function SkinStep({ answers, set, next }: StepProps) {
  return (
    <StepShell
      title="What’s your skin like?"
      hint="Pick the closest match. We use it to weigh reviews from people with the same skin type."
      next={next}
      nextDisabled={!answers.skin}
    >
      <div role="radiogroup" aria-label="Skin type" className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        {PERSONAS.map((p) => {
          const on = answers.skin === p.key
          return (
            <button
              key={p.key}
              type="button"
              role="radio"
              aria-checked={on}
              onClick={() => set({ skin: p.key })}
              className={`flex flex-col items-start rounded-xl border p-4 text-left transition-colors ${
                on ? "border-rose-400 bg-tint shadow-[0_0_0_1px_var(--color-rose-400)]" : "border-rule bg-card hover:border-tint-edge"
              }`}
            >
              <Avatar avatar={p.avatar} size={64} shape="circle" colors={AVATAR_COLORS} motion="hover" title={`${p.label} skin persona`} />
              <span className="mt-4 font-semibold tracking-tight text-2xl">{p.label}</span>
              <span className="mt-1 text-sm text-graphite">{p.blurb}</span>
            </button>
          )
        })}
      </div>
    </StepShell>
  )
}

function ConcernStep({ answers, set, back, next }: StepProps) {
  const meta = useMeta()
  const options = meta.data?.concerns.filter((c) => !(answers.skin === "sensitive" && c.key === "sensitivity")) ?? []
  const toggle = (k: ConcernKey) =>
    set({ concerns: answers.concerns.includes(k) ? answers.concerns.filter((x) => x !== k) : [...answers.concerns, k] })
  return (
    <StepShell
      title="What would you like to work on?"
      hint="Choose any that apply, or none. Products whose actives target these concerns rank higher."
      back={back}
      next={next}
      nextLabel={answers.concerns.length ? "Continue" : "Skip"}
    >
      {meta.isError ? (
        <ErrorState error={meta.error} onRetry={() => meta.refetch()} />
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {options.map((c) => {
            const on = answers.concerns.includes(c.key as ConcernKey)
            return (
              <button
                key={c.key}
                type="button"
                aria-pressed={on}
                onClick={() => toggle(c.key as ConcernKey)}
                className={`flex items-start gap-3 rounded-xl border p-4 text-left transition-colors ${
                  on ? "border-rose-400 bg-tint shadow-[0_0_0_1px_var(--color-rose-400)]" : "border-rule bg-card hover:border-tint-edge"
                }`}
              >
                <span className={`mt-0.5 grid size-5 shrink-0 place-items-center rounded border ${on ? "border-primary bg-primary text-primary-foreground" : "border-stone"}`} aria-hidden>
                  {on && <Check className="size-3.5" strokeWidth={2.5} />}
                </span>
                <span>
                  <span className="block text-lg capitalize text-ink">{c.label}</span>
                  <span className="text-sm text-graphite">{c.description}</span>
                </span>
              </button>
            )
          })}
        </div>
      )}
    </StepShell>
  )
}

function BudgetStep({ answers, set, back, next }: StepProps) {
  const meta = useMeta()
  const [price, setPrice] = useState(answers.max ?? PRICE_MAX)
  const cats = meta.data?.categories.filter((c) => c.count > 10) ?? []
  return (
    <StepShell title="What are you shopping for?" back={back} next={next}>
      <fieldset>
        <legend className="font-medium text-ink">Category</legend>
        <div className="mt-3 flex flex-wrap gap-2">
          {[{ name: null as string | null, count: 0 }, ...cats].map((c) => {
            const on = answers.category === c.name
            return (
              <button
                key={c.name ?? "any"}
                type="button"
                aria-pressed={on}
                onClick={() => set({ category: c.name })}
                className={`rounded-full border px-4 py-2 text-sm transition-colors ${on ? "border-primary bg-primary text-primary-foreground" : "border-rule hover:border-stone"}`}
              >
                {c.name ?? "Anything"}
              </button>
            )
          })}
        </div>
      </fieldset>
      <fieldset className="mt-10 max-w-xl">
        <legend className="flex w-full items-baseline justify-between font-medium text-ink">
          Budget per product
          <span className="num font-semibold tracking-tight text-3xl">{price >= PRICE_MAX ? "No limit" : `up to ${usd(price)}`}</span>
        </legend>
        <Slider
          className="mt-5"
          min={10}
          max={PRICE_MAX}
          step={5}
          value={[price]}
          onValueChange={(v) => setPrice(v[0])}
          onValueCommit={(v) => set({ max: v[0] >= PRICE_MAX ? null : v[0] })}
          aria-label="Maximum price"
        />
        <div className="mt-2 flex justify-between text-xs text-graphite">
          <span>$10</span>
          <span>No limit</span>
        </div>
      </fieldset>
    </StepShell>
  )
}

function AvoidStep({ answers, set, back, next }: StepProps) {
  const meta = useMeta()
  const [draft, setDraft] = useState("")
  const groups = meta.data?.avoid_groups ?? []
  const toggle = (k: string) => set({ avoid: answers.avoid.includes(k) ? answers.avoid.filter((x) => x !== k) : [...answers.avoid, k] })
  const custom = answers.avoid.filter((a) => !groups.some((g) => g.key === a))
  const addCustom = () => {
    const terms = draft.split(",").map((s) => s.trim().toLowerCase()).filter(Boolean).filter((t) => !answers.avoid.includes(t))
    if (terms.length) set({ avoid: [...answers.avoid, ...terms] })
    setDraft("")
  }
  return (
    <StepShell
      title="Anything you avoid?"
      hint="Products containing these are removed from your results entirely, not just ranked lower."
      back={back}
      next={next}
      nextLabel="See my matches"
    >
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {groups.map((g) => {
          const on = answers.avoid.includes(g.key)
          return (
            <button
              key={g.key}
              type="button"
              aria-pressed={on}
              onClick={() => toggle(g.key)}
              className={`rounded-xl border p-4 text-left transition-colors ${on ? "border-rose-400 bg-tint shadow-[0_0_0_1px_var(--color-rose-400)]" : "border-rule bg-card hover:border-tint-edge"}`}
            >
              <span className="block capitalize text-ink">{g.label}</span>
              <span className="mt-1 block text-xs leading-relaxed text-graphite">{g.description}</span>
            </button>
          )
        })}
      </div>
      <div className="mt-8 max-w-xl">
        <label htmlFor="avoid-custom" className="font-medium text-ink">
          Specific ingredients
        </label>
        <div className="mt-2 flex gap-2">
          <Input
            id="avoid-custom"
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && (e.preventDefault(), addCustom())}
            placeholder="e.g. coconut oil, lanolin"
          />
          <Button variant="outline" onClick={addCustom}>Add</Button>
        </div>
        {custom.length > 0 && (
          <ul className="mt-3 flex flex-wrap gap-2">
            {custom.map((c) => (
              <li key={c}>
                <button type="button" onClick={() => toggle(c)} className="rounded-full border border-rule px-3 py-1 text-sm hover:border-stone" aria-label={`Remove ${c}`}>
                  {c} ×
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </StepShell>
  )
}

function Results({ answers, edit }: { answers: Answers; edit: (step: number) => void }) {
  const req = toRequest(answers)
  const [copied, setCopied] = useState(false)
  const result = useQuery({
    queryKey: ["recommend", req],
    queryFn: async () => unwrap(await api.POST("/recommend", { body: req })),
    enabled: !!answers.skin,
    staleTime: Infinity,
  })

  if (!answers.skin)
    return (
      <EmptyState title="Start with your skin type" action={<Button onClick={() => edit(0)}>Answer the first question</Button>}>
        Your results need at least a skin type.
      </EmptyState>
    )

  const persona = PERSONAS.find((p) => p.key === answers.skin)!
  const summary = [
    `${persona.label} skin`,
    req.concerns?.length ? req.concerns.map((c) => c.replace("_", " ")).join(", ") : "no specific concerns",
    answers.category ?? "any category",
    answers.max ? `up to ${usd(answers.max)}` : "any price",
    ...(answers.avoid.length ? [`avoiding ${answers.avoid.join(", ")}`] : []),
  ]

  return (
    <section aria-labelledby="results-title">
      <div className="flex flex-wrap items-start justify-between gap-6">
        <div className="flex items-start gap-4">
          <Avatar avatar={persona.avatar} size={56} shape="circle" colors={AVATAR_COLORS} motion="off" title={`${persona.label} skin persona`} />
          <div>
            <h2 id="results-title" className="text-3xl md:text-4xl">Your matches</h2>
            <p className="mt-2 max-w-2xl text-graphite">{summary.join(", ")}</p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" onClick={() => edit(0)}>
            <Pencil className="size-4" strokeWidth={1.5} aria-hidden /> Edit answers
          </Button>
          <Button
            variant="outline"
            onClick={() => {
              navigator.clipboard?.writeText(window.location.href).then(() => {
                setCopied(true)
                setTimeout(() => setCopied(false), 2000)
              })
            }}
          >
            <Link2 className="size-4" strokeWidth={1.5} aria-hidden /> {copied ? "Link copied" : "Copy link"}
          </Button>
        </div>
      </div>

      {result.isError ? (
        <div className="mt-8"><ErrorState error={result.error} onRetry={() => result.refetch()} /></div>
      ) : !result.data ? (
        <div className="mt-8 grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {Array.from({ length: 6 }, (_, i) => <ProductCardSkeleton key={i} />)}
        </div>
      ) : (
        <>
          <div className="mt-6 rounded-xl border border-rule bg-mist/50 p-4 text-sm text-graphite">
            Ranked from <span className="num text-ink">{int(result.data.n_candidates)}</span> products that fit your filters
            {result.data.n_excluded_by_avoid > 0 && (
              <>; <span className="num text-ink">{int(result.data.n_excluded_by_avoid)}</span> removed for containing what you avoid</>
            )}
            . Score = {Object.entries(result.data.weights).map(([k, w]) => `${Math.round(w * 100)}% ${k.replace("_", " ")}`).join(" + ")}.
            {result.data.avoid.length > 0 && (
              <ul className="mt-2 space-y-1">
                {result.data.avoid.map((a) => (
                  <li key={a.term}>
                    “{a.term}” read as {a.interpreted_as} ({a.n_ingredients_matched} ingredient names, e.g. {a.examples.slice(0, 3).join(", ")}).
                  </li>
                ))}
              </ul>
            )}
          </div>
          {result.data.results.length === 0 ? (
            <div className="mt-8">
              <EmptyState title="No products fit every answer" action={<Button variant="outline" onClick={() => edit(2)}>Loosen category or budget</Button>}>
                Try a higher budget, any category, or fewer ingredients to avoid.
              </EmptyState>
            </div>
          ) : (
            <ol className="mt-8 grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
              {result.data.results.map((r, i) => (
                <li key={r.product_id}>
                  <ProductCard
                    p={r}
                    footer={
                      <div>
                        <div className="flex items-baseline justify-between">
                          <p className="text-sm font-medium text-ink">Why this</p>
                          <span className="num text-xs text-graphite">#{i + 1}, score {Math.round(r.score * 100)}</span>
                        </div>
                        <ul className="mt-2 space-y-1.5 text-sm text-graphite">
                          {r.reasons.map((reason) => (
                            <li key={reason} className="flex gap-2">
                              <Check className="mt-0.5 size-3.5 shrink-0 text-accent-ink" strokeWidth={2} aria-hidden />
                              <span>{reason}</span>
                            </li>
                          ))}
                          {r.warnings.map((w) => (
                            <li key={w} className="flex gap-2 text-warn-ink">
                              <AlertTriangle className="mt-0.5 size-3.5 shrink-0" strokeWidth={1.5} aria-hidden />
                              <span>{w}</span>
                            </li>
                          ))}
                        </ul>
                        {r.matched_concerns.length > 0 && (
                          <div className="mt-3 flex flex-wrap gap-1.5">
                            {r.matched_concerns.map((c) => <Chip key={c} tone="rose">{c.replace("_", " ")}</Chip>)}
                          </div>
                        )}
                      </div>
                    }
                  />
                </li>
              ))}
            </ol>
          )}
          <p className="mt-8 text-sm text-graphite">
            Not medical advice. Patch-test new products.{" "}
            <Link to="/how-it-works" className="text-ink underline decoration-rule underline-offset-4">How the score works</Link>
          </p>
        </>
      )}
    </section>
  )
}
