import { Link } from "react-router"

export function Logo({ className = "" }: { className?: string }) {
  return (
    <Link
      to="/"
      aria-label="SkinSense home"
      className={`font-serif text-[1.45rem] leading-none tracking-[-0.02em] text-ink ${className}`}
    >
      Skin<span className="italic">Sense</span>
    </Link>
  )
}
