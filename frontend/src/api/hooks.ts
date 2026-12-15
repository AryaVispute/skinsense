import { keepPreviousData, useQuery } from "@tanstack/react-query"

import { api, unwrap } from "./client"
import type { paths } from "./schema"

type ProductsQuery = NonNullable<paths["/products"]["get"]["parameters"]["query"]>
type SimilarQuery = NonNullable<paths["/products/{product_id}/similar"]["get"]["parameters"]["query"]>

const STATIC = { staleTime: Infinity, gcTime: Infinity } as const   // artifacts don't change at runtime

export const useMeta = () =>
  useQuery({ queryKey: ["meta"], queryFn: async () => unwrap(await api.GET("/meta")), ...STATIC })

export const useHealth = () =>
  useQuery({ queryKey: ["health"], queryFn: async () => unwrap(await api.GET("/health")), ...STATIC })

export const useProducts = (query: ProductsQuery, enabled = true) =>
  useQuery({
    queryKey: ["products", query],
    queryFn: async () => unwrap(await api.GET("/products", { params: { query } })),
    placeholderData: keepPreviousData,
    enabled,
    staleTime: 5 * 60_000,
  })

export const useProduct = (id: string | undefined) =>
  useQuery({
    queryKey: ["product", id],
    queryFn: async () => unwrap(await api.GET("/products/{product_id}", { params: { path: { product_id: id! } } })),
    enabled: !!id,
    ...STATIC,
  })

export const useSimilar = (id: string | undefined, query: SimilarQuery) =>
  useQuery({
    queryKey: ["similar", id, query],
    queryFn: async () =>
      unwrap(await api.GET("/products/{product_id}/similar", { params: { path: { product_id: id! }, query } })),
    enabled: !!id,
    placeholderData: keepPreviousData,
    ...STATIC,
  })

export const useDupes = (id: string | undefined, k = 5) =>
  useQuery({
    queryKey: ["dupes", id, k],
    queryFn: async () =>
      unwrap(await api.GET("/products/{product_id}/dupes", { params: { path: { product_id: id! }, query: { k } } })),
    enabled: !!id,
    ...STATIC,
  })

export const useClusters = () =>
  useQuery({ queryKey: ["clusters"], queryFn: async () => unwrap(await api.GET("/clusters")), ...STATIC })

export const useClusterMap = () =>
  useQuery({ queryKey: ["cluster-map"], queryFn: async () => unwrap(await api.GET("/clusters/map")), ...STATIC })

export const useInsights = () =>
  useQuery({ queryKey: ["insights"], queryFn: async () => unwrap(await api.GET("/insights")), ...STATIC })
