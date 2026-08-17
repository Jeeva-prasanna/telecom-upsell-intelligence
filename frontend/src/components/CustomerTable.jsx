import { Link } from 'react-router-dom'
import { Users } from 'lucide-react'
import {
  EmptyState, ErrorState, Pagination, PriorityBadge, RetentionBadge,
  StatusBadge, TableSkeleton, Tooltip,
} from './ui'
import { num, relativeDays } from '../utils/format'

/**
 * Shared customer table used by the Explorer and the
 * Contact Priority Queue. One component, three call sites.
 */
export default function CustomerTable({
  result, loading, error, onRetry, page, pageSize, onPage,
  showRank = false, emptyMessage = 'No customers match these filters.',
}) {
  if (loading) return <TableSkeleton rows={8} cols={8} />
  if (error) return <ErrorState message={error} onRetry={onRetry} />
  if (!result?.items?.length) {
    return <EmptyState title="No customers found" message={emptyMessage} icon={Users} />
  }

  return (
    <div>
      <div className="table-wrap">
        <table className="tbl">
          <thead>
            <tr>
              {showRank && <th scope="col" className="w-12">Rank</th>}
              <th scope="col">Customer</th>
              <th scope="col">Segment</th>
              <th scope="col" className="text-right">Opportunity</th>
              <th scope="col">Priority</th>
              <th scope="col" className="min-w-[16rem]">Top reason</th>
              <th scope="col">Recommended action</th>
              <th scope="col">Retention</th>
              <th scope="col">Last contact</th>
              <th scope="col">Status</th>
            </tr>
          </thead>
          <tbody>
            {result.items.map((c) => (
              <tr key={c.customer_id}>
                {showRank && (
                  <td className="text-xs font-medium text-slate-400 tabular-nums">{c.rank}</td>
                )}
                <td>
                  <Link to={`/customers/${c.customer_id}`} className="link font-medium">
                    {c.customer_id}
                  </Link>
                  <p className="text-xs text-slate-400">{c.phone_masked}</p>
                </td>
                <td className="text-slate-600 text-xs">{c.segment}</td>
                <td className="text-right">
                  <span className="tabular-nums font-medium">{num(c.opportunity_score, 1)}</span>
                  <span className="text-slate-400 text-xs">/100</span>
                </td>
                <td><PriorityBadge value={c.priority} /></td>
                <td className="text-xs text-slate-600">
                  {c.top_reason ? (
                    <Tooltip text={c.top_reason}>
                      <span className="line-clamp-2 text-left">{c.top_reason}</span>
                    </Tooltip>
                  ) : <span className="text-slate-400">—</span>}
                </td>
                <td className="text-xs">
                  <p className="font-medium text-slate-800">{c.recommended_offer || '—'}</p>
                  <p className="text-slate-500">{c.recommended_action}</p>
                </td>
                <td><RetentionBadge value={c.retention_status} /></td>
                <td className="text-xs text-slate-600 whitespace-nowrap">
                  {relativeDays(c.last_contact)}
                  {c.contact_count > 0 && (
                    <span className="block text-slate-400">{c.contact_count} contact(s)</span>
                  )}
                </td>
                <td><StatusBadge value={c.outreach_status} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Pagination
        page={page} pages={result.pages} total={result.total}
        pageSize={pageSize} onPage={onPage}
      />
    </div>
  )
}
