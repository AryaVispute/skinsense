import type { ReactNode } from "react"
import { Link } from "react-router"

import { useMeta } from "@/api/hooks"
import { PageHeader } from "@/components/common/PageHeader"
import { HangingFootnote } from "@/components/hanging-footnote"
import { int } from "@/lib/format"

const SECTIONS = [
  { id: "data", title: "The data" },
  { id: "similarity", title: "Ingredient similarity" },
  { id: "sentiment", title: "Review sentiment" },
  { id: "matching", title: "Find my match" },
  { id: "clusters", title: "Product groups" },
  { id: "ratings", title: "What drives ratings" },
  { id: "limits", title: "Limitations" },
]

function Note({ n, children }: { n: string; children: ReactNode }) {
  return (
    <HangingFootnote
      note={children}
      width={280}
      markerStyle={{ color: "var(--accent-ink)", fontWeight: 500 }}
      cardStyle={{ background: "var(--foreground)", color: "var(--background)", fontFamily: "var(--font-sans)" }}
    >
      {n}
    </HangingFootnote>
  )
}

export function HowItWorks() {
  const meta = useMeta()
  const s = meta.data?.stats
  return (
    <>
      <PageHeader
        crumbs={[{ label: "Home", to: "/" }, { label: "How it works" }]}
        title="How SkinSense works"
        lede="The method behind every recommendation, with the numbers measured along the way. Built as a portfolio project: Python and scikit-learn for the models, FastAPI for the API, React for this site."
      />
      <div className="container-page grid gap-12 py-12 lg:grid-cols-[13rem_1fr]">
        <nav aria-label="On this page" className="hidden lg:block">
          <ol className="sticky top-24 space-y-2 border-l border-rule text-sm">
            {SECTIONS.map((sec) => (
              <li key={sec.id}>
                <a href={`#${sec.id}`} className="-ml-px block border-l border-transparent pl-4 text-graphite hover:border-ink hover:text-ink">
                  {sec.title}
                </a>
              </li>
            ))}
          </ol>
        </nav>

        <article className="max-w-3xl space-y-20 leading-relaxed">
          <Pipeline />

          <Section id="data" title="The data">
            <p>
              Everything comes from the public{" "}
              <a className="underline decoration-rule underline-offset-4 hover:decoration-ink" href="https://www.kaggle.com/datasets/nadyinky/sephora-products-and-skincare-reviews" target="_blank" rel="noreferrer">
                Sephora Products and Skincare Reviews
              </a>{" "}
              dataset on Kaggle: about 8,500 products across every Sephora category, and about 1.1 million reviews of skincare products.
            </p>
            <p>
              Cleaning keeps 2,420 skincare products. Gift sets, minis, tools and wellness products are set aside, as are
              products without an ingredient list, which leaves{" "}
              <strong className="num font-medium">{s ? int(s.n_products) : "1,910"}</strong> products from{" "}
              <strong className="num font-medium">{s ? int(s.n_brands) : "128"}</strong> brands that SkinSense can compare. Their
              ingredient lists are split into <strong className="num font-medium">{s ? int(s.n_unique_ingredients) : "4,902"}</strong>{" "}
              distinct ingredient names, and <strong className="num font-medium">{s ? int(s.n_reviews) : "963,520"}</strong> of the reviews belong to them.
            </p>
          </Section>

          <Section id="similarity" title="Ingredient similarity">
            <p>
              Each product becomes a list of weighted ingredients using TF-IDF
              <Note n="1">
                Term frequency–inverse document frequency: an ingredient counts more when few products contain it. Water and
                glycerin are in almost everything, so they say little about a formula.
              </Note>
              , treating each full ingredient name as one token. Two products are compared with cosine similarity
              <Note n="2">The angle between the two weighted lists: 1 means the same ingredients in the same proportions, 0 means nothing in common.</Note>.
            </p>
            <p>Two adjustments make the match reflect what a product actually does:</p>
            <ul className="list-disc space-y-2 pl-5">
              <li>
                <strong className="font-medium">Position.</strong> Lists run from most to least concentrated, so positions 1–10 count in
                full and later positions count 10 / position.
              </li>
              <li>
                <strong className="font-medium">Actives.</strong> Retinoids, exfoliating acids, vitamin C, niacinamide and UV filters
                work at low doses and sit late in the list, yet define the product. They skip the position discount and count
                2.5×. 2.5 was the smallest value where a retinol serum’s five closest matches all contained a retinoid.
              </li>
            </ul>
            <PositionDiagram />
            <Results
              rows={[
                ["Top-10 matches sharing the product’s key active", "87.6%", "32.6% before the active rule"],
                ["Top-10 matches in the same sub-category", "28.9%", "11.6% for random products"],
              ]}
            />
            <p>
              Brands reuse base formulas, so results show at most two products per brand. Dupes are similar products that cost less,
              compared per millilitre when both sizes are known.
            </p>
          </Section>

          <Section id="sentiment" title="Review sentiment">
            <p>
              Star ratings are coarse, and nearly every product averages above four. The text says more, so each review’s title and
              text are scored by RoBERTa
              <Note n="3">
                A transformer language model (cardiffnlp/twitter-roberta-base-sentiment-latest) trained to label text positive,
                neutral or negative. Sentiment = P(positive) − P(negative), from −1 to +1.
              </Note>
              , a pretrained language model, on a laptop GPU.
            </p>
            <p>
              Up to 150 reviews per product were sampled (40% most helpful, 30% most recent, 30% random):{" "}
              <strong className="num font-medium">{s ? int(s.n_reviews_scored) : "203,883"}</strong> reviews in about 72 minutes.
            </p>
            <Results
              rows={[
                ["Agreement with stars, excluding 3★ reviews", "93.4%", "86.9% on all reviews"],
                ["Balanced accuracy across classes", "64.7%", "3★ reviews are mixed rather than neutral"],
                ["Product sentiment vs average stars", "r = 0.86", "same signal, finer grain"],
              ]}
            />
            <p>
              Similar-product results are re-ranked with final = similarity × (1 + 0.3 × sentiment). That raised the average
              sentiment of the top 10 from 0.53 to 0.61 while lowering similarity by under 1%; 85% of lists didn’t change.
            </p>
          </Section>

          <Section id="matching" title="Find my match">
            <p>Every product that passes your category, budget and avoid list gets a score out of 1:</p>
            <div className="grid gap-px overflow-hidden rounded-xl border border-rule bg-rule sm:grid-cols-3">
              {[
                ["50%", "Concern match", "Do its actives and Sephora highlights target your concerns? Strong actives lose points for sensitive skin."],
                ["30%", "Skin-type sentiment", "Sentiment from reviewers with your skin type, trusted more as their number grows: n / (n + 20)."],
                ["20%", "Rating", "Average stars, pulled toward the catalogue average for products with few reviews (a 50-review prior)."],
              ].map(([w, t, d]) => (
                <div key={t} className="bg-card p-5">
                  <p className="num font-semibold tracking-tight text-4xl text-accent-ink">{w}</p>
                  <p className="mt-2 font-medium text-ink">{t}</p>
                  <p className="mt-1 text-sm text-graphite">{d}</p>
                </div>
              ))}
            </div>
            <p>
              Ingredients you avoid are a hard filter: matching products are removed, never just ranked lower. Words like “fragrance”,
              “alcohol” (drying alcohols only, not fatty alcohols) or “silicones” expand to the ingredient names they cover.
            </p>
          </Section>

          <Section id="clusters" title="Product groups">
            <p>
              The <Link to="/map" className="underline decoration-rule underline-offset-4 hover:decoration-ink">product map</Link>{" "}
              groups products with K-means, using four blocks of features scaled to a fixed share of the total:
            </p>
            <WeightsBar />
            <p>
              The ingredient block is 50 components from the TF-IDF matrix (33.1% of its variance). Silhouette scores
              <Note n="4">How much closer each product is to its own group than to the next one, from −1 to 1. Around 0.07 means the groups overlap.</Note>{" "}
              were flat at 0.055–0.083 for 4 to 15 groups. Skincare formulas form a continuum rather than neat clumps, so 10 was chosen
              because the groups read clearly; names come from rules on each group’s ingredients, highlights and price.
            </p>
            <p>
              The 2D map uses t-SNE: 64% of each product’s 10 nearest neighbours on the map share its group, against 37% with PCA.
            </p>
          </Section>

          <Section id="ratings" title="What drives ratings">
            <p>
              A gradient boosting model predicts the average stars of the 1,631 products with at least 20 reviews from product facts:
              price, size, brand, category, highlights, ingredients and popularity. Sentiment is left out: it would score R² 0.74 on its
              own because it measures the same thing as the stars.
            </p>
            <Results
              rows={[
                ["Always guess the average", "MAE 0.285", "R² 0.00"],
                ["Ridge regression", "MAE 0.259", "R² 0.17"],
                ["Gradient boosting", "MAE 0.247", "R² 0.21 ± 0.08"],
              ]}
            />
            <p>
              Scores use 5-fold cross-validation grouped by product
              <Note n="5">Size variants of the same product are kept in the same fold, so the model never sees a near-copy of a test product during training.</Note>.
              Popularity and value explain most of what the model learns; ingredients explain almost nothing.{" "}
              <Link to="/insights" className="underline decoration-rule underline-offset-4 hover:decoration-ink">See the full breakdown</Link>.
            </p>
          </Section>

          <Section id="limits" title="Limitations">
            <ul className="list-disc space-y-2 pl-5">
              <li>The data is a snapshot from Kaggle; prices and formulas may have changed since.</li>
              <li>Ingredient lists don’t include concentrations, so two products with the same list can still differ in strength.</li>
              <li>A few source lists miss commas, which merges two ingredients into one name.</li>
              <li>Review sentiment reflects people who chose to write reviews, and some were incentivised.</li>
              <li>SkinSense is not medical advice. Patch-test new products and see a dermatologist for skin conditions.</li>
            </ul>
          </Section>
        </article>
      </div>
    </>
  )
}

