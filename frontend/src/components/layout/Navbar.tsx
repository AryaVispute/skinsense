import { useState } from "react"
import { NavLink } from "react-router"
import { Heart, Menu, Search } from "lucide-react"

import { Button } from "@/components/ui/button"
import { Sheet, SheetContent, SheetHeader, SheetTitle, SheetTrigger } from "@/components/ui/sheet"
import { useSaved } from "@/lib/saved"

import { CommandSearch, useCommandShortcut } from "./CommandSearch"
import { Logo } from "./Logo"
import { NAV_LINKS } from "./nav-links"
import { ThemeToggle } from "./ThemeToggle"

const isMac = typeof navigator !== "undefined" && /Mac|iPhone|iPad/.test(navigator.platform)

function linkClass({ isActive }: { isActive: boolean }) {
  return [
    "relative py-1 text-sm transition-colors",
    "after:absolute after:inset-x-0 after:-bottom-[1.3rem] after:h-0.5 after:transition-colors",
    isActive ? "text-ink after:bg-rose-400" : "text-graphite hover:text-ink after:bg-transparent",
  ].join(" ")
}

export function Navbar() {
  const [searchOpen, setSearchOpen] = useState(false)
  const [menuOpen, setMenuOpen] = useState(false)
  const { ids } = useSaved()
  useCommandShortcut(searchOpen, setSearchOpen)

  return (
    <header className="sticky top-0 z-40 border-b border-rule bg-background/85 backdrop-blur-sm supports-[backdrop-filter]:bg-background/75">
      <div className="container-page flex h-16 items-center gap-8">
        <Logo />
        <nav aria-label="Main" className="hidden items-center gap-6 lg:flex">
          {NAV_LINKS.map((l) => (
            <NavLink key={l.to} to={l.to} className={linkClass}>
              {l.label}
            </NavLink>
          ))}
        </nav>

        <div className="ml-auto flex items-center gap-2">
          <button
            type="button"
            onClick={() => setSearchOpen(true)}
            className="hidden h-9 items-center gap-2 rounded-md border border-rule px-3 text-sm text-graphite transition-colors hover:border-stone hover:text-ink md:flex"
          >
            <Search className="size-4" strokeWidth={1.5} aria-hidden />
            Search products
            <kbd className="ml-3 rounded border border-rule px-1.5 text-xs text-stone">{isMac ? "⌘" : "Ctrl"} K</kbd>
          </button>
          <Button variant="ghost" size="icon" className="md:hidden" aria-label="Search products" onClick={() => setSearchOpen(true)}>
            <Search className="size-5" strokeWidth={1.5} />
          </Button>
          <Button variant="ghost" size="icon" asChild>
            <NavLink to="/saved" aria-label={`Saved products (${ids.length})`} className="relative">
              <Heart className="size-5" strokeWidth={1.5} />
              {ids.length > 0 && (
                <span className="num absolute -top-0.5 -right-0.5 grid min-w-4 place-items-center rounded-full bg-ink px-1 text-[10px] leading-4 text-paper">
                  {ids.length}
                </span>
              )}
            </NavLink>
          </Button>
          <ThemeToggle />
          <Sheet open={menuOpen} onOpenChange={setMenuOpen}>
            <SheetTrigger asChild>
              <Button variant="ghost" size="icon" className="lg:hidden" aria-label="Open menu">
                <Menu className="size-5" strokeWidth={1.5} />
              </Button>
            </SheetTrigger>
            <SheetContent side="right" className="w-[min(20rem,85vw)]">
              <SheetHeader>
                <SheetTitle className="font-semibold tracking-tight text-2xl">Menu</SheetTitle>
              </SheetHeader>
              <nav aria-label="Mobile" className="flex flex-col px-4">
                {NAV_LINKS.map((l) => (
                  <NavLink
                    key={l.to}
                    to={l.to}
                    onClick={() => setMenuOpen(false)}
                    className={({ isActive }) =>
                      `border-b border-rule py-3.5 text-lg ${isActive ? "text-ink" : "text-graphite"}`
                    }
                  >
                    {l.label}
                  </NavLink>
                ))}
                <NavLink to="/saved" onClick={() => setMenuOpen(false)} className="py-3.5 text-lg text-graphite">
                  Saved products ({ids.length})
                </NavLink>
              </nav>
            </SheetContent>
          </Sheet>
        </div>
      </div>
      <CommandSearch open={searchOpen} onOpenChange={setSearchOpen} />
    </header>
  )
}
