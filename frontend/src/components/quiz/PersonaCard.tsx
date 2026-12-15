import { useCallback, useEffect, useRef, useState, type CSSProperties, type FocusEvent, type PointerEvent } from "react"
import { useReducedMotion } from "motion/react"
import Avatar from "persona-avatars"

/* A quiz answer card whose persona "pops" when the card is hovered or keyboard-focused.
 *
 * The persona library only reacts when the avatar itself is hovered, and its motion is sized for
 * a 40 px avatar, so on a 64 px card it was hard to notice. Here the whole card drives it:
 *  - the circle scales and lifts on a spring (CSS, .persona-pop in index.css);
 *  - the library's own hover expression (raised brows, lifted face, hover smile), turned up;
 *  - the library's nod (`data-pa-pop`) and a single blink when the card is entered;
 *  - the library's eye-tracking variables (--pa-ix / --pa-iy / --pa-hx / --pa-hy) fed from the
 *    pointer over the card, without the head rotation (no tilt).
 * The avatar is drawn without its own circular clip and background, so the wrapper can clip it
 * to a circle that grows a dome on hover: the head breaks slightly out of the frame.
 * Reduced motion: none of the above, only the card's border and the selected ring change. */

const P = "pa" // the library's CSS prefix (data-pa-*, --pa-*)
const NOD_MS = 650
const SIZE = 64
const BREAK_OUT = 1.5 // px above the circle the head should reach (before the 1.2x pop)

type Props = {
  avatar: string
  /** Top of the portrait's hair at 64 px, measured from the rendered SVG (pinned portraits don't change). */
  headTop: number
  label: string
  blurb: string
  selected: boolean
  colors: string[]
  onSelect: () => void
}

export function PersonaCard({ avatar, headTop, label, blurb, selected, colors, onSelect }: Props) {
  const reduced = useReducedMotion()
  const svg = useRef<SVGSVGElement>(null)
  const nodTimer = useRef<number | undefined>(undefined)
  const [hot, setHot] = useState(false)

  useEffect(() => () => window.clearTimeout(nodTimer.current), [])

  const setGaze = useCallback((x: number, y: number) => {
    const el = svg.current
    if (!el) return
    // Same shape as the library's tracker (more horizontal than vertical travel, least upward),
    // with about twice its range so it reads at this size. Units are the avatar's 160-unit viewBox.
    el.style.setProperty(`--${P}-ix`, `${(x * 3).toFixed(2)}px`)
    el.style.setProperty(`--${P}-iy`, `${(y * (y < 0 ? 0.9 : 1.4)).toFixed(2)}px`)
    el.style.setProperty(`--${P}-hx`, `${(x * 1.6).toFixed(2)}px`)
    el.style.setProperty(`--${P}-hy`, `${(y * 1.2).toFixed(2)}px`)
    el.style.setProperty(`--${P}-rot`, "0deg")
    el.toggleAttribute(`data-${P}-tracking`, x !== 0 || y !== 0)
  }, [])

  const nod = useCallback(() => {
    const el = svg.current
    if (!el) return
    window.clearTimeout(nodTimer.current)
    el.removeAttribute(`data-${P}-pop`)
    void el.getBoundingClientRect() // restart the animation
    el.setAttribute(`data-${P}-pop`, "")
    nodTimer.current = window.setTimeout(() => el.removeAttribute(`data-${P}-pop`), NOD_MS)
  }, [])

  const enter = () => {
    if (reduced) return
    setHot(true)
    nod()
  }
  const leave = () => {
    setHot(false)
    setGaze(0, 0)
  }
  const move = (e: PointerEvent<HTMLButtonElement>) => {
    if (reduced || e.pointerType === "touch" || !svg.current) return
    const box = svg.current.getBoundingClientRect()
    const reach = 220
    const clamp = (v: number) => Math.max(-1, Math.min(1, v))
    setGaze(clamp((e.clientX - (box.left + box.width / 2)) / reach), clamp((e.clientY - (box.top + box.height * 0.42)) / reach))
  }
  const focus = (e: FocusEvent<HTMLButtonElement>) => {
    if (e.currentTarget.matches(":focus-visible")) enter() // keyboard focus only, not a click
  }

  return (
    <button
      type="button"
      role="radio"
      aria-checked={selected}
      onClick={onSelect}
      onPointerEnter={(e) => e.pointerType !== "touch" && enter()}
      onPointerLeave={leave}
      onPointerMove={move}
      onFocus={focus}
      onBlur={leave}
      className={`flex flex-col items-start rounded-xl border p-4 text-left transition-colors duration-300 ${
        selected
          ? "border-rose-400 bg-tint shadow-[0_0_0_1px_var(--color-rose-400)]"
          : "border-rule bg-card hover:border-rose-400/60 focus-visible:border-rose-400/60"
      }`}
    >
      <span
        className="persona-pop"
        data-hot={hot || undefined}
        data-on={selected || undefined}
        // Scale the portrait from its bottom edge just enough for this head to clear the circle.
        style={{ "--persona-rise": ((SIZE + BREAK_OUT) / (SIZE - headTop)).toFixed(3) } as CSSProperties}
      >
        <span className="persona-disc" aria-hidden />
        <span className="persona-figure">
          <Avatar
            ref={svg}
            avatar={avatar}
            size={64}
            shape="circle"
            colors={colors}
            motion={hot ? "always" : "hover"}
            title={`${label} skin persona`}
          />
        </span>
      </span>
      <span className="mt-4 font-semibold tracking-tight text-2xl">{label}</span>
      <span className="mt-1 text-sm text-graphite">{blurb}</span>
    </button>
  )
}
