import { useCallback, useSyncExternalStore } from "react"

/** Theme = class "dark" on <html>. index.html sets it before first paint from localStorage
 *  ("skinsense:theme"), defaulting to dark; this hook reads and changes it. */
export type Theme = "dark" | "light"
const KEY = "skinsense:theme"

function current(): Theme {
  return document.documentElement.classList.contains("dark") ? "dark" : "light"
}

function subscribe(cb: () => void) {
  const obs = new MutationObserver(cb)
  obs.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] })
  return () => obs.disconnect()
}

export function setTheme(t: Theme) {
  document.documentElement.classList.toggle("dark", t === "dark")
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", t === "dark" ? "#0a0608" : "#ffffff")
  try {
    localStorage.setItem(KEY, t)
  } catch {
    /* private mode: theme still switches for this visit */
  }
}

export function useTheme() {
  const theme = useSyncExternalStore(subscribe, current, () => "dark" as Theme)
  const toggle = useCallback(() => setTheme(current() === "dark" ? "light" : "dark"), [])
  return { theme, toggle }
}
