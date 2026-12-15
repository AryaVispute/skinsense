/**
 * Bento grid with a cursor spotlight, a border glow that spans neighbouring cards,
 * a click wave and a staggered intro. TypeScript port of MagicBento from React Bits
 * (reactbits.dev), trimmed to the effects SkinSense uses: each card brings its own
 * content. Respects prefers-reduced-motion.
 */
import {
  useLayoutEffect,
  useRef,
  useState,
  type CSSProperties,
  type ReactNode,
} from "react"
import { Link } from "react-router"

import "./MagicBento.css"

export interface MagicBentoItem {
  id: string
  content: ReactNode
  /** In-app route; the card becomes a link. */
  to?: string
  label?: string
  colSpan?: number
  rowSpan?: number
}

interface Props {
  items: MagicBentoItem[]
  columns?: number
  rowHeight?: number
  gap?: number
  radius?: number
  /** Hex or "r, g, b" */
  glowColor?: string
  enableBorderGlow?: boolean
  enableSpotlight?: boolean
  spotlightRadius?: number
  enableTilt?: boolean
  enableMagnetism?: boolean
  clickEffect?: boolean
  intro?: boolean
  disableAnimations?: boolean
  className?: string
  style?: CSSProperties
}

const LIGHT: Record<string, string | number> = {
  "--mb-surface": "var(--card)",
  "--mb-edge": "var(--border)",
  "--mb-shadow": "none",
  "--mb-ink": "var(--foreground)",
  "--mb-focus": "var(--ring)",
  "--mb-glow-alpha": 0.9,
  "--mb-spot-alpha": 0.09,
}

const MIN_CELL = 150
const MIN_PAIR = 200
const STAGGER = 80
const TILT = 6
const MAGNET = 6

const clamp = (v: number, min: number, max: number) => Math.min(max, Math.max(min, v))

function parseRgb(value?: string): number[] | null {
  if (!value) return null
  const text = value.trim()
  const hex = /^#?([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(text)
  if (hex) {
    const full = hex[1].length === 3 ? hex[1].replace(/./g, (d) => d + d) : hex[1]
    return [0, 2, 4].map((i) => parseInt(full.slice(i, i + 2), 16))
  }
  const nums = text.match(/[\d.]+/g)
  return nums && nums.length >= 3 ? nums.slice(0, 3).map((c) => clamp(Math.round(parseFloat(c)), 0, 255)) : null
}

interface CardState {
  hot: number
  rx: number; ry: number; tx: number; ty: number
  vrx: number; vry: number; vtx: number; vty: number
  press: number; vpress: number
  active: boolean
  written: Record<string, string>
}

const newState = (): CardState => ({
  hot: 0, rx: 0, ry: 0, tx: 0, ty: 0, vrx: 0, vry: 0, vtx: 0, vty: 0, press: 1, vpress: 0, active: false, written: {},
})

