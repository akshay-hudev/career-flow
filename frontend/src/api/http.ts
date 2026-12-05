import axios, { AxiosError, type AxiosRequestConfig, type InternalAxiosRequestConfig } from 'axios'

import { session } from '../lib/session'
import { createServerMonitor, ServerUnreachableError } from './server'
import type { ErrorBody } from './types'

// VITE_API_URL is the API origin in production (no trailing slash). In
// development it is empty and Vite proxies /api and /health to localhost:8000.
export const API_ORIGIN = (import.meta.env.VITE_API_URL ?? '').replace(/\/+$/, '')

export const serverMonitor = createServerMonitor({
  healthUrl: `${API_ORIGIN}/health`,
  quickTimeoutMs: 4_000,
  attemptTimeoutMs: 10_000,
  retryDelayMs: 3_000,
  giveUpAfterMs: 120_000,
})

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly code: string,
    readonly fieldErrors: Record<string, string> = {},
    readonly requestId: string | null = null,
  ) {
    super(message)
    this.name = 'ApiError'
  }
}

/** Turn any request failure into an ApiError with a user-safe message. */
export function toApiError(error: unknown): ApiError {
  if (error instanceof ApiError) return error
  if (error instanceof ServerUnreachableError) return new ApiError(error.message, 0, 'server_unreachable')
  if (axios.isAxiosError(error)) {
    const body = error.response?.data as Partial<ErrorBody> | undefined
    if (error.response && body?.error) {
      const fields: Record<string, string> = {}
      for (const d of body.error.details ?? []) if (d.field) fields[d.field] = d.issue
      return new ApiError(body.error.message, error.response.status, body.error.code, fields, body.request_id ?? null)
    }
    if (error.response) {
      return new ApiError('The server returned an unexpected error. Please try again.', error.response.status, 'http_error')
    }
    return new ApiError('Could not reach the server. Check your connection and try again.', 0, 'network_error')
  }
  return new ApiError('Something went wrong. Please try again.', 0, 'unknown')
}

/** Errors produced by the hosting platform (not our API) while the instance starts. */
function isColdStartFailure(error: AxiosError): boolean {
  if (!error.response) return error.code !== AxiosError.ERR_CANCELED
  const isOurError = Boolean((error.response.data as Partial<ErrorBody> | undefined)?.error)
  return !isOurError && [502, 503, 504].includes(error.response.status)
}

type RetriableConfig = InternalAxiosRequestConfig & { _coldStartRetried?: boolean }

export const http = axios.create({ baseURL: `${API_ORIGIN}/api/v1`, timeout: 60_000 })

http.interceptors.request.use(async (config) => {
  await serverMonitor.ensureAwake()
  const token = session.token()
  if (token) config.headers.set('Authorization', `Bearer ${token}`)
  return config
})

http.interceptors.response.use(
  (response) => response,
  async (error: unknown) => {
    if (axios.isAxiosError(error) && error.config) {
      const config = error.config as RetriableConfig
      // One retry after the server is confirmed awake. Safe because the
      // platform answered for an instance that never received the request.
      if (isColdStartFailure(error) && !config._coldStartRetried) {
        config._coldStartRetried = true
        serverMonitor.markUnknown()
        return http.request(config as AxiosRequestConfig)
      }
      const isAuthCall = config.url?.startsWith('/auth/login') || config.url?.startsWith('/auth/register')
      if (error.response?.status === 401 && !isAuthCall && session.token()) {
        session.clear() // expired or revoked token: the router sends the user to sign in
      }
    }
    throw toApiError(error)
  },
)
