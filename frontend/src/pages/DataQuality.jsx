import { AlertTriangle, CheckCircle2, Database, Info } from 'lucide-react'
import { HorizontalBarChart } from '../components/charts'
import KpiCard from '../components/ui/KpiCard'
import { Card, EmptyState, ErrorState, Loading, PageHeader } from '../components/ui'
import { useApi } from '../hooks/useApi'
import { endpoints } from '../services/api'
import { dateTime, num } from '../utils/format'

const SEVERITY = {
  critical: { cls: 'border-red-200 bg-red-50 text-red-800', Icon: AlertTriangle },
  warning: { cls: 'border-amber-200 bg-amber-50 text-amber-800', Icon: AlertTriangle },
  info: { cls: 'border-slate-200 bg-slate-50 text-slate-600', Icon: Info },
}

function ScoreDial({ score }) {
  const tone = score >= 90 ? 'text-emerald-700' : score >= 70 ? 'text-amber-700' : 'text-red-700'
  const bar = score >= 90 ? 'bg-emerald-500' : score >= 70 ? 'bg-amber-500' : 'bg-red-500'
  return (
    <div>
      <div className="flex items-baseline gap-2">
        <span className={`text-4xl font-semibold tabular-nums ${tone}`}>{score}</span>
        <span className="text-sm text-slate-400">/ 100</span>
      </div>
      <div className="mt-2 h-2 w-full rounded-full bg-slate-100 overflow-hidden">
        <div className={`h-full rounded-full ${bar}`} style={{ width: `${score}%` }} />
      </div>
      <p className="mt-2 text-xs text-slate-500">
        {score >= 90 ? 'Data is in good shape — safe to score and train on.'
          : score >= 70 ? 'Usable, but some fields need attention before the next training run.'
          : 'Significant quality problems. Fix these before trusting predictions.'}
      </p>
    </div>
  )
}

export default function DataQuality() {
  const { data, loading, error, refetch } = useApi(endpoints.dataQuality, [])

  if (loading) return <Loading label="Profiling the customer table…" className="py-24" />
  if (error) return <ErrorState message={error} onRetry={refetch} className="py-24" />
  if (!data?.live) {
    return (
      <div>
        <PageHeader title="Data Quality" />
        <Card>
          <EmptyState title="No customer data yet" icon={Database}
                      message="Seed the database or upload a customer file to see a quality profile." />
        </Card>
      </div>
    )
  }

  const live = data.live
  const missingRows = Object.entries(live.missing_by_column || {})
    .map(([field, v]) => ({ name: field.replace(/_/g, ' '), value: v.count, percent: v.percent }))
  const invalidRows = Object.entries(live.invalid_by_column || {})
    .map(([field, v]) => ({ name: field.replace(/_/g, ' '), value: v.count }))
  const lastUpload = data.uploads?.[0]

  return (
    <div>
      <PageHeader
        title="Data Quality"
        subtitle="Problems are surfaced here BEFORE they reach the model."
      />

      <div className="grid grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-3 sm:gap-4 mb-4">
        <KpiCard label="Total records" value={live.total_records} icon={Database} />
        <KpiCard label="Valid records" value={live.valid_records} tone="good" />
        <KpiCard label="Duplicate rows" value={live.duplicate_rows}
                 tone={live.duplicate_rows ? 'warning' : 'default'} />
        <KpiCard label="Duplicate IDs" value={live.duplicate_ids}
                 tone={live.duplicate_ids ? 'warning' : 'default'} />
        <KpiCard label="Missing values" value={live.missing_values}
                 tone={live.missing_values ? 'warning' : 'good'} />
        <KpiCard label="Invalid values" value={live.invalid_values}
                 tone={live.invalid_values ? 'critical' : 'good'} />
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card title="Data quality score" subtitle="Weighted by how much each problem hurts the model">
          <ScoreDial score={live.quality_score} />
          <dl className="mt-4 space-y-1.5 border-t border-slate-100 pt-3 text-xs">
            <div className="flex justify-between">
              <dt className="text-slate-500">Schema check</dt>
              <dd className={live.schema_ok ? 'text-emerald-700 font-medium' : 'text-red-700 font-medium'}>
                {live.schema_ok ? 'All required columns present' : 'Missing columns'}
              </dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-slate-500">Invalid phone numbers</dt>
              <dd className="text-slate-800 font-medium">{num(live.invalid_phone_numbers)}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-slate-500">Last upload</dt>
              <dd className="text-slate-800 font-medium">
                {lastUpload ? dateTime(lastUpload.created_at) : 'None yet'}
              </dd>
            </div>
          </dl>
        </Card>

        <Card title="Issues found" subtitle="Ranked by severity" className="lg:col-span-2">
          {!live.issues?.length ? (
            <EmptyState title="No data quality issues" icon={CheckCircle2}
                        message="Every column is complete and within its expected range." />
          ) : (
            <ul className="space-y-2">
              {live.issues.map((issue, i) => {
                const style = SEVERITY[issue.severity] || SEVERITY.info
                const Icon = style.Icon
                return (
                  <li key={i} className={`flex items-start gap-2 rounded-md border px-3 py-2.5 ${style.cls}`}>
                    <Icon className="h-4 w-4 mt-0.5 shrink-0" aria-hidden="true" />
                    <span className="text-sm">
                      <span className="font-medium">{issue.type}</span>
                      {issue.field && <span className="text-slate-500"> · {issue.field}</span>}
                      <span className="block text-xs mt-0.5">{issue.detail}</span>
                    </span>
                  </li>
                )
              })}
            </ul>
          )}
        </Card>
      </div>

      {(missingRows.length > 0 || invalidRows.length > 0) && (
        <div className="mt-4 grid gap-4 lg:grid-cols-2">
          {missingRows.length > 0 && (
            <Card title="Missing values by field">
              <HorizontalBarChart data={missingRows} />
            </Card>
          )}
          {invalidRows.length > 0 && (
            <Card title="Out-of-range values by field">
              <HorizontalBarChart data={invalidRows} />
            </Card>
          )}
        </div>
      )}

      <Card title="Upload history" subtitle="Every file processed through bulk upload" className="mt-4" bodyClass="">
        {!data.uploads?.length ? (
          <EmptyState title="No uploads yet" message="Files processed through Bulk Upload appear here." />
        ) : (
          <div className="table-wrap">
            <table className="tbl">
              <thead>
                <tr>
                  <th scope="col">File</th>
                  <th scope="col" className="text-right">Rows</th>
                  <th scope="col" className="text-right">Valid</th>
                  <th scope="col" className="text-right">Invalid</th>
                  <th scope="col" className="text-right">Duplicates</th>
                  <th scope="col" className="text-right">Upsell</th>
                  <th scope="col" className="text-right">High priority</th>
                  <th scope="col">Processed</th>
                </tr>
              </thead>
              <tbody>
                {data.uploads.map((u) => (
                  <tr key={u.id}>
                    <td className="font-medium text-slate-800 text-xs">{u.filename}</td>
                    <td className="text-right tabular-nums">{num(u.rows_uploaded)}</td>
                    <td className="text-right tabular-nums text-emerald-700">{num(u.valid_rows)}</td>
                    <td className="text-right tabular-nums">{num(u.invalid_rows)}</td>
                    <td className="text-right tabular-nums">{num(u.duplicates)}</td>
                    <td className="text-right tabular-nums">{num(u.predicted_upsell)}</td>
                    <td className="text-right tabular-nums font-medium">{num(u.high_opportunities)}</td>
                    <td className="text-xs text-slate-500 whitespace-nowrap">{dateTime(u.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  )
}
