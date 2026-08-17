import { useState } from 'react'
import {
  AlertTriangle, Bell, FileDown, FileSpreadsheet, Info, Loader2, ShieldAlert,
} from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { HorizontalBarChart } from '../components/charts'
import KpiCard from '../components/ui/KpiCard'
import {
  Card, EmptyState, ErrorState, Loading, PageHeader, Toast, useToast,
} from '../components/ui'
import { useApi } from '../hooks/useApi'
import { downloadFile, endpoints, readError } from '../services/api'
import { useAuth } from '../context/AuthContext'
import { dateTime, num, pct } from '../utils/format'

const ALERT_STYLE = {
  high: { cls: 'border-red-200 bg-red-50', text: 'text-red-800', Icon: ShieldAlert },
  warning: { cls: 'border-amber-200 bg-amber-50', text: 'text-amber-800', Icon: AlertTriangle },
  info: { cls: 'border-slate-200 bg-slate-50', text: 'text-slate-700', Icon: Info },
}

export default function Reports() {
  const { can } = useAuth()
  const navigate = useNavigate()
  const toast = useToast()
  const [generating, setGenerating] = useState(false)
  const [downloadingId, setDownloadingId] = useState(null)

  const summary = useApi(endpoints.reportSummary, [])
  const list = useApi(endpoints.reports, [])
  const alerts = useApi(endpoints.alerts, [])

  async function generate() {
    setGenerating(true)
    try {
      await endpoints.generateReport({
        title: `Upsell Intelligence Report — ${new Date().toLocaleDateString()}`,
        report_type: 'upsell_summary',
      })
      toast.show('Report generated.')
      list.refetch()
    } catch (err) { toast.show(readError(err), 'error') } finally { setGenerating(false) }
  }

  async function download(id, format) {
    setDownloadingId(`${id}-${format}`)
    try {
      await downloadFile(`/reports/${id}/download?format=${format}`,
        `upsell_report_${id}.${format === 'excel' ? 'xlsx' : 'pdf'}`)
    } catch (err) { toast.show(readError(err), 'error') } finally { setDownloadingId(null) }
  }

  if (summary.loading) return <Loading label="Building report summary…" className="py-24" />
  if (summary.error) return <ErrorState message={summary.error} onRetry={summary.refetch} className="py-24" />

  const s = summary.data
  const totals = s.totals
  const out = s.outreach
  const perf = s.model_performance

  return (
    <div>
      <PageHeader
        title="Reports & Alerts"
        subtitle="Portfolio, outreach and model health in one place."
      >
        {can('reports:generate') && (
          <button type="button" className="btn-primary btn-sm" onClick={generate} disabled={generating}>
            {generating ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <FileDown className="h-3.5 w-3.5" />}
            Generate report
          </button>
        )}
      </PageHeader>

      {/* --------------------------------------------------------- alerts */}
      <Card title="Alert centre" subtitle="Computed live from the database" className="mb-4"
            action={<span className="badge bg-slate-100 text-slate-600">
              <Bell className="h-3 w-3" aria-hidden="true" /> {alerts.data?.count ?? 0}
            </span>}>
        {alerts.loading ? <Loading className="py-6" /> :
         !alerts.data?.alerts?.length ? (
           <EmptyState title="Nothing needs attention" message="No open alerts right now." />
         ) : (
          <ul className="space-y-2">
            {alerts.data.alerts.map((alert, i) => {
              const style = ALERT_STYLE[alert.level] || ALERT_STYLE.info
              const Icon = style.Icon
              return (
                <li key={i}>
                  <button type="button" onClick={() => alert.link && navigate(alert.link)}
                          className={`flex w-full items-start gap-2.5 rounded-md border px-3.5 py-2.5 text-left ${style.cls}`}>
                    <Icon className={`h-4 w-4 mt-0.5 shrink-0 ${style.text}`} aria-hidden="true" />
                    <span className="min-w-0">
                      <span className={`block text-sm font-medium ${style.text}`}>{alert.title}</span>
                      <span className="block text-xs text-slate-600 mt-0.5">{alert.message}</span>
                    </span>
                    <span className="ml-auto shrink-0 badge bg-white/70 text-slate-600 capitalize">
                      {alert.level}
                    </span>
                  </button>
                </li>
              )
            })}
          </ul>
        )}
      </Card>

      {/* -------------------------------------------------------- portfolio */}
      <div className="grid grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-3 sm:gap-4 mb-4">
        <KpiCard label="Customers analysed" value={totals.total_customers_analysed} />
        <KpiCard label="Upsell opportunities" value={totals.upsell_opportunities} tone="brand" />
        <KpiCard label="High priority" value={totals.high_priority} tone="brand" />
        <KpiCard label="Medium priority" value={totals.medium_priority} />
        <KpiCard label="Retention risk" value={totals.retention_risk} tone="warning" />
        <KpiCard label="Avg probability" value={pct(totals.average_upsell_probability, 1)} format={false} />
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Top segments">
          <HorizontalBarChart
            data={(s.top_segments || []).map((r) => ({ name: r.segment, value: r.count }))}
          />
        </Card>
        <Card title="Top recommended offers">
          <HorizontalBarChart
            data={(s.top_offers || []).map((r) => ({ name: r.offer, value: r.count }))}
          />
        </Card>
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card title="Outreach performance">
          <dl className="grid grid-cols-2 gap-3">
            {[
              ['Contacted', out.contacted], ['Interested', out.interested],
              ['Accepted', out.accepted], ['Rejected', out.rejected],
              ['Follow-up required', out.follow_up_required], ['Not reachable', out.not_reachable],
            ].map(([label, value]) => (
              <div key={label} className="rounded-md bg-slate-50 px-3 py-2">
                <dt className="text-xs text-slate-500">{label}</dt>
                <dd className="text-lg font-semibold text-slate-900 tabular-nums">{num(value)}</dd>
              </div>
            ))}
          </dl>
          <p className="mt-3 text-sm text-slate-600">
            Conversion rate:{' '}
            <span className="font-semibold text-slate-900">{out.conversion_rate}%</span>
            <span className="text-slate-400"> (accepted / contacted)</span>
          </p>
        </Card>

        <Card title="Model performance"
              subtitle={`${perf.algorithm} v${perf.version} — both targets shown`}>
          <div className="table-wrap">
            <table className="tbl">
              <thead>
                <tr>
                  <th scope="col">Metric</th>
                  <th scope="col" className="text-right">Upsell</th>
                  <th scope="col" className="text-right">Retention</th>
                </tr>
              </thead>
              <tbody>
                {['pr_auc', 'roc_auc', 'f1', 'precision', 'recall', 'accuracy'].map((key) => (
                  <tr key={key}>
                    <td className="text-xs uppercase text-slate-500">{key.replace('_', '-')}</td>
                    <td className="text-right tabular-nums">
                      {perf.upsell?.[key] == null ? '—' : Number(perf.upsell[key]).toFixed(4)}
                    </td>
                    <td className="text-right tabular-nums font-medium">
                      {perf.retention?.[key] == null ? '—' : Number(perf.retention[key]).toFixed(4)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {perf.note && (
            <p className="mt-3 text-xs leading-relaxed text-slate-500 border-t border-slate-100 pt-3">
              {perf.note}
            </p>
          )}
        </Card>
      </div>

      {/* ------------------------------------------------------ saved reports */}
      <Card title="Generated reports" subtitle="Download as PDF or Excel" className="mt-4" bodyClass="">
        {list.loading ? <Loading /> :
         !list.data?.reports?.length ? (
           <EmptyState title="No reports yet" icon={FileDown}
                       message="Press Generate report to create the first one." />
         ) : (
          <div className="table-wrap">
            <table className="tbl">
              <thead>
                <tr>
                  <th scope="col">Report</th>
                  <th scope="col">Type</th>
                  <th scope="col">Generated by</th>
                  <th scope="col">Created</th>
                  <th scope="col" className="text-right">High priority</th>
                  <th scope="col" className="text-right">Download</th>
                </tr>
              </thead>
              <tbody>
                {list.data.reports.map((r) => (
                  <tr key={r.id}>
                    <td className="font-medium text-slate-800">{r.title}</td>
                    <td className="text-xs text-slate-600">{r.report_type.replace(/_/g, ' ')}</td>
                    <td className="text-xs text-slate-600">{r.generated_by}</td>
                    <td className="text-xs text-slate-500 whitespace-nowrap">{dateTime(r.created_at)}</td>
                    <td className="text-right tabular-nums">{num(r.high_priority)}</td>
                    <td className="text-right">
                      <span className="inline-flex gap-1">
                        <button type="button" className="btn-secondary btn-sm"
                                disabled={downloadingId === `${r.id}-pdf`}
                                onClick={() => download(r.id, 'pdf')}>
                          {downloadingId === `${r.id}-pdf`
                            ? <Loader2 className="h-3 w-3 animate-spin" />
                            : <FileDown className="h-3 w-3" />} PDF
                        </button>
                        <button type="button" className="btn-secondary btn-sm"
                                disabled={downloadingId === `${r.id}-excel`}
                                onClick={() => download(r.id, 'excel')}>
                          {downloadingId === `${r.id}-excel`
                            ? <Loader2 className="h-3 w-3 animate-spin" />
                            : <FileSpreadsheet className="h-3 w-3" />} Excel
                        </button>
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Toast toast={toast.toast} onDismiss={toast.dismiss} />
    </div>
  )
}
