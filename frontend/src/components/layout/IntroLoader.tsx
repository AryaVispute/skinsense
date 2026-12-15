import { useEffect, useState } from "react"
import { AnimatePresence, motion } from "motion/react"

import { preloadHoloMosaic } from "@/components/holo-mosaic/load"
import { RoseMosaic } from "@/components/holo-mosaic/RoseMosaic"

const KEY = "skinsense:intro-seen"
const DURATION_MS = 1500

/** Short intro: once per session, at most 1.5 s, click or any key skips it,
 *  never shown with prefers-reduced-motion. */
export function IntroLoader() {
  const [show, setShow] = useState(() => {
    try {
      if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return false
      const first = sessionStorage.getItem(KEY) !== "1"
      if (first) preloadHoloMosaic()
      return first
    } catch {
      return false
    }
  })

  useEffect(() => {
    if (!show) return
    try {
      sessionStorage.setItem(KEY, "1")
    } catch {
      /* ignore */
    }
    const t = setTimeout(() => setShow(false), DURATION_MS)
    const skip = () => setShow(false)
    window.addEventListener("keydown", skip)
    return () => {
      clearTimeout(t)
      window.removeEventListener("keydown", skip)
    }
  }, [show])

  return (
    <AnimatePresence>
      {show && (
        <motion.div
          key="intro"
          role="status"
          aria-label="Loading SkinSense"
          data-testid="intro-loader"
          onClick={() => setShow(false)}
          className="fixed inset-0 z-[100] cursor-pointer bg-background"
          initial={{ opacity: 1 }}
          exit={{ opacity: 0, scale: 1.02 }}
          transition={{ duration: 0.45, ease: [0.2, 0.7, 0.2, 1] }}
        >
          <RoseMosaic className="absolute inset-0" tileSize={1.4} intro={false} />
          <div className="absolute inset-0 bg-[radial-gradient(38%_32%_at_50%_50%,rgba(42,13,24,0.78),rgba(42,13,24,0.25)_70%,transparent)]" aria-hidden />
          <div className="absolute inset-0 grid place-items-center">
            <motion.div
              className="text-center"
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.6, delay: 0.15 }}
            >
              <p className="text-5xl font-semibold tracking-[-0.04em] text-white drop-shadow-[0_2px_24px_rgba(42,13,24,0.6)] md:text-7xl">
                SkinSense
              </p>
              <p className="mt-3 text-sm font-medium text-white">Click anywhere to skip</p>
            </motion.div>
          </div>
        </motion.div>
      )}
    </AnimatePresence>
  )
}
