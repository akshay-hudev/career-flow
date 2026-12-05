import { X } from 'lucide-react'
import { useEffect, useId, useRef, type ReactNode } from 'react'

/**
 * Modal built on the native <dialog> element: the browser provides the focus
 * trap, Escape to close and inert background; focus returns to the opener.
 */
export function Dialog({ open, onClose, title, description, children, footer, size = 'md' }: {
  open: boolean
  onClose: () => void
  title: string
  description?: ReactNode
  children: ReactNode
  footer?: ReactNode
  size?: 'sm' | 'md' | 'lg'
}) {
  const ref = useRef<HTMLDialogElement>(null)
  const titleId = useId()

  useEffect(() => {
    const dialog = ref.current
    if (!dialog) return
    if (open && !dialog.open) {
      if (typeof dialog.showModal === 'function') dialog.showModal()
      else dialog.setAttribute('open', '')
    } else if (!open && dialog.open) {
      dialog.close()
    }
  }, [open])

  const width = { sm: 'max-w-md', md: 'max-w-2xl', lg: 'max-w-3xl' }[size]
  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      onClose={onClose}
      onCancel={(e) => {
        e.preventDefault()
        onClose()
      }}
      className={`w-[calc(100%-2rem)] ${width} rounded-2xl border border-ink-200 bg-white p-0 text-ink-900 shadow-xl backdrop:bg-ink-900/50`}
    >
      {open && (
        <div className="flex max-h-[85vh] flex-col">
          <div className="flex items-start justify-between gap-4 border-b border-ink-200 px-6 py-4">
            <div className="min-w-0">
              <h2 id={titleId} className="text-lg font-semibold text-ink-900">{title}</h2>
              {description && <div className="mt-0.5 text-sm text-ink-600">{description}</div>}
            </div>
            <button type="button" onClick={onClose} className="rounded-md p-1.5 text-ink-600 hover:bg-ink-100 focus-ring" aria-label="Close dialog">
              <X className="h-5 w-5" aria-hidden="true" />
            </button>
          </div>
          <div className="overflow-y-auto px-6 py-5">{children}</div>
          {footer && <div className="flex justify-end gap-2 border-t border-ink-200 px-6 py-4">{footer}</div>}
        </div>
      )}
    </dialog>
  )
}
