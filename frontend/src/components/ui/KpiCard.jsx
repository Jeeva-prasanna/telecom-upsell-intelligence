import { ArrowRight } from 'lucide-react'
import { useNavigate } from 'react-router-dom'

/**
 * A KPI tile is a stat, not a chart - no plot, so no hover layer.
 * When `to` is supplied the whole tile becomes a button into the filtered
 * queue, because a dashboard number that cannot be acted on is decoration
 * (spec section 13).
 */
export default function KpiCard({
  label, value, sub, icon: Icon, to, tone = 'default', loading = false, format = true,
}) {
  const navigate = useNavigate()
  const display = loading
    ? '—'
    : (format && typeof value === 'number' ? value.toLocaleString() : value ?? '—')

  const tones = {
    default: 'text-slate-900',
    brand: 'text-brand-700',
    good: 'text-emerald-700',
    warning: 'text-amber-700',
    critical: 'text-red-700',
  }

  const body = (
    <>
      <div className="flex items-start justify-between gap-2">
        <p className="text-xs font-medium text-slate-500">{label}</p>
        {Icon && <Icon className="h-4 w-4 text-slate-400 shrink-0" aria-hidden="true" />}
      </div>
      {loading ? (
        <div className="skeleton h-7 w-20 mt-2" />
      ) : (
        <p className={`mt-1.5 text-2xl font-semibold tabular-nums ${tones[tone]}`}>{display}</p>
      )}
      {sub && <p className="mt-0.5 text-xs text-slate-500">{sub}</p>}
      {to && !loading && (
        <span className="mt-2 inline-flex items-center gap-1 text-xs font-medium text-brand-600">
          View list <ArrowRight className="h-3 w-3" aria-hidden="true" />
        </span>
      )}
    </>
  )

  if (to && !loading) {
    return (
      <button
        type="button"
        onClick={() => navigate(to)}
        className="card card-pad text-left w-full hover:border-brand-300 hover:shadow-md transition-all"
      >
        {body}
      </button>
    )
  }
  return <div className="card card-pad">{body}</div>
}