export function MagicBento({
  items,
  columns = 4,
  rowHeight = 200,
  gap = 12,
  radius = 12,
  glowColor,
  enableBorderGlow = true,
  enableSpotlight = true,
  spotlightRadius = 300,
  enableTilt = false,
  enableMagnetism = false,
  clickEffect = true,
  intro = true,
  disableAnimations = false,
  className = "",
  style,
}: Props) {
  const rootRef = useRef<HTMLDivElement>(null)
  const cellRefs = useRef<(HTMLDivElement | null)[]>([])
  const cardRefs = useRef<(HTMLElement | null)[]>([])
  const [cols, setCols] = useState(Math.max(1, Math.round(columns)))

  const glow = parseRgb(glowColor) ?? [0, 0, 0]
  const settings = {
    columns: Math.max(1, Math.round(columns)), gap: Math.max(0, gap), enableBorderGlow, enableSpotlight,
    spotlightRadius: Math.max(40, spotlightRadius), enableTilt, enableMagnetism, clickEffect, intro, disableAnimations,
  }
  const settingsRef = useRef(settings)
  useLayoutEffect(() => {
    settingsRef.current = settings
  })

  useLayoutEffect(() => {
    const root = rootRef.current
    if (!root) return
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches
    const motion = !settingsRef.current.disableAnimations && !reduced
    const playIntro = motion && settingsRef.current.intro
    if (playIntro) root.dataset.intro = ""
    else delete root.dataset.intro

    const pointer = { x: -1e5, y: -1e5, inside: false, down: -1 }
    const light = { x: -1e5, y: -1e5, near: 0, ready: false }
    const states: CardState[] = []
    const wave = { x: 0, y: 0, t: -1, duration: 1.1, reach: 800 }
    let rects: (DOMRect | null)[] = []
    let bounds: DOMRect | null = null
    let dirty = true
    let raf = 0
    let last = 0
    let visible = true
    let entered = !playIntro
    let settleTimer = 0
    let introTimer = 0

    const stateFor = (i: number) => (states[i] ??= newState())
    const write = (el: HTMLElement, st: CardState, name: string, value: string) => {
      if (st.written[name] === value) return
      st.written[name] = value
      el.style.setProperty(name, value)
    }
    const measure = () => {
      dirty = false
      bounds = root.getBoundingClientRect()
      rects = cellRefs.current.map((c) => (c ? c.getBoundingClientRect() : null))
    }
    const startWave = (x: number, y: number, duration: number) => {
      if (!motion || !bounds) return
      Object.assign(wave, { x, y, t: 0, duration })
      wave.reach =
        Math.max(
          Math.hypot(x - bounds.left, y - bounds.top),
          Math.hypot(x - bounds.right, y - bounds.top),
          Math.hypot(x - bounds.left, y - bounds.bottom),
          Math.hypot(x - bounds.right, y - bounds.bottom),
        ) + 140
    }

    const frame = (now: number) => {
      raf = 0
      const dt = Math.min(0.05, (now - last) / 1000 || 0)
      last = now
      if (dirty) measure()
      const s = settingsRef.current
      let busy = false

      const margin = s.spotlightRadius * 0.5
      const near =
        pointer.inside && bounds &&
        pointer.x > bounds.left - margin && pointer.x < bounds.right + margin &&
        pointer.y > bounds.top - margin && pointer.y < bounds.bottom + margin ? 1 : 0
      if (!light.ready && near) {
        light.x = pointer.x
        light.y = pointer.y
        light.ready = true
      }
      const follow = 1 - Math.exp(-dt / 0.05)
      light.x += (pointer.x - light.x) * follow
      light.y += (pointer.y - light.y) * follow
      const fade = 1 - Math.exp(-dt / (near > light.near ? 0.12 : 0.4))
      light.near += (near - light.near) * fade
      if (Math.abs(near - light.near) < 0.002) light.near = near
      else busy = true
      if (Math.abs(pointer.x - light.x) + Math.abs(pointer.y - light.y) > 0.3) busy = true

      let waveRadius = 0
      let waveAlpha = 0
      if (wave.t >= 0) {
        wave.t += dt
        const p = Math.min(1, wave.t / wave.duration)
        waveRadius = wave.reach * (1 - Math.pow(1 - p, 2.2))
        waveAlpha = Math.pow(1 - p, 1.3)
        if (p >= 1) {
          wave.t = -1
          waveAlpha = 0
        } else busy = true
      }

      cardRefs.current.forEach((card, i) => {
        const rect = rects[i]
        if (!card || !rect) return
        const st = stateFor(i)
        const lx = light.x - rect.left
        const ly = light.y - rect.top
        const px = pointer.x - rect.left
        const py = pointer.y - rect.top
        const inside = pointer.inside && entered && px >= 0 && py >= 0 && px <= rect.width && py <= rect.height
        if (inside !== st.active) {
          st.active = inside
          if (inside) card.dataset.active = ""
          else delete card.dataset.active
        }

        const hotTarget = inside && s.enableSpotlight ? 1 : 0
        st.hot += (hotTarget - st.hot) * (1 - Math.exp(-dt / (hotTarget > st.hot ? 0.14 : 0.32)))
        if (Math.abs(hotTarget - st.hot) < 0.002) st.hot = hotTarget
        else busy = true

        const u = clamp(px / Math.max(1, rect.width), 0, 1) - 0.5
        const v = clamp(py / Math.max(1, rect.height), 0, 1) - 0.5
        const tilt = inside && s.enableTilt && motion
        const magnet = inside && s.enableMagnetism && motion
        const targets = [tilt ? -v * 2 * TILT : 0, tilt ? u * 2 * TILT : 0, magnet ? u * 2 * MAGNET : 0, magnet ? v * 2 * MAGNET : 0]
        const keys = [["rx", "vrx"], ["ry", "vry"], ["tx", "vtx"], ["ty", "vty"]] as const
        const steps = Math.max(1, Math.ceil(dt / (1 / 240)))
        const h = dt / steps
        keys.forEach(([key, vel], k) => {
          for (let n = 0; n < steps; n++) {
            st[vel] += (170 * (targets[k] - st[key]) - 20 * st[vel]) * h
            st[key] += st[vel] * h
          }
          if (Math.abs(targets[k] - st[key]) < 0.002 && Math.abs(st[vel]) < 0.01) {
            st[key] = targets[k]
            st[vel] = 0
          } else busy = true
        })
        const pressTarget = pointer.down === i && s.clickEffect && motion ? 0.985 : 1
        for (let n = 0; n < steps; n++) {
          st.vpress += (420 * (pressTarget - st.press) - 28 * st.vpress) * h
          st.press += st.vpress * h
        }
        if (Math.abs(pressTarget - st.press) < 0.0002 && Math.abs(st.vpress) < 0.001) {
          st.press = pressTarget
          st.vpress = 0
        } else busy = true

        write(card, st, "--mb-x", `${lx.toFixed(1)}px`)
        write(card, st, "--mb-y", `${ly.toFixed(1)}px`)
        write(card, st, "--mb-near", (s.enableBorderGlow ? light.near : 0).toFixed(3))
        write(card, st, "--mb-hot", st.hot.toFixed(3))
        write(card, st, "--mb-rx", `${st.rx.toFixed(3)}deg`)
        write(card, st, "--mb-ry", `${st.ry.toFixed(3)}deg`)
        write(card, st, "--mb-tx", `${st.tx.toFixed(2)}px`)
        write(card, st, "--mb-ty", `${st.ty.toFixed(2)}px`)
        write(card, st, "--mb-press", st.press.toFixed(4))
        write(card, st, "--mb-wx", `${(wave.x - rect.left).toFixed(1)}px`)
        write(card, st, "--mb-wy", `${(wave.y - rect.top).toFixed(1)}px`)
        write(card, st, "--mb-wr", `${waveRadius.toFixed(1)}px`)
        write(card, st, "--mb-wa", waveAlpha.toFixed(3))
      })

      if (busy && visible) raf = requestAnimationFrame(frame)
    }

    const wake = () => {
      if (raf || !visible) return
      last = performance.now()
      raf = requestAnimationFrame(frame)
    }
    const cardIndex = (target: EventTarget | null) => {
      if (!(target instanceof Element)) return -1
      const card = target.closest(".magic-bento__card")
      return card instanceof HTMLElement ? cardRefs.current.indexOf(card) : -1
    }
    const onPointerMove = (e: PointerEvent) => {
      pointer.x = e.clientX
      pointer.y = e.clientY
      pointer.inside = true
      wake()
    }
    const onPointerOut = (e: PointerEvent) => {
      if (e.relatedTarget) return
      pointer.inside = false
      pointer.down = -1
      wake()
    }
    const onPointerDown = (e: PointerEvent) => {
      onPointerMove(e)
      pointer.down = cardIndex(e.target)
    }
    const release = () => {
      if (pointer.down < 0) return
      pointer.down = -1
      wake()
    }
    const onClick = (e: MouseEvent) => {
      const card = cardRefs.current[cardIndex(e.target)]
      if (!card || !settingsRef.current.clickEffect) return
      if (dirty) measure()
      if (e.detail === 0) {
        const r = card.getBoundingClientRect()
        startWave(r.left + r.width / 2, r.top + r.height / 2, 1.1)
      } else startWave(e.clientX, e.clientY, 1.1)
      wake()
    }
    const onScroll = () => {
      dirty = true
      wake()
    }

    const resizeObserver = new ResizeObserver(() => {
      const s = settingsRef.current
      const width = root.clientWidth
      const cell = (n: number) => (width - s.gap * (n - 1)) / n
      setCols(cell(s.columns) >= MIN_CELL ? s.columns : s.columns >= 2 && cell(2) >= MIN_PAIR ? 2 : 1)
      dirty = true
      wake()
    })
    resizeObserver.observe(root)

    const enter = () => {
      entered = true
      let order = 0
      cellRefs.current.forEach((cell) => {
        if (!cell) return
        cell.style.setProperty("--mb-delay", `${order++ * STAGGER}ms`)
        cell.dataset.state = "in"
      })
      if (dirty) measure()
      introTimer = window.setTimeout(() => {
        if (bounds) startWave(bounds.left, bounds.top, 1.7)
        wake()
      }, 260)
      settleTimer = window.setTimeout(
        () => cellRefs.current.forEach((cell) => cell?.style.setProperty("--mb-delay", "0ms")),
        order * STAGGER + 2600,
      )
      wake()
    }

    let gate: IntersectionObserver | null = null
    if (playIntro && typeof IntersectionObserver !== "undefined") {
      gate = new IntersectionObserver(
        (entries, observer) => {
          if (!entries.some((en) => en.isIntersecting)) return
          observer.disconnect()
          enter()
        },
        { threshold: 0.15 },
      )
      gate.observe(root)
    } else {
      cellRefs.current.forEach((cell) => {
        if (!cell) return
        cell.style.setProperty("--mb-delay", "0ms")
        cell.dataset.state = "in"
      })
    }

    const visibility = new IntersectionObserver((entries) => {
      visible = entries.some((en) => en.isIntersecting)
      if (visible) {
        dirty = true
        wake()
      }
    })
    visibility.observe(root)

    window.addEventListener("pointermove", onPointerMove, { passive: true })
    window.addEventListener("pointerdown", onPointerDown, { passive: true })
    window.addEventListener("pointerup", release, { passive: true })
    window.addEventListener("pointercancel", release, { passive: true })
    window.addEventListener("scroll", onScroll, { passive: true, capture: true })
    window.addEventListener("resize", onScroll, { passive: true })
    document.addEventListener("pointerout", onPointerOut)
    root.addEventListener("click", onClick)

    return () => {
      cancelAnimationFrame(raf)
      window.clearTimeout(settleTimer)
      window.clearTimeout(introTimer)
      gate?.disconnect()
      visibility.disconnect()
      resizeObserver.disconnect()
      window.removeEventListener("pointermove", onPointerMove)
      window.removeEventListener("pointerdown", onPointerDown)
      window.removeEventListener("pointerup", release)
      window.removeEventListener("pointercancel", release)
      window.removeEventListener("scroll", onScroll, { capture: true })
      window.removeEventListener("resize", onScroll)
      document.removeEventListener("pointerout", onPointerOut)
      root.removeEventListener("click", onClick)
    }
  }, [])

  const corner = Math.max(0, radius)
  const span = Math.max(1, cols)
  useLayoutEffect(() => {
    cellRefs.current.length = items.length
    cardRefs.current.length = items.length
  }, [items.length])

  return (
    <div
      ref={rootRef}
      className={`magic-bento ${className}`.trim()}
      data-intro={intro && !disableAnimations ? "" : undefined}
      style={{
        ...(LIGHT as CSSProperties),
        ...({
          "--mb-glow-rgb": glow.join(", "),
          "--mb-radius": `${corner}px`,
          "--mb-pad": `${Math.round(clamp(corner * 1.6, 16, 24))}px`,
          "--mb-spot-size": `${Math.max(40, spotlightRadius)}px`,
          "--mb-border-size": `${Math.round(Math.max(40, spotlightRadius) * 0.75)}px`,
        } as CSSProperties),
        gridTemplateColumns: `repeat(${span}, minmax(0, 1fr))`,
        gridAutoRows: span === 1 ? `minmax(${rowHeight}px, auto)` : `${rowHeight}px`,
        gap: `${Math.max(0, gap)}px`,
        ...style,
      }}
    >
      {items.map((item, i) => {
        const setCard = (el: HTMLElement | null) => {
          cardRefs.current[i] = el
        }
        const body = (
          <>
            {enableSpotlight && <span className="magic-bento__light" aria-hidden />}
            <div className="magic-bento__content">{item.content}</div>
            <span className="magic-bento__rim" aria-hidden />
            <span className="magic-bento__border" aria-hidden />
          </>
        )
        return (
          <div
            key={item.id}
            ref={(el) => {
              cellRefs.current[i] = el
            }}
            className="magic-bento__cell"
            style={{
              gridColumn: `span ${Math.min(span, Math.max(1, Math.round(item.colSpan ?? 1)))}`,
              gridRow: `span ${span === 1 ? 1 : Math.max(1, Math.round(item.rowSpan ?? 1))}`,
            }}
          >
            {item.to ? (
              <Link ref={setCard} to={item.to} aria-label={item.label} className="magic-bento__card" data-clickable="">
                {body}
              </Link>
            ) : (
              <div ref={setCard} className="magic-bento__card">
                {body}
              </div>
            )}
          </div>
        )
      })}
    </div>
  )
}
