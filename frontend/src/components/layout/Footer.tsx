import { Link } from "react-router"

import { useHealth } from "@/api/hooks"

import { Logo } from "./Logo"
import { NAV_LINKS } from "./nav-links"

const GITHUB_URL = import.meta.env.VITE_GITHUB_URL
const KAGGLE_URL = "https://www.kaggle.com/datasets/nadyinky/sephora-products-and-skincare-reviews"

export function Footer() {
  const health = useHealth()
  const built = health.data?.artifacts_built_at
  return (
    <footer className="mt-24 border-t border-rule">
      <div className="container-page grid gap-10 py-12 md:grid-cols-12">
        <div className="md:col-span-5">
          <Logo />
          <p className="mt-4 max-w-sm text-sm leading-relaxed text-graphite">
            A portfolio project that recommends Sephora skincare by ingredient similarity and what
            reviewers wrote. Not affiliated with Sephora.
          </p>
          <p className="mt-4 max-w-sm text-sm leading-relaxed text-graphite">
            Not medical advice. Patch-test new products, and see a dermatologist for skin conditions.
          </p>
        </div>
        <nav aria-label="Footer" className="md:col-span-3">
          <h2 className="font-sans text-sm font-medium tracking-normal text-ink">Pages</h2>
          <ul className="mt-3 space-y-2 text-sm">
            {NAV_LINKS.map((l) => (
              <li key={l.to}>
                <Link to={l.to} className="text-graphite hover:text-ink">
                  {l.label}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
        <div className="space-y-6 text-sm md:col-span-4">
          <div>
            <h2 className="font-sans text-sm font-medium tracking-normal text-ink">Data</h2>
            <p className="mt-3 leading-relaxed text-graphite">
              Products and reviews from{" "}
              <a href={KAGGLE_URL} className="text-ink underline decoration-rule underline-offset-4 hover:decoration-ink" target="_blank" rel="noreferrer">
                Sephora Products and Skincare Reviews
              </a>{" "}
              by Nady Inky on Kaggle.
              {built && <> Models built {new Date(built).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" })}.</>}
            </p>
          </div>
          <div>
            <h2 className="font-sans text-sm font-medium tracking-normal text-ink">Source</h2>
            <p className="mt-3 text-graphite">
              {GITHUB_URL ? (
                <a href={GITHUB_URL} className="text-ink underline decoration-rule underline-offset-4 hover:decoration-ink" target="_blank" rel="noreferrer">
                  Code on GitHub
                </a>
              ) : (
                "Code on GitHub: link coming soon."
              )}
            </p>
          </div>
        </div>
      </div>
    </footer>
  )
}
