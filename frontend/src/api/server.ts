// Cold-start handling. The API runs on Render's free plan, which stops the
// instance after ~15 minutes idle; the next request can take up to a minute.
// Every API call waits for one shared health check instead of hanging, and
// the UI shows a "waking up the server" banner while that check is pending.

export type ServerState = 'unknown' | 'checking' | 'waking' | 'ready' | 'unreachable'

export interface ServerStatus {
  state: ServerState
  since: number // ms timestamp when the current state began
}

export interface WakeOptions {
  healthUrl: string
  quickTimeoutMs: number // a healthy server answers within this
  attemptTimeoutMs: number
  retryDelayMs: number
  giveUpAfterMs: number
}

type Fetcher = (url: string, timeoutMs: number) => Promise<boolean>

const defaultFetcher: Fetcher = async (url, timeoutMs) => {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), timeoutMs)
  try {
    const res = await fetch(url, { signal: controller.signal, cache: 'no-store' })
    return res.ok
  } catch {
    return false
  } finally {
    clearTimeout(timer)
  }
}

const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms))

export function createServerMonitor(options: WakeOptions, fetcher: Fetcher = defaultFetcher) {
  let status: ServerStatus = { state: 'unknown', since: Date.now() }
  let pending: Promise<void> | null = null
  const listeners = new Set<() => void>()

  const set = (state: ServerState) => {
    if (status.state === state) return
    status = { state, since: Date.now() }
    listeners.forEach((fn) => fn())
  }

  async function probe(): Promise<void> {
    set('checking')
    if (await fetcher(options.healthUrl, options.quickTimeoutMs)) {
      set('ready')
      return
    }
    set('waking')
    const started = Date.now()
    while (Date.now() - started < options.giveUpAfterMs) {
      await sleep(options.retryDelayMs)
      if (await fetcher(options.healthUrl, options.attemptTimeoutMs)) {
        set('ready')
        return
      }
    }
    set('unreachable')
    throw new ServerUnreachableError()
  }

  return {
    getStatus: () => status,
    subscribe(fn: () => void) {
      listeners.add(fn)
      return () => {
        listeners.delete(fn)
      }
    },
    /** Resolves once the server answers /health; shared by concurrent callers. */
    ensureAwake(): Promise<void> {
      if (status.state === 'ready') return Promise.resolve()
      if (!pending) {
        pending = probe().finally(() => {
          pending = null
        })
      }
      return pending
    },
    /** Call when a request failed in a way that suggests the server went to sleep. */
    markUnknown() {
      if (status.state === 'ready') set('unknown')
    },
  }
}

export class ServerUnreachableError extends Error {
  constructor() {
    super('The server is not responding. Please try again in a minute.')
    this.name = 'ServerUnreachableError'
  }
}
