import { useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { CalendarClock, CheckCircle2, Users } from 'lucide-react'
import {
  Card, EmptyState, ErrorState, PageHeader, PriorityBadge, TableSkeleton,
  Toast, useToast,
} from '../components/ui'
import { useApi } from '../hooks/useApi'
import { endpoints, readError } from '../services/api'
import { useAuth } from '../context/AuthContext'
import { dateOnly, num } from '../utils/format'

function FollowUps() {
  const toast = useToast()
  const [busyId, setBusyId] = useState(null)
  const { data, loading, error, refetch } = useApi(() => endpoints.dueFollowups(21), [])

  async function complete(id) {
    setBusyId(id)
    try {
      await endpoints.completeFollowup(id)
      toast.show('Follow-up marked complete.')
      refetch()
    } catch (err) { toast.show(readError(err), 'error') } finally { setBusyId(null) }
  }

  if (loading) return <TableSkeleton rows={5} cols={5} />
  if (error) return <ErrorState message={error} onRetry={refetch} />
  if (!data?.followups?.length) {
    return <EmptyState title="No follow-ups due" icon={CheckCircle2}
                       message="Nothing scheduled in the next three weeks." />
  }

  const overdue = data.followups.filter((f) => f.overdue)
  return (
    <>
      {overdue.length > 0 && (
        <div className="mb-3 rounded-md border border-amber-200 bg-amber-50 px-3.5 py-2.5">
          <p className="text-sm text-amber-800">
            <span className="font-medium">{overdue.length} follow-up{overdue.length > 1 ? 's are' : ' is'} overdue.</span>{' '}
            Overdue follow-ups convert far worse than ones handled on time.
          </p>
        </div>
      )}
      <div className="table-wrap">
        <table className="tbl">
          <thead>
            <tr>
              <th scope="col">Customer</th>
              <th scope="col">Due</th>
              <th scope="col">Reason</th>
              <th scope="col">Priority</th>
              <th scope="col" className="text-right">Opportunity</th>
              <th scope="col">Offer</th>
              <th scope="col" />
            </tr>
          </thead>
          <tbody>
            {data.followups.map((f) => (
              <tr key={f.id} className={f.overdue ? 'bg-amber-50/50' : ''}>
                <td>
                  <Link to={`/customers/${f.customer_id}`} className="link font-medium">{f.customer_id}</Link>
                </td>
                <td className="whitespace-nowrap text-xs">
                  {dateOnly(f.due_date)}
                  <span className={`block ${f.overdue ? 'text-amber-700 font-medium' : 'text-slate-400'}`}>
                    {f.overdue ? `${Math.abs(f.days_until)} days overdue` : `in ${f.days_until} days`}
                  </span>
                </td>
                <td className="text-xs text-slate-600">{f.reason}</td>
                <td><PriorityBadge value={f.priority} /></td>
                <td className="text-right tabular-nums">{num(f.opportunity_score, 1)}</td>
                <td className="text-xs text-slate-600">{f.recommended_offer || '—'}</td>
                <td className="text-right">
                  <button type="button" className="btn-secondary btn-sm" disabled={busyId === f.id}
                          onClick={() => complete(f.id)}>
                    Mark done
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Toast toast={toast.toast} onDismiss={toast.dismiss} />
    </>
  )
}

function TeamPerformance() {
  const { data, loading, error, refetch } = useApi(endpoints.teamPerformance, [])
  if (loading) return <TableSkeleton rows={4} cols={7} />
  if (error) return <ErrorState message={error} onRetry={refetch} />
  if (!data?.team?.length) return <EmptyState title="No outreach recorded yet" icon={Users} />

  return (
    <div className="table-wrap">
      <table className="tbl">
        <thead>
          <tr>
            <th scope="col">Employee</th>
            <th scope="col" className="text-right">Assigned</th>
            <th scope="col" className="text-right">Contacted</th>
            <th scope="col" className="text-right">Interested</th>
            <th scope="col" className="text-right">Accepted</th>
            <th scope="col" className="text-right">Rejected</th>
            <th scope="col" className="text-right">Conversion</th>
          </tr>
        </thead>
        <tbody>
          {data.team.map((row) => (
            <tr key={row.employee_id}>
              <td className="font-medium text-slate-800">{row.employee}</td>
              <td className="text-right tabular-nums">{num(row.customers_assigned)}</td>
              <td className="text-right tabular-nums">{num(row.customers_contacted)}</td>
              <td className="text-right tabular-nums">{num(row.interested)}</td>
              <td className="text-right tabular-nums text-emerald-700 font-medium">{num(row.accepted)}</td>
              <td className="text-right tabular-nums">{num(row.rejected)}</td>
              <td className="text-right tabular-nums font-semibold">{row.conversion_rate}%</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export default function OutreachQueue() {
  const location = useLocation()
  const { can } = useAuth()
  const [tab, setTab] = useState(() =>
    new URLSearchParams(location.search).get('tab') === 'followups' || !can('team:view') ? 'followups' : 'team')

  useEffect(() => {
    const t = new URLSearchParams(location.search).get('tab')
    if (t === 'followups' || (t === 'team' && can('team:view'))) setTab(t)
  }, [location.search, can])

  const tabs = [
    { key: 'followups', label: 'Follow-ups due', icon: CalendarClock },
    ...(can('team:view') ? [{ key: 'team', label: 'Team performance', icon: Users }] : []),
  ]

  return (
    <div>
      <PageHeader
        title="Team Analysis"
      />

      <div className="mb-4 flex gap-1 border-b border-slate-200 overflow-x-auto" role="tablist">
        {tabs.map(({ key, label, icon: Icon }) => (
          <button
            key={key} type="button" role="tab" aria-selected={tab === key}
            onClick={() => setTab(key)}
            className={`flex items-center gap-1.5 whitespace-nowrap px-3.5 py-2 text-sm font-medium border-b-2 -mb-px transition-colors ${
              tab === key ? 'border-brand-500 text-brand-700' : 'border-transparent text-slate-500 hover:text-slate-700'
            }`}
          >
            <Icon className="h-3.5 w-3.5" aria-hidden="true" /> {label}
          </button>
        ))}
      </div>

      {tab === 'followups' && (
        <Card title="Follow-ups due" subtitle="Scheduled call-backs across the next three weeks">
          <FollowUps />
        </Card>
      )}

      {tab === 'team' && (
        <Card title="Team outreach performance" subtitle="Conversion by employee">
          <TeamPerformance />
        </Card>
      )}
    </div>
  )
}
