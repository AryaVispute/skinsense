import { Link } from "react-router"

import { Button } from "@/components/ui/button"

export function NotFound({ what = "page" }: { what?: string }) {
  return (
    <section className="container-page py-24 md:py-32">
      <p className="num font-semibold tracking-tight text-7xl text-rose-500">404</p>
      <h1 className="mt-6 max-w-xl text-4xl md:text-5xl">This {what} isn't on the shelf.</h1>
      <p className="mt-4 max-w-lg text-graphite">
        The link may be out of date, or the product isn't one of the 1,910 skincare products SkinSense covers.
      </p>
      <div className="mt-8 flex flex-wrap gap-3">
        <Button asChild>
          <Link to="/products">Explore products</Link>
        </Button>
        <Button asChild variant="outline">
          <Link to="/">Go to the home page</Link>
        </Button>
      </div>
    </section>
  )
}
