import { Link } from "react-router"

export function Logo({ className = "" }: { className?: string }) {
  return (
    <Link
      to="/"
      aria-label="SkinSense home"
      className={`text-xl font-semibold leading-none tracking-[-0.03em] text-ink ${className}`}
    >
      Skin<span className="text-gradient-rose">Sense</span>
    </Link>
  )
}