function Section({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  return (
    <section id={id} aria-labelledby={`${id}-h`} className="scroll-mt-24 space-y-4 text-graphite [&_strong]:text-ink">
      <h2 id={`${id}-h`} className="text-3xl text-ink md:text-4xl">
        {title}
      </h2>
      {children}
    </section>
  )
}

function Results({ rows }: { rows: [string, string, string][] }) {
  return (
    <table className="w-full text-sm">
      <tbody>
        {rows.map(([label, value, note]) => (
          <tr key={label} className="border-b border-rule align-baseline first:border-t">
            <th scope="row" className="py-3 pr-4 text-left font-normal text-ink">{label}</th>
            <td className="num py-3 pr-4 text-right font-semibold tracking-tight text-xl whitespace-nowrap text-ink">{value}</td>
            <td className="hidden py-3 text-right text-graphite sm:table-cell">{note}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

function Pipeline() {
  const models = [
    ["TF-IDF + cosine", "Ingredient similarity, dupes"],
    ["RoBERTa", "Review sentiment"],
    ["K-means + t-SNE", "Product groups, map"],
    ["Gradient boosting", "What drives ratings"],
  ]
  return (
    <figure aria-label="Pipeline diagram" className="card-glow rounded-xl p-5 md:p-6">
      <figcaption className="text-sm text-graphite">From raw data to this page</figcaption>
      <div className="mt-5 grid items-center gap-3 md:grid-cols-[1fr_auto_2fr_auto_1fr]">
        <Box title="Kaggle CSVs" note="8.5k products, 1.1M reviews" />
        <Arrow />
        <div className="grid gap-2 sm:grid-cols-2">
          {models.map(([t, n]) => (
            <Box key={t} title={t} note={n} accent />
          ))}
        </div>
        <Arrow />
        <Box title="FastAPI" note="1.2 MB of artifacts, every response under 35 ms" />
      </div>
    </figure>
  )
}

function Box({ title, note, accent }: { title: string; note: string; accent?: boolean }) {
  return (
    <div className={`rounded-lg border p-3 ${accent ? "border-tint-edge bg-tint" : "border-rule"}`}>
      <p className="text-sm font-medium text-ink">{title}</p>
      <p className="mt-0.5 text-xs text-graphite">{note}</p>
    </div>
  )
}

function Arrow() {
  return (
    <svg aria-hidden className="mx-auto h-6 w-6 rotate-90 text-stone md:rotate-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
      <path d="M4 12h15M14 7l5 5-5 5" />
    </svg>
  )
}

function PositionDiagram() {
  const positions = Array.from({ length: 30 }, (_, i) => i + 1)
  const w = (p: number) => (p <= 10 ? 1 : 10 / p)
  const max = 2.5
  return (
    <figure className="card-glow rounded-xl p-5">
      <figcaption className="text-sm text-graphite">Weight by position in the list</figcaption>
      <div className="mt-4 flex h-32 items-end gap-[3px]" role="img" aria-label="Ordinary ingredients weigh 1 for positions 1 to 10, then fall to 10 divided by position. Key actives weigh 2.5 at any position.">
        {positions.map((p) => (
          <div key={p} className="flex h-full flex-1 flex-col justify-end">
            <div className={`rounded-t-sm ${p === 22 ? "bg-rose-500" : "bg-ink"}`} style={{ height: `${((p === 22 ? 2.5 : w(p)) / max) * 100}%` }} />
          </div>
        ))}
      </div>
      <div className="mt-2 flex justify-between text-xs text-graphite">
        <span>position 1</span>
        <span>10</span>
        <span>30</span>
      </div>
      <p className="mt-3 flex items-center gap-2 text-xs text-graphite">
        <span className="size-2.5 rounded-sm bg-ink" aria-hidden /> ordinary ingredient
        <span className="ml-3 size-2.5 rounded-sm bg-rose-500" aria-hidden /> a key active at position 22 still weighs 2.5
      </p>
    </figure>
  )
}

function WeightsBar() {
  const blocks = [
    ["Ingredients", 60, "bg-rose-700"],
    ["Highlights", 25, "bg-rose-500"],
    ["Price", 10, "bg-rose-300"],
    ["Quality", 5, "bg-stone"],
  ] as const
  return (
    <figure>
      <div className="flex h-8 overflow-hidden rounded-md" role="img" aria-label="Feature weights: ingredients 60%, highlights 25%, price 10%, quality 5%">
        {blocks.map(([, pctv, cls]) => (
          <div key={pctv + cls} className={`${cls} border-r-2 border-background last:border-r-0`} style={{ width: `${pctv}%` }} />
        ))}
      </div>
      <figcaption className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-sm">
        {blocks.map(([label, pctv, cls]) => (
          <span key={label} className="flex items-center gap-2 text-graphite">
            <span className={`size-2.5 rounded-sm ${cls}`} aria-hidden />
            {label} <span className="num text-ink">{pctv}%</span>
          </span>
        ))}
      </figcaption>
      <p className="mt-2 text-sm">More weight on quality created a “bad products” group; equal weights matched sub-categories slightly better but lost the price tiers.</p>
    </figure>
  )
}
