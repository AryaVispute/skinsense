import type { ReactNode } from "react"
import { RotateCw } from "lucide-react"

import { Button } from "@/components/ui/button"

export function ErrorState({
  title = "This section didn't load",
  error,
  onRetry,
}: {
  title?: string
  error?: unknown
  onRetry?: () => void
}) {
  const message =
    error instanceof Error && error.message !== "Failed to fetch"
      ? error.message
      : "The SkinSense API didn't respond. Check that the backend is running, then try again."
  return (
    <div role="alert" className="rounded-lg border border-rule p-6">
      <p className="font-medium text-ink">{title}</p>
      <p className="mt-1 text-sm text-graphite">{message}</p>
      {onRetry && (
        <Button variant="outline" size="sm" className="mt-4" onClick={onRetry}>
          <RotateCw className="size-4" strokeWidth={1.5} aria-hidden />
          Try again
        </Button>
      )}
    </div>
  )
}

export function EmptyState({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="rounded-lg border border-dashed border-rule px-6 py-12 text-center">
      <p className="font-semibold tracking-tight text-2xl text-ink">{title}</p>
      {children && <div className="mx-auto mt-2 max-w-md text-sm text-graphite">{children}</div>}
      {action && <div className="mt-5">{action}</div>}
    </div>
  )
}
