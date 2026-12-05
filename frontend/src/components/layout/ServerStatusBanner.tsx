import { useEffect, useState, useSyncExternalStore } from 'react'

import { serverMonitor } from '../../api/http'
import { Button } from '../ui/Button'
import { Spinner } from '../ui/primitives'

function useElapsedSeconds(since: number, active: boolean): number {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    if (!active) return
    const timer = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(timer)
  }, [active])
  return Math.max(0, Math.round((now - since) / 1000))
}

/** Explains the free-tier cold start instead of leaving requests hanging. */
export function ServerStatusBanner() {
  const status = useSyncExternalStore(serverMonitor.subscribe, serverMonitor.getStatus)
  const waking = status.state === 'waking'
  const elapsed = useElapsedSeconds(status.since, waking)

  if (status.state === 'waking') {
    return (
      <div role="status" aria-live="polite" className="border-b border-amber-200 bg-amber-50 text-amber-900">
        <div className="mx-auto flex max-w-content items-center gap-3 px-4 py-2.5 text-sm sm:px-6">
          <Spinner className="h-4 w-4 shrink-0" />
          <p>
            <span className="font-semibold">Waking up the server…</span>{' '}
            The free hosting plan pauses it when idle; this usually takes 30–60 seconds.
            <span className="tabular-nums"> ({elapsed}s)</span> Your request will continue automatically.
          </p>
        </div>
      </div>
    )
  }
  if (status.state === 'unreachable') {
    return (
      <div role="alert" className="border-b border-red-200 bg-red-50 text-red-900">
        <div className="mx-auto flex max-w-content flex-wrap items-center gap-3 px-4 py-2.5 text-sm sm:px-6">
          <p className="flex-1">
            <span className="font-semibold">The server is not responding.</span> It may be restarting. Try again in a minute.
          </p>
          <Button size="sm" variant="secondary" onClick={() => void serverMonitor.ensureAwake().catch(() => undefined)}>
            Try again
          </Button>
        </div>
      </div>
    )
  }
  return null
}
