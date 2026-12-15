import createClient from "openapi-fetch"

import type { components, paths } from "./schema"
import { trackedFetch } from "./server-status"

export const API_URL = (import.meta.env.VITE_API_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "")

export const api = createClient<paths>({ baseUrl: API_URL, fetch: trackedFetch })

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

/** Network failure or a gateway status from a host that is still booting: worth retrying. */
export function isTransient(error: unknown): boolean {
  if (error instanceof ApiError) return error.status === 502 || error.status === 503 || error.status === 504
  // fetch() rejects with a TypeError when the server can't be reached (Chrome "Failed to fetch",
  // Safari "Load failed", Firefox "NetworkError ..."); other TypeErrors are bugs, not retried.
  return error instanceof TypeError && /fetch|load failed|network/i.test(error.message)
}

/** A message that is safe to show: the API's own one-liners for 4xx, plain words otherwise. */
export function friendlyError(error: unknown): string {
  if (error instanceof ApiError && error.status >= 400 && error.status < 500 && error.message) return error.message
  if (isTransient(error)) {
    return "We couldn't reach the SkinSense server. It runs on free hosting and may still be starting; try again in a moment."
  }
  return "Something went wrong on our side. Try again in a moment."
}

/** Unwrap an openapi-fetch result: return data or throw ApiError. */
export function unwrap<T>(res: { data?: T; error?: unknown; response: Response }): T {
  if (res.data !== undefined && res.response.ok) return res.data
  const err = res.error as { message?: string; detail?: unknown } | undefined
  const message =
    err?.message ?? (typeof err?.detail === "string" ? err.detail : `Request failed (${res.response.status})`)
  throw new ApiError(res.response.status, message)
}
