import { createServerMonitor, ServerUnreachableError } from './server'

const options = { healthUrl: '/health', quickTimeoutMs: 5, attemptTimeoutMs: 5, retryDelayMs: 1, giveUpAfterMs: 50 }

describe('server monitor (cold-start handling)', () => {
  it('is ready immediately when the first health check succeeds', async () => {
    const fetcher = vi.fn().mockResolvedValue(true)
    const monitor = createServerMonitor(options, fetcher)
    await monitor.ensureAwake()
    expect(monitor.getStatus().state).toBe('ready')
    await monitor.ensureAwake()
    expect(fetcher).toHaveBeenCalledTimes(1) // no re-check once ready
  })

  it('reports "waking" while the server starts, then recovers', async () => {
    const fetcher = vi.fn().mockResolvedValueOnce(false).mockResolvedValueOnce(false).mockResolvedValue(true)
    const monitor = createServerMonitor(options, fetcher)
    const seen: string[] = []
    monitor.subscribe(() => seen.push(monitor.getStatus().state))
    await monitor.ensureAwake()
    expect(seen).toEqual(['checking', 'waking', 'ready'])
  })

  it('shares one probe between concurrent requests', async () => {
    const fetcher = vi.fn().mockResolvedValueOnce(false).mockResolvedValue(true)
    const monitor = createServerMonitor(options, fetcher)
    await Promise.all([monitor.ensureAwake(), monitor.ensureAwake(), monitor.ensureAwake()])
    expect(fetcher).toHaveBeenCalledTimes(2)
  })

  it('gives up with a clear error instead of hanging', async () => {
    const monitor = createServerMonitor(options, vi.fn().mockResolvedValue(false))
    await expect(monitor.ensureAwake()).rejects.toBeInstanceOf(ServerUnreachableError)
    expect(monitor.getStatus().state).toBe('unreachable')
  })

  it('re-checks after a request suggests the server went back to sleep', async () => {
    const fetcher = vi.fn().mockResolvedValue(true)
    const monitor = createServerMonitor(options, fetcher)
    await monitor.ensureAwake()
    monitor.markUnknown()
    await monitor.ensureAwake()
    expect(fetcher).toHaveBeenCalledTimes(2)
  })
})
