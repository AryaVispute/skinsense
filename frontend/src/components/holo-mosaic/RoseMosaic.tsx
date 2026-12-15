import { lazy, Suspense, useState } from "react"

import { useTheme } from "@/lib/theme"

import { loadHoloMosaic } from "./load"

/**
 * React Bits Holo Mosaic (WebGL2), recoloured to the SkinSense pinks: a dark-rose base,
 * blush metal and the "warm" spectrum, then a rose colour-blend layer pins every hue to pink.
 * Loaded lazily; without WebGL2 (or with reduced motion) it shows a static rose gradient.
 */
const HoloMosaic = lazy(loadHoloMosaic)

function canUseWebGL2() {
  try {
    return !!document.createElement("canvas").getContext("webgl2")
  } catch {
    return false
  }
}

const FALLBACK_DARK =
  "radial-gradient(120% 80% at 20% 10%, #efb5c1 0%, transparent 45%), radial-gradient(90% 70% at 85% 90%, #a8576d 0%, transparent 55%), linear-gradient(135deg, #2a0d18, #702e44 55%, #cb7087)"
const FALLBACK_LIGHT =
  "radial-gradient(120% 80% at 20% 10%, #ffffff 0%, transparent 45%), radial-gradient(90% 70% at 85% 90%, #dd92a3 0%, transparent 55%), linear-gradient(135deg, #fff1e4, #ffd6dc 50%, #edbeca)"

export function RoseMosaic({
  className = "",
  tileSize = 1,
  intro = true,
  still = false,
}: {
  className?: string
  tileSize?: number
  intro?: boolean
  /** render the static gradient only */
  still?: boolean
}) {
  const { theme } = useTheme()
  const [webgl] = useState(canUseWebGL2)
  const dark = theme === "dark"
  const reduced = typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches
  const live = webgl && !still && !reduced

  return (
    <div className={`overflow-hidden ${className || "relative"}`} data-testid="rose-mosaic" data-webgl={live ? "on" : "off"}>
      <div className="absolute inset-0" style={{ background: dark ? FALLBACK_DARK : FALLBACK_LIGHT }} aria-hidden />
      {live && (
        <Suspense fallback={null}>
          <HoloMosaic
            className="absolute inset-0"
            color={dark ? "#1a0810" : "#fff1e4"}
            metalColor={dark ? "#ffd6dc" : "#edbeca"}
            spectrum="warm"
            saturation={0.35}
            intensity={dark ? 1.2 : 1}
            tileSize={tileSize}
            glitter={dark ? 0.7 : 0.15}
            sheen={0.9}
            intro={intro}
            lightMode={!dark}
            aria-hidden
          />
        </Suspense>
      )}
      {/* pin every hue to rose while keeping the mosaic's light and shadow */}
      <div
        className="pointer-events-none absolute inset-0"
        style={{ background: "#cb7087", mixBlendMode: "color", opacity: dark ? 0.85 : 0.6 }}
        aria-hidden
      />
    </div>
  )
}
