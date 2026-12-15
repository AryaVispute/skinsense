import type { CSSProperties, FC, HTMLAttributes } from "react"

export interface MaskedHeadingProps extends Omit<HTMLAttributes<HTMLHeadingElement>, "style"> {
  text?: string
  tag?: "h1" | "h2" | "h3" | "p" | "div"
  mediaType?: "image" | "video"
  src?: string
  poster?: string
  fillScale?: number
  parallax?: number
  drift?: number
  hoverZoom?: number
  brightness?: number
  saturation?: number
  grayscale?: boolean
  tint?: string
  spotlight?: boolean
  spotlightRadius?: number
  outline?: boolean
  outlineColor?: string
  outlineWidth?: number
  reveal?: "rise" | "scale" | "blur" | "wipe" | "fade" | "none"
  duration?: number
  stagger?: number
  trigger?: "view" | "mount" | "hover"
  align?: "left" | "center" | "right"
  weight?: number
  tracking?: number
  lineHeight?: number
  textScale?: number
  className?: string
  style?: CSSProperties
}

declare const MaskedHeading: FC<MaskedHeadingProps>
export default MaskedHeading
