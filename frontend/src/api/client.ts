import createClient from "openapi-fetch"

import type { components, paths } from "./schema"

export const API_URL = (import.meta.env.VITE_API_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "")

export const api = createClient<paths>({ baseUrl: API_URL })

type S = components["schemas"]
export type ProductCard = S["ProductCard"]
export type ProductDetail = S["ProductDetail"]
export type ProductPage = S["ProductPage"]
export type SimilarItem = S["SimilarItem"]
export type SimilarResponse = S["SimilarResponse"]
export type DupeItem = S["DupeItem"]
export type DupesResponse = S["DupesResponse"]
export type RecommendRequest = S["RecommendRequest"]
export type RecommendResponse = S["RecommendResponse"]
export type RecommendItem = S["RecommendItem"]
export type AnalyzeResponse = S["AnalyzeResponse"]
export type ClusterSummary = S["ClusterSummary"]
export type ClusterDetail = S["ClusterDetail"]
export type MapPoint = S["MapPoint"]
export type Meta = S["Meta"]
export type Insights = S["Insights"]
export type SkinType = NonNullable<S["RecommendRequest"]["skin_type"]>
export type ConcernKey = NonNullable<S["RecommendRequest"]["concerns"]>[number]

/** Error raised for non-2xx responses; message is the API's one-line `message`. */
export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

/** Unwrap an openapi-fetch result: return data or throw ApiError. */
export function unwrap<T>(res: { data?: T; error?: unknown; response: Response }): T {
  if (res.data !== undefined && res.response.ok) return res.data
  const err = res.error as { message?: string; detail?: unknown } | undefined
  const message =
    err?.message ?? (typeof err?.detail === "string" ? err.detail : `Request failed (${res.response.status})`)
  throw new ApiError(res.response.status, message)
}
