import clsx from 'clsx'

/**
 * A 0-100 score shown as a number and a bar. The bar is decorative; the
 * number and label carry the meaning, so colour is never the only signal.
 */
export function ScoreMeter({ value, label, caption, size = 'md' }: {
  value: number
  label: string
  caption?: string
  size?: 'sm' | 'md'
}) {
  const clamped = Math.max(0, Math.min(100, value))
  return (
    <div className="w-full">
      <div className="flex items-baseline justify-between gap-2">
        <span className={clsx('font-medium text-ink-700', size === 'sm' ? 'text-xs' : 'text-sm')}>{label}</span>
        <span className={clsx('font-semibold tabular-nums text-ink-900', size === 'sm' ? 'text-sm' : 'text-base')}>
          {Math.round(clamped)}<span className="text-xs font-normal text-ink-600">/100</span>
        </span>
      </div>
      <div
        className={clsx('mt-1.5 overflow-hidden rounded-full bg-ink-100', size === 'sm' ? 'h-1.5' : 'h-2')}
        role="meter"
        aria-label={label}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(clamped)}
      >
        <div className="h-full rounded-full bg-accent-600 motion-safe:transition-[width] motion-safe:duration-500" style={{ width: `${clamped}%` }} />
      </div>
      {caption && <p className="mt-1 text-xs text-ink-600">{caption}</p>}
    </div>
  )
}
