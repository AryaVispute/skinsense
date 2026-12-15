import type { ReactNode } from "react"
import { Link } from "react-router"

import {
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbLink,
  BreadcrumbList,
  BreadcrumbPage,
  BreadcrumbSeparator,
} from "@/components/ui/breadcrumb"

export interface Crumb {
  label: string
  to?: string
}

export function Crumbs({ items }: { items: Crumb[] }) {
  return (
    <Breadcrumb>
      <BreadcrumbList>
        {items.map((c, i) => (
          <span key={c.label + i} className="contents">
            {i > 0 && <BreadcrumbSeparator />}
            <BreadcrumbItem>
              {c.to ? (
                <BreadcrumbLink asChild>
                  <Link to={c.to}>{c.label}</Link>
                </BreadcrumbLink>
              ) : (
                <BreadcrumbPage className="max-w-[40ch] truncate">{c.label}</BreadcrumbPage>
              )}
            </BreadcrumbItem>
          </span>
        ))}
      </BreadcrumbList>
    </Breadcrumb>
  )
}

export function PageHeader({
  title,
  lede,
  crumbs,
  aside,
}: {
  title: ReactNode
  lede?: ReactNode
  crumbs?: Crumb[]
  aside?: ReactNode
}) {
  return (
    <header className="rose-wash border-b border-rule">
      <div className="container-page py-10 md:py-14">
        {crumbs && <Crumbs items={crumbs} />}
        <div className="mt-5 grid gap-6 md:grid-cols-12 md:items-end">
          <div className="md:col-span-8">
            <h1 className="text-4xl leading-[1.05] md:text-5xl">{title}</h1>
            {lede && <p className="mt-4 max-w-2xl text-lg leading-relaxed text-graphite">{lede}</p>}
          </div>
          {aside && <div className="md:col-span-4 md:justify-self-end">{aside}</div>}
        </div>
      </div>
    </header>
  )
}

export function Pager({ page, pages, onPage }: { page: number; pages: number; onPage: (p: number) => void }) {
  if (pages <= 1) return null
  const btn = "h-9 min-w-9 rounded-md border border-rule px-3 text-sm transition-colors hover:border-stone disabled:opacity-40 disabled:hover:border-rule"
  return (
    <nav aria-label="Pagination" className="mt-10 flex items-center justify-between gap-4">
      <button type="button" className={btn} disabled={page <= 1} onClick={() => onPage(page - 1)}>
        Previous
      </button>
      <span className="num text-sm text-graphite">
        Page {page} of {pages}
      </span>
      <button type="button" className={btn} disabled={page >= pages} onClick={() => onPage(page + 1)}>
        Next
      </button>
    </nav>
  )
}
