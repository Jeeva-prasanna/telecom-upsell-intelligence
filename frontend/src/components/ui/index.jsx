/**
 * Shared, reusable UI primitives (spec section 43 rule 8).
 * Every list/detail page composes these instead of restyling markup.
 */
import { AlertCircle, AlertTriangle, CheckCircle2, HelpCircle, Inbox, Loader2, X } from 'lucide-react'
import { useEffect, useState } from 'react'

/* ------------------------------------------------------------------ layout */
export function Card({ title, subtitle, action, children, className = '', bodyClass = 'card-pad' }) {
  return (
    <section className={`card ${className}`}>
      {(title || action) && (
        <header className="flex items-start justify-between gap-3 px-4 sm:px-5 pt-4 pb-3 border-b border-slate-100">
          <div className="min-w-0">
            {title && <h2 className="card-title">{title}</h2>}
            {subtitle && <p className="card-sub">{subtitle}</p>}
          </div>
          {action && <div className="shrink-0">{action}</div>}
        </header>
      )}
      <div className={bodyClass}>{children}</div>
    </section>
  )
}

export function PageHeader({ title, subtitle, children }) {
  return (
    <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 mb-5">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">{title}</h1>
        {subtitle && <p className="text-sm text-slate-500 mt-1">{subtitle}</p>}
      </div>
      {children && <div className="flex flex-wrap items-center gap-2">{children}</div>}
    </div>
  )
}

/* ------------------------------------------------------------- state views */
export function Loading({ label = 'Loading…', className = 'py-12' }) {
  return (
    <div className={`flex flex-col items-center justify-center text-slate-500 ${className}`}>
      <Loader2 className="h-5 w-5 animate-spin" aria-hidden="true" />
      <p className="mt-2 text-sm">{label}</p>
      <span className="sr-only" role="status">{label}</span>
    </div>
  )
}

export function ErrorState({ message, onRetry, className = 'py-10' }) {
  return (
    <div className={`flex flex-col items-center justify-center text-center px-4 ${className}`}>
      <AlertCircle className="h-6 w-6 text-red-600" aria-hidden="true" />
      <p className="mt-2 text-sm font-medium text-slate-900">Something went wrong</p>
      <p className="mt-1 text-sm text-slate-600 max-w-md">{message}</p>
      {onRetry && (
        <button type="button" onClick={onRetry} className="btn-secondary btn-sm mt-3">
          Try again
        </button>
      )}
    </div>
  )
}

export function EmptyState({ title = 'Nothing to show', message, icon: Icon = Inbox, action, className = 'py-10' }) {
  return (
    <div className={`flex flex-col items-center justify-center text-center px-4 ${className}`}>
      <Icon className="h-6 w-6 text-slate-400" aria-hidden="true" />
      <p className="mt-2 text-sm font-medium text-slate-900">{title}</p>
      {message && <p className="mt-1 text-sm text-slate-500 max-w-md">{message}</p>}
      {action && <div className="mt-3">{action}</div>}
    </div>
  )
}

export function TableSkeleton({ rows = 6, cols = 6 }) {
  return (
    <div className="p-4 space-y-2" aria-hidden="true">
      {Array.from({ length: rows }).map((_, r) => (
        <div key={r} className="flex gap-3">
          {Array.from({ length: cols }).map((__, c) => (
            <div key={c} className="skeleton h-4 flex-1" />
          ))}
        </div>
      ))}
    </div>
  )
}

/* ----------------------------------------------------------------- badges */
// Priority is ordinal, so it uses one blue ramp light -> dark rather than
// unrelated hues. Text carries the level too, never colour alone.
const PRIORITY_STYLE = {
  High: 'bg-brand-800 text-white',
  Medium: 'bg-brand-400 text-white',
  Low: 'bg-brand-100 text-brand-900',
}

export function PriorityBadge({ value }) {
  return (
    <span className={`badge ${PRIORITY_STYLE[value] || 'bg-slate-100 text-slate-700'}`}>
      {value || 'Unscored'}
    </span>
  )
}

// Retention uses the reserved status palette + an icon, so it never reads as
// "just another series colour".
const RETENTION_STYLE = {
  'Low Risk': { cls: 'bg-emerald-50 text-emerald-800 border border-emerald-200', Icon: CheckCircle2 },
  'Medium Risk': { cls: 'bg-amber-50 text-amber-800 border border-amber-200', Icon: AlertTriangle },
  'High Risk': { cls: 'bg-red-50 text-red-800 border border-red-200', Icon: AlertCircle },
}

export function RetentionBadge({ value }) {
  const style = RETENTION_STYLE[value] || { cls: 'bg-slate-100 text-slate-700', Icon: HelpCircle }
  const Icon = style.Icon
  return (
    <span className={`badge ${style.cls}`}>
      <Icon className="h-3 w-3" aria-hidden="true" />
      {value || 'Unknown'}
    </span>
  )
}

const OUTREACH_STYLE = {
  New: 'bg-slate-100 text-slate-700',
  Pending: 'bg-slate-100 text-slate-700',
  Contacted: 'bg-blue-50 text-blue-800',
  Interested: 'bg-indigo-50 text-indigo-800',
  Accepted: 'bg-emerald-50 text-emerald-800',
  Rejected: 'bg-red-50 text-red-800',
  'Follow-up': 'bg-amber-50 text-amber-800',
  'Retention Risk': 'bg-orange-50 text-orange-800',
}

export function StatusBadge({ value }) {
  return (
    <span className={`badge ${OUTREACH_STYLE[value] || 'bg-slate-100 text-slate-700'}`}>
      {value || 'New'}
    </span>
  )
}

