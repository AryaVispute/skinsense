import { useCallback, useSyncExternalStore } from "react"

/** Saved products (favourites) in localStorage, shared across tabs and components. */
const KEY = "skinsense:saved"
const listeners = new Set<() => void>()
let cache: string[] | null = null

function read(): string[] {
  if (cache) return cache
  try {
    const v = JSON.parse(localStorage.getItem(KEY) ?? "[]")
    cache = Array.isArray(v) ? v.filter((x) => typeof x === "string") : []
  } catch {
    cache = []
  }
  return cache
}

function write(ids: string[]) {
  cache = ids
  localStorage.setItem(KEY, JSON.stringify(ids))
  listeners.forEach((l) => l())
}

function subscribe(listener: () => void) {
  listeners.add(listener)
  const onStorage = (e: StorageEvent) => {
    if (e.key === KEY) {
      cache = null
      listener()
    }
  }
  window.addEventListener("storage", onStorage)
  return () => {
    listeners.delete(listener)
    window.removeEventListener("storage", onStorage)
  }
}

export function useSaved() {
  const ids = useSyncExternalStore(subscribe, read, () => [])
  const toggle = useCallback((id: string) => {
    const cur = read()
    write(cur.includes(id) ? cur.filter((x) => x !== id) : [id, ...cur])
  }, [])
  const isSaved = useCallback((id: string) => ids.includes(id), [ids])
  return { ids, toggle, isSaved }
}
