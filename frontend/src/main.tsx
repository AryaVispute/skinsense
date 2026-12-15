import { StrictMode } from "react"
import { createRoot } from "react-dom/client"
import { MutationCache, QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { RouterProvider } from "react-router"

import "./index.css"
import { router } from "./router"
import { isTransient } from "./api/client"
import { stopWaking } from "./api/server-status"

/** Free hosting sleeps when idle: keep retrying network / gateway errors for ~1.5 minutes
 *  (the "waking up" state shows meanwhile); other server errors twice; 4xx never. */
function shouldRetry(count: number, error: unknown) {
  if (isTransient(error)) return count < 12
  const status = (error as { status?: number }).status
  return count < 2 && !(status && status >= 400 && status < 500)
}
const retryDelay = (attempt: number) => Math.min(1000 * 2 ** attempt, 8000)

const queryClient = new QueryClient({
  queryCache: new QueryCache({ onError: () => stopWaking() }),
  mutationCache: new MutationCache({ onError: () => stopWaking() }),
  defaultOptions: {
    queries: { retry: shouldRetry, retryDelay, refetchOnWindowFocus: false },
    mutations: { retry: (count, error) => isTransient(error) && count < 12, retryDelay },
  },
})

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  </StrictMode>,
)