export function ConfidenceBadge({ value }) {
  const map = {
    High: 'bg-slate-900 text-white',
    Medium: 'bg-slate-200 text-slate-800',
    Low: 'bg-slate-100 text-slate-600',
  }
  return <span className={`badge ${map[value] || 'bg-slate-100'}`}>{value} confidence</span>
}

/* ------------------------------------------------------------------- misc */
export function Tooltip({ text, children }) {
  return (
    <span className="relative inline-flex group">
      {children}
      <span
        role="tooltip"
        className="pointer-events-none absolute left-1/2 bottom-full z-30 mb-1.5 hidden
                   w-max max-w-[16rem] -translate-x-1/2 rounded-md bg-slate-900 px-2.5 py-1.5
                   text-xs leading-snug text-white shadow-lg group-hover:block group-focus-within:block"
      >
        {text}
      </span>
    </span>
  )
}

export function InfoHint({ text }) {
  return (
    <Tooltip text={text}>
      <button type="button" aria-label={text} className="text-slate-400 hover:text-slate-600">
        <HelpCircle className="h-3.5 w-3.5" aria-hidden="true" />
      </button>
    </Tooltip>
  )
}

export function Modal({ open, onClose, title, children, footer, size = 'max-w-lg' }) {
  useEffect(() => {
    if (!open) return undefined
    const onKey = (e) => e.key === 'Escape' && onClose?.()
    document.addEventListener('keydown', onKey)
    document.body.style.overflow = 'hidden'
    return () => {
      document.removeEventListener('keydown', onKey)
      document.body.style.overflow = ''
    }
  }, [open, onClose])

  if (!open) return null
  return (
    <div className="fixed inset-0 z-50 flex items-end sm:items-center justify-center p-0 sm:p-4">
      <div className="absolute inset-0 bg-slate-900/40" onClick={onClose} aria-hidden="true" />
      <div
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className={`relative w-full ${size} bg-white rounded-t-xl sm:rounded-lg shadow-xl max-h-[92vh] overflow-y-auto`}
      >
        <header className="flex items-center justify-between px-5 py-3.5 border-b border-slate-200 sticky top-0 bg-white">
          <h3 className="text-sm font-semibold text-slate-900">{title}</h3>
          <button type="button" onClick={onClose} className="btn-ghost btn-sm p-1" aria-label="Close">
            <X className="h-4 w-4" />
          </button>
        </header>
        <div className="px-5 py-4">{children}</div>
        {footer && (
          <footer className="px-5 py-3 border-t border-slate-200 flex justify-end gap-2 sticky bottom-0 bg-white">
            {footer}
          </footer>
        )}
      </div>
    </div>
  )
}

/** Confirmation gate for destructive or irreversible actions. */
export function ConfirmDialog({ open, title, message, confirmLabel = 'Confirm', tone = 'primary', onConfirm, onCancel, busy }) {
  return (
    <Modal
      open={open}
      onClose={onCancel}
      title={title}
      size="max-w-md"
      footer={
        <>
          <button type="button" className="btn-secondary" onClick={onCancel} disabled={busy}>Cancel</button>
          <button
            type="button"
            className={tone === 'danger' ? 'btn-danger' : 'btn-primary'}
            onClick={onConfirm}
            disabled={busy}
          >
            {busy && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
            {confirmLabel}
          </button>
        </>
      }
    >
      <p className="text-sm text-slate-600">{message}</p>
    </Modal>
  )
}

/** Transient success/error notice. */
export function Toast({ toast, onDismiss }) {
  useEffect(() => {
    if (!toast) return undefined
    const timer = setTimeout(() => onDismiss?.(), 5000)
    return () => clearTimeout(timer)
  }, [toast, onDismiss])

  if (!toast) return null
  const isError = toast.type === 'error'
  return (
    <div
      role="status"
      className={`fixed bottom-4 right-4 z-50 flex max-w-sm items-start gap-2 rounded-lg px-4 py-3 text-sm shadow-lg
        ${isError ? 'bg-red-600 text-white' : 'bg-slate-900 text-white'}`}
    >
      {isError
        ? <AlertCircle className="h-4 w-4 mt-0.5 shrink-0" />
        : <CheckCircle2 className="h-4 w-4 mt-0.5 shrink-0" />}
      <span>{toast.message}</span>
      <button type="button" onClick={onDismiss} aria-label="Dismiss" className="ml-1 shrink-0 opacity-80 hover:opacity-100">
        <X className="h-3.5 w-3.5" />
      </button>
    </div>
  )
}

export function useToast() {
  const [toast, setToast] = useState(null)
  return {
    toast,
    show: (message, type = 'success') => setToast({ message, type }),
    dismiss: () => setToast(null),
  }
}

export function Pagination({ page, pages, total, pageSize, onPage }) {
  if (!total) return null
  const from = (page - 1) * pageSize + 1
  const to = Math.min(page * pageSize, total)
  return (
    <div className="flex flex-col sm:flex-row items-center justify-between gap-2 px-4 py-3 border-t border-slate-200">
      <p className="text-xs text-slate-500">
        Showing <span className="font-medium text-slate-700">{from.toLocaleString()}</span>–
        <span className="font-medium text-slate-700">{to.toLocaleString()}</span> of{' '}
        <span className="font-medium text-slate-700">{total.toLocaleString()}</span>
      </p>
      <div className="flex items-center gap-1">
        <button type="button" className="btn-secondary btn-sm" disabled={page <= 1} onClick={() => onPage(page - 1)}>
          Previous
        </button>
        <span className="px-2 text-xs text-slate-600">Page {page} of {pages}</span>
        <button type="button" className="btn-secondary btn-sm" disabled={page >= pages} onClick={() => onPage(page + 1)}>
          Next
        </button>
      </div>
    </div>
  )
}
