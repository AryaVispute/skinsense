import { Link } from "react-router"
import { useQueries } from "@tanstack/react-query"

import { api, unwrap } from "@/api/client"
import { PageHeader } from "@/components/common/PageHeader"
import { EmptyState } from "@/components/common/States"
import { ProductCard, ProductCardSkeleton } from "@/components/product/ProductCard"
import { Button } from "@/components/ui/button"
import { useSaved } from "@/lib/saved"

export function Saved() {
  const { ids, toggle } = useSaved()
  const results = useQueries({
    queries: ids.map((id) => ({
      queryKey: ["product", id],
      queryFn: async () => unwrap(await api.GET("/products/{product_id}", { params: { path: { product_id: id } } })),
      staleTime: Infinity,
      retry: false,
    })),
  })

  return (
    <>
      <PageHeader
        crumbs={[{ label: "Home", to: "/" }, { label: "Saved" }]}
        title="Saved products"
        lede="Products you’ve saved with the heart icon. They’re kept in this browser only; nothing is sent anywhere."
        aside={
          ids.length > 0 ? (
            <Button variant="outline" onClick={() => ids.forEach((id) => toggle(id))}>
              Clear all
            </Button>
          ) : undefined
        }
      />
      <div className="container-page py-10">
        {ids.length === 0 ? (
          <EmptyState
            title="Nothing saved yet"
            action={
              <Button asChild>
                <Link to="/products">Explore products</Link>
              </Button>
            }
          >
            Tap the heart on any product to keep it here for later.
          </EmptyState>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {results.map((r, i) =>
              r.data ? (
                <ProductCard key={ids[i]} p={{ ...r.data, cluster_id: r.data.cluster.id, cluster_name: r.data.cluster.name }} />
              ) : r.isError ? (
                <div key={ids[i]} className="rounded-xl border border-dashed border-rule p-5 text-sm text-graphite">
                  This product is no longer in the catalogue.{" "}
                  <button type="button" className="text-ink underline underline-offset-4" onClick={() => toggle(ids[i])}>
                    Remove it
                  </button>
                </div>
              ) : (
                <ProductCardSkeleton key={ids[i]} />
              ),
            )}
          </div>
        )}
      </div>
    </>
  )
}
