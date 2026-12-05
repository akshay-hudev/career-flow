import clsx from 'clsx'
import { useId, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes, type TextareaHTMLAttributes } from 'react'

export const inputClass =
  'block w-full rounded-lg border border-ink-300 bg-white px-3 py-2 text-sm text-ink-900 placeholder:text-ink-500 ' +
  'focus:border-accent-600 focus:outline-none focus:ring-2 focus:ring-accent-600/30 disabled:bg-ink-100 aria-[invalid=true]:border-red-600'

interface FieldShellProps {
  label: string
  hint?: ReactNode
  error?: string
  children: (props: { id: string; 'aria-describedby'?: string; 'aria-invalid'?: boolean }) => ReactNode
  className?: string
}

export function FieldShell({ label, hint, error, children, className }: FieldShellProps) {
  const id = useId()
  const hintId = hint ? `${id}-hint` : undefined
  const errorId = error ? `${id}-error` : undefined
  const describedBy = [hintId, errorId].filter(Boolean).join(' ') || undefined
  return (
    <div className={className}>
      <label htmlFor={id} className="mb-1.5 block text-sm font-medium text-ink-800">{label}</label>
      {children({ id, 'aria-describedby': describedBy, 'aria-invalid': error ? true : undefined })}
      {hint && !error && <p id={hintId} className="mt-1.5 text-xs text-ink-600">{hint}</p>}
      {error && <p id={errorId} className="mt-1.5 text-xs font-medium text-red-700">{error}</p>}
    </div>
  )
}

type Common = { label: string; hint?: ReactNode; error?: string; wrapperClassName?: string }

export function TextField({ label, hint, error, wrapperClassName, className, ...rest }: Common & InputHTMLAttributes<HTMLInputElement>) {
  return (
    <FieldShell label={label} hint={hint} error={error} className={wrapperClassName}>
      {(a11y) => <input {...a11y} {...rest} className={clsx(inputClass, className)} />}
    </FieldShell>
  )
}

export function TextArea({ label, hint, error, wrapperClassName, className, ...rest }: Common & TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return (
    <FieldShell label={label} hint={hint} error={error} className={wrapperClassName}>
      {(a11y) => <textarea {...a11y} {...rest} className={clsx(inputClass, 'min-h-28', className)} />}
    </FieldShell>
  )
}

export function SelectField({ label, hint, error, wrapperClassName, className, children, ...rest }: Common & SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <FieldShell label={label} hint={hint} error={error} className={wrapperClassName}>
      {(a11y) => (
        <select {...a11y} {...rest} className={clsx(inputClass, 'pr-8', className)}>
          {children}
        </select>
      )}
    </FieldShell>
  )
}
