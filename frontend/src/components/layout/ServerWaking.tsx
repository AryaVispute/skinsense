import { AnimatePresence, motion } from "motion/react"

import { useServerWaking } from "@/api/server-status"
import { RoseMosaic } from "@/components/holo-mosaic/RoseMosaic"

/** Shown while the free-tier API wakes up (a request pending > 3 s); requests retry meanwhile. */
export function ServerWaking() {
  const waking = useServerWaking()
  return (
    <AnimatePresence>
      {waking && (
        <motion.div
          key="waking"
          role="status"
          aria-live="polite"
          data-testid="server-waking"
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: 16 }}
          transition={{ duration: 0.3 }}
          className="card-glow fixed inset-x-4 bottom-4 z-[90] mx-auto flex max-w-md items-center gap-4 overflow-hidden rounded-2xl p-3 pr-5 sm:bottom-6"
        >
          <RoseMosaic className="relative size-16 shrink-0 rounded-xl" tileSize={0.6} intro={false} />
          <div className="min-w-0">
            <p className="font-medium text-ink">Waking up the server</p>
            <p className="mt-0.5 text-sm text-graphite">
              It runs on free hosting and sleeps when idle, so this takes up to a minute. Your page will load by itself.
            </p>
          </div>
        </motion.div>
      )}
    </AnimatePresence>
  )
}
