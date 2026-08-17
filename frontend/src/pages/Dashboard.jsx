import { useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  AlertTriangle, CheckCircle2, Clock, Info, PhoneCall, ShieldAlert,
  Target, TrendingUp, UserCheck, Users,
} from 'lucide-react'
import {
  DonutChart, HistogramChart, HorizontalBarChart,
} from '../components/charts'
import { PRIORITY_COLORS, RETENTION_COLORS, seriesColor } from '../components/charts/palette'
import KpiCard from '../components/ui/KpiCard'
import { Card, ErrorState, Loading, PageHeader } from '../components/ui'
import { useApi } from '../hooks/useApi'
import { endpoints } from '../services/api'
import { subscribeToDatasetUpdates } from '../services/datasetSync'
import { num, pct } from '../utils/format'

const ALERT_STYLE = {
  high: { cls: 'border-red-200 bg-red-50', text: 'text-red-800', Icon: ShieldAlert },
  warning: { cls: 'border-amber-200 bg-amber-50', text: 'text-amber-800', Icon: AlertTriangle },
  info: { cls: 'border-slate-200 bg-slate-50', text: 'text-slate-700', Icon: Info },
}

export default function Dashboard() {
  const navigate = useNavigate()
  const summary = useApi(endpoints.dashboardSummary, [])
  const priority = useApi(endpoints.priorityDistribution, [])
  const probability = useApi(endpoints.probabilityDistribution, [])
  const segments = useApi(endpoints.dashboardSegments, [])
  const tracks = useApi(endpoints.engagementTrack, [])
  const offers = useApi(endpoints.dashboardOffers, [])
  const alerts = useApi(endpoints.alerts, [])

  // A successful bulk upload commits its rows first, then emits this event.
  // Refreshing here keeps an already-open dashboard in sync without a browser
  // refresh or any layout change.
  useEffect(() => {
    const refreshDashboard = () => {
      summary.refetch()
      priority.refetch()
      probability.refetch()
      segments.refetch()
      tracks.refetch()
      offers.refetch()
      alerts.refetch()
    }
    return subscribeToDatasetUpdates(refreshDashboard)
  }, [summary.refetch, priority.refetch, probability.refetch, segments.refetch,
    tracks.refetch, offers.refetch, alerts.refetch])

  const s = summary.data
  if (summary.error) {
    return <ErrorState message={summary.error} onRetry={summary.refetch} className="py-20" />
  }

  const retentionData = [
    { name: 'Safe to upsell', value: (s?.total_customers || 0) - (s?.retention_risk || 0) },
    { name: 'Retention risk', value: s?.retention_risk || 0 },
  ]

  return (
    <div>
      <PageHeader
        title="Upsell Intelligence Dashboard"
        subtitle="Every number below is computed live from the scored customer database."
      >
        <button type="button" className="btn-secondary btn-sm" onClick={() => navigate('/outreach')}>
          <Target className="h-3.5 w-3.5" /> Open team analysis
        </button>
        <button type="button" className="btn-primary btn-sm" onClick={() => navigate('/prediction')}>
          Run a prediction
        </button>
      </PageHeader>

      {/* --------------------------------------------------------------- KPIs */}
      <div className="grid grid-cols-2 lg:grid-cols-3 xl:grid-cols-5 gap-3 sm:gap-4">
        <KpiCard label="Total customers" value={s?.total_customers} icon={Users}
                 loading={summary.loading} to="/explorer" />
        <KpiCard label="Upsell opportunities" value={s?.upsell_opportunities} icon={TrendingUp}
                 tone="brand" loading={summary.loading}
                 sub={s ? `${pct(s.upsell_opportunities / (s.total_customers || 1), 1)} of book` : null}
                 to="/explorer?priority=High" />
        <KpiCard label="High priority" value={s?.high_priority} icon={Target} tone="brand"
                 loading={summary.loading} to="/outreach?priority=High" />
        <KpiCard label="Medium priority" value={s?.medium_priority} loading={summary.loading}
                 to="/outreach?priority=Medium" />
        <KpiCard label="Low priority" value={s?.low_priority} loading={summary.loading}
                 to="/outreach?priority=Low" />

        <KpiCard label="Avg upsell probability" value={s ? pct(s.average_upsell_probability, 1) : '—'}
                 format={false} loading={summary.loading}
                 sub="Across all scored customers" />
        <KpiCard label="Outreach completed" value={s?.outreach_completed} icon={PhoneCall}
                 loading={summary.loading} to="/outreach?outreach_status=Contacted" />
        <KpiCard label="Interested" value={s?.interested} icon={UserCheck} tone="brand"
                 loading={summary.loading} to="/outreach?outreach_status=Interested" />
        <KpiCard label="Accepted offers" value={s?.accepted_offers} icon={CheckCircle2} tone="good"
                 loading={summary.loading}
                 sub={s ? `${s.conversion_rate}% conversion` : null}
                 to="/outreach?outreach_status=Accepted" />
        <KpiCard label="Follow-ups due" value={s?.followups_due} icon={Clock} tone="warning"
                 loading={summary.loading} to="/outreach?tab=followups" />
      </div>

      {/* ------------------------------------------------------------- charts */}
      <div className="mt-5 grid gap-4 lg:grid-cols-3">
        <Card title="Upsell vs non-upsell"
              subtitle="Model prediction at the 50% decision threshold">
          {priority.loading ? <Loading className="py-16" /> : (
            <DonutChart
              data={priority.data?.prediction || []}
              colors={{ Upsell: seriesColor(0), 'No Upsell': '#cbd5e1' }}
              onSliceClick={(name) => navigate(name === 'Upsell' ? '/explorer?priority=High' : '/explorer')}
            />
          )}
        </Card>

        <Card title="Business priority split"
              subtitle="Who to call first — not the same as the model score">
          {priority.loading ? <Loading className="py-16" /> : (
            <DonutChart
              data={priority.data?.priority || []}
              colors={PRIORITY_COLORS}
              onSliceClick={(name) => navigate(`/outreach?priority=${encodeURIComponent(name)}`)}
            />
          )}
        </Card>

        <Card title="Relationship health"
              subtitle="Customers we should not push an offer at yet">
          {summary.loading ? <Loading className="py-16" /> : (
            <DonutChart
              data={retentionData}
              colors={{ 'Safe to upsell': RETENTION_COLORS['Low Risk'], 'Retention risk': RETENTION_COLORS['High Risk'] }}
              onSliceClick={(name) => navigate(name === 'Retention risk' ? '/outreach?retention=High+Risk' : '/explorer')}
            />
          )}
        </Card>
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card title="Engagement track"
              subtitle="Each track is a different play — click to work that list">
          {tracks.loading ? <Loading className="py-16" /> : (
            <div className="space-y-2">
              {(tracks.data?.tracks || []).map((track) => (
                <button
                  key={track.track}
                  type="button"
                  onClick={() => {
                    const p = new URLSearchParams()
                    if (track.filter?.priority) p.set('priority', track.filter.priority)
                    if (track.filter?.retention) p.set('retention', track.filter.retention)
                    navigate(`/outreach?${p.toString()}`)
                  }}
                  className="flex w-full items-center justify-between gap-3 rounded-md border border-slate-200 px-3.5 py-3 text-left hover:border-brand-300 hover:bg-slate-50"
                >
                  <span className="min-w-0">
                    <span className="block text-sm font-medium text-slate-900">{track.track}</span>
                    <span className="block text-xs text-slate-500 mt-0.5">{track.description}</span>
                  </span>
                  <span className="text-lg font-semibold text-slate-900 tabular-nums shrink-0">
                    {num(track.count)}
                  </span>
                </button>
              ))}
            </div>
          )}
        </Card>
               <Card title="Customer segmentation" subtitle="Click a segment to filter the explorer">
          {segments.loading ? <Loading className="py-16" /> : (
            <HorizontalBarChart
              data={(segments.data?.segments || []).map((s2) => ({ name: s2.segment, value: s2.count }))}
              onBarClick={(row) => navigate(`/explorer?segment=${encodeURIComponent(row.name)}`)}
            />
          )}
        </Card>
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card title="Recommended offers" subtitle="Click an offer to see the customers it fits">
          {offers.loading ? <Loading className="py-16" /> : (
            <HorizontalBarChart
              data={(offers.data?.offers || []).map((o) => ({ name: o.offer, value: o.count }))}
              onBarClick={(row) => navigate(`/explorer?offer=${encodeURIComponent(row.name)}`)}
            />
          )}
        </Card>
      </div>
    </div>
  )
}
