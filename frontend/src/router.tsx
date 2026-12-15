import { createBrowserRouter } from "react-router"

import { Layout } from "@/components/layout/Layout"
import { Landing } from "@/pages/Landing"
import { NotFound } from "@/pages/NotFound"

/* Pages other than the landing page load on demand (charts, avatars and the quiz stay out of the first bundle). */
export const router = createBrowserRouter([
  {
    element: <Layout />,
    hydrateFallbackElement: <div className="min-h-[60vh]" />,
    children: [
      { index: true, element: <Landing /> },
      { path: "products", lazy: () => import("@/pages/Explore").then((m) => ({ Component: m.Explore })) },
      { path: "products/:id", lazy: () => import("@/pages/ProductDetail").then((m) => ({ Component: m.ProductDetail })) },
      { path: "recommend", lazy: () => import("@/pages/Recommend").then((m) => ({ Component: m.Recommend })) },
      { path: "analyze", lazy: () => import("@/pages/Analyze").then((m) => ({ Component: m.Analyze })) },
      { path: "map", lazy: () => import("@/pages/ProductMap").then((m) => ({ Component: m.ProductMap })) },
      { path: "insights", lazy: () => import("@/pages/Insights").then((m) => ({ Component: m.Insights })) },
      { path: "how-it-works", lazy: () => import("@/pages/HowItWorks").then((m) => ({ Component: m.HowItWorks })) },
      { path: "saved", lazy: () => import("@/pages/Saved").then((m) => ({ Component: m.Saved })) },
      { path: "*", element: <NotFound /> },
    ],
  },
])
