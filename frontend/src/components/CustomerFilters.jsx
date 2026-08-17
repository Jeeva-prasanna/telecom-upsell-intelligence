import { Search, X } from 'lucide-react'

/** Filter row sits above the table, in one row, per the interaction spec. */
export default function CustomerFilters({
  filters, onChange, options, showSearch = true, showSegment = true,
  showOffer = true, showStatus = true, showRetention = true,
}) {
  const set = (key, value) => onChange({ ...filters, [key]: value || undefined })
  const active = Object.entries(filters).filter(([, v]) => v !== undefined && v !== '' && v !== false)

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-end gap-2">
        {showSearch && (
          <div className="flex-1 min-w-[12rem]">
            <label htmlFor="search" className="label">Search</label>
            <div className="relative">
              <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" aria-hidden="true" />
              <input
                id="search" className="input pl-8" placeholder="Customer ID or segment…"
                value={filters.search || ''} onChange={(e) => set('search', e.target.value)}
              />
            </div>
          </div>
        )}

        <div>
          <label htmlFor="priority" className="label">Priority</label>
          <select id="priority" className="input" value={filters.priority || ''}
                  onChange={(e) => set('priority', e.target.value)}>
            <option value="">All priorities</option>
            {(options?.priorities || []).map((p) => <option key={p} value={p}>{p}</option>)}
          </select>
        </div>

        {showStatus && (
          <div>
            <label htmlFor="outreach_status" className="label">Outreach status</label>
            <select id="outreach_status" className="input" value={filters.outreach_status || ''}
                    onChange={(e) => set('outreach_status', e.target.value)}>
              <option value="">All statuses</option>
              {(options?.outreach_statuses || []).map((s) => <option key={s} value={s}>{s}</option>)}
            </select>
          </div>
        )}

        {showRetention && (
          <div>
            <label htmlFor="retention" className="label">Retention</label>
            <select id="retention" className="input" value={filters.retention || ''}
                    onChange={(e) => set('retention', e.target.value)}>
              <option value="">All</option>
              {(options?.retention_statuses || []).map((r) => <option key={r} value={r}>{r}</option>)}
            </select>
          </div>
        )}

        {showSegment && (
          <div>
            <label htmlFor="segment" className="label">Segment</label>
            <select id="segment" className="input" value={filters.segment || ''}
                    onChange={(e) => set('segment', e.target.value)}>
              <option value="">All segments</option>
              {(options?.segments || []).map((s) => <option key={s} value={s}>{s}</option>)}
            </select>
          </div>
        )}

        {showOffer && (
          <div>
            <label htmlFor="offer" className="label">Recommended offer</label>
            <select id="offer" className="input" value={filters.offer || ''}
                    onChange={(e) => set('offer', e.target.value)}>
              <option value="">All offers</option>
              {(options?.offers || []).map((o) => <option key={o} value={o}>{o}</option>)}
            </select>
          </div>
        )}

        <label className="flex items-center gap-2 pb-2 text-sm text-slate-600">
          <input
            type="checkbox" className="rounded border-slate-300 text-brand-500 focus:ring-brand-500"
            checked={!!filters.uncontacted_only}
            onChange={(e) => set('uncontacted_only', e.target.checked || undefined)}
          />
          Never contacted
        </label>
      </div>

      {active.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="text-xs text-slate-500">Active filters:</span>
          {active.map(([key, value]) => (
            <button
              key={key} type="button" onClick={() => set(key, undefined)}
              className="badge bg-brand-50 text-brand-800 hover:bg-brand-100"
            >
              {key.replace(/_/g, ' ')}: {String(value)}
              <X className="h-3 w-3" aria-hidden="true" />
            </button>
          ))}
          <button type="button" className="text-xs text-slate-500 hover:text-slate-700 underline ml-1"
                  onClick={() => onChange({})}>
            Clear all
          </button>
        </div>
      )}
    </div>
  )
}
