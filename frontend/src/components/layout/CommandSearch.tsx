import { useEffect, useState } from "react"
import { useNavigate } from "react-router"
import { FileText, Search } from "lucide-react"

import { useProducts } from "@/api/hooks"
import {
  Command,
  CommandDialog,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from "@/components/ui/command"
import { usd } from "@/lib/format"

import { NAV_LINKS } from "./nav-links"

function useDebounced<T>(value: T, ms: number) {
  const [v, setV] = useState(value)
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms)
    return () => clearTimeout(t)
  }, [value, ms])
  return v
}

export function useCommandShortcut(open: boolean, setOpen: (o: boolean) => void) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault()
        setOpen(!open)
      }
    }
    window.addEventListener("keydown", onKey)
    return () => window.removeEventListener("keydown", onKey)
  }, [open, setOpen])
}

export function CommandSearch({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const navigate = useNavigate()
  const [q, setQ] = useState("")
  const dq = useDebounced(q.trim(), 180)
  const products = useProducts({ q: dq, limit: 8, sort: "popularity" }, dq.length >= 2)

  const go = (to: string) => {
    onOpenChange(false)
    setQ("")
    navigate(to)
  }

  return (
    <CommandDialog
      open={open}
      onOpenChange={onOpenChange}
      title="Search products"
      description="Search 1,910 skincare products by brand or name"
    >
      <Command shouldFilter={false}>
      <CommandInput placeholder="Search by brand or product name" value={q} onValueChange={setQ} />
      <CommandList>
        {dq.length >= 2 && !products.isFetching && products.data?.items.length === 0 && (
          <CommandEmpty>No products match “{dq}”. Try a brand name.</CommandEmpty>
        )}
        {dq.length >= 2 && products.data && products.data.items.length > 0 && (
          <CommandGroup heading={`Products (${products.data.total.toLocaleString()} matches)`}>
            {products.data.items.map((p) => (
              <CommandItem key={p.product_id} value={p.product_id} onSelect={() => go(`/products/${p.product_id}`)}>
                <Search className="size-4 text-stone" strokeWidth={1.5} aria-hidden />
                <span className="min-w-0 flex-1 truncate">
                  <span className="text-graphite">{p.brand}</span> {p.name}
                </span>
                <span className="num text-graphite">{usd(p.price_usd)}</span>
              </CommandItem>
            ))}
            {products.data.total > 8 && (
              <CommandItem value="__all" onSelect={() => go(`/products?q=${encodeURIComponent(dq)}`)}>
                <span className="text-accent-ink">See all {products.data.total.toLocaleString()} results</span>
              </CommandItem>
            )}
          </CommandGroup>
        )}
        {dq.length < 2 && (
          <CommandGroup heading="Pages">
            {NAV_LINKS.map((l) => (
              <CommandItem key={l.to} value={l.to} onSelect={() => go(l.to)}>
                <FileText className="size-4 text-stone" strokeWidth={1.5} aria-hidden />
                {l.label}
              </CommandItem>
            ))}
          </CommandGroup>
        )}
      </CommandList>
      </Command>
    </CommandDialog>
  )
}
