import { Outlet, ScrollRestoration } from "react-router"

import { TooltipProvider } from "@/components/ui/tooltip"

import { Footer } from "./Footer"
import { IntroLoader } from "./IntroLoader"
import { ServerWaking } from "./ServerWaking"
import { Navbar } from "./Navbar"

export function Layout() {
  return (
    <TooltipProvider delayDuration={200}>
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-md focus:bg-ink focus:px-3 focus:py-2 focus:text-paper">
        Skip to content
      </a>
      <IntroLoader />
      <ServerWaking />
      <div className="flex min-h-dvh flex-col">
        <Navbar />
        <main id="main" className="flex-1">
          <Outlet />
        </main>
        <Footer />
      </div>
      <ScrollRestoration />
    </TooltipProvider>
  )
}
