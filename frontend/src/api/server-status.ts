import { useSyncExternalStore } from "react"

/**
 * Cold-start tracking. The API runs on free hosting that sleeps when idle, so the first
 * request after a pause can take up to a minute. If any request is still pending after
 * WAKING_AFTER_MS, the app shows a "waking up" state until a real response arrives (or the
 * queries give up). Requests are retried meanwhile (see `shouldRetry` in main.tsx).
 */
export const WAKING_AFTER_MS = 3000

let waking = false
const listeners = new Set<() => void>()

function set(next: boolean) {
  if (next === waking) return
  waking = next
  listeners.forEach((l) => l())
}

/** Called when the app stops retrying (every query gave up), so the waking state never sticks. */
export function stopWaking() {
  set(false)
}

export function useServerWaking() {
  return useSyncExternalStore(
    (cb) => {
      listeners.add(cb)
      return () => listeners.delete(cb)
    },
    () => waking,
    () => false,
  )
}

/** Gateway statuses a sleeping host returns while the service boots. */
export const isWakeStatus = (status: number) => status === 502 || status === 503 || status === 504

/** fetch wrapper used by the API client: times each request and tracks wake-up. */
export async function trackedFetch(input: Request): Promise<Response> {
  const timer = setTimeout(() => set(true), WAKING_AFTER_MS)
  try {
    const res = await fetch(input)
    if (!isWakeStatus(res.status)) set(false) // the server answered: it's awake
    return res
  } catch (e) {
    // network error: the server may still be booting; retries keep the waking state on
    set(true)
    throw e
  } finally {
    clearTimeout(timer)
  }
}
