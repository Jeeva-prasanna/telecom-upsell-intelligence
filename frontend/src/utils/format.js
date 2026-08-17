export const pct = (value, digits = 0) =>
  value == null || Number.isNaN(value) ? '—' : `${(value * 100).toFixed(digits)}%`

export const num = (value, digits = 0) =>
  value == null || Number.isNaN(value)
    ? '—'
    : Number(value).toLocaleString(undefined, {
        minimumFractionDigits: digits, maximumFractionDigits: digits,
      })

export const money = (value) => (value == null ? '—' : `Rs ${Number(value).toFixed(2)}`)

export const dateOnly = (value) =>
  value ? new Date(value).toLocaleDateString(undefined, { day: '2-digit', month: 'short', year: 'numeric' }) : '—'

export const dateTime = (value) =>
  value ? new Date(value).toLocaleString(undefined, {
    day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit',
  }) : '—'

export function relativeDays(value) {
  if (!value) return 'Never'
  const days = Math.floor((Date.now() - new Date(value).getTime()) / 86400000)
  if (days <= 0) return 'Today'
  if (days === 1) return 'Yesterday'
  if (days < 30) return `${days} days ago`
  const months = Math.floor(days / 30)
  return `${months} month${months > 1 ? 's' : ''} ago`
}

/** Read query-string filters so dashboard tiles can deep-link into a list. */
export function paramsToFilters(search) {
  const p = new URLSearchParams(search)
  const out = {}
  for (const key of ['priority', 'segment', 'outreach_status', 'retention', 'offer', 'search']) {
    const value = p.get(key)
    if (value) out[key] = value
  }
  if (p.get('uncontacted_only') === 'true') out.uncontacted_only = true
  return out
}
