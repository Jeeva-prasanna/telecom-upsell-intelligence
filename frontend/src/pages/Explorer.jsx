import { useEffect, useState } from 'react'
import { useLocation } from 'react-router-dom'
import CustomerFilters from '../components/CustomerFilters'
import CustomerTable from '../components/CustomerTable'
import { Card, PageHeader } from '../components/ui'
import { useApi, useDebounced } from '../hooks/useApi'
import { endpoints } from '../services/api'
import { paramsToFilters } from '../utils/format'

const PAGE_SIZE = 25

export default function Explorer() {
  const location = useLocation()
  const freshFilters = () => ({ outreach_status: 'PENDING', ...paramsToFilters(location.search) })
  const [filters, setFilters] = useState(freshFilters)
  const [page, setPage] = useState(1)
  const debouncedSearch = useDebounced(filters.search, 350)

  // Deep links from dashboard tiles arrive as query params.
  useEffect(() => {
    setFilters(freshFilters())
    setPage(1)
  }, [location.search])

  useEffect(() => { setPage(1) }, [debouncedSearch, filters.priority, filters.segment,
    filters.offer, filters.retention, filters.outreach_status, filters.uncontacted_only])

  const options = useApi(endpoints.filterOptions, [])
  const query = { ...filters, search: debouncedSearch, page, page_size: PAGE_SIZE }
  const list = useApi(() => endpoints.customers(query), [JSON.stringify(query)])

  return (
    <div>
      <PageHeader
        title="Customer Explorer"
        subtitle="Search the full customer book and open any record for the detailed profile."
      />

      <Card className="mb-4"><CustomerFilters filters={filters} onChange={setFilters} options={options.data} /></Card>

      <Card
        title={list.data ? `${list.data.total.toLocaleString()} customers` : 'Customers'}
        subtitle="Sorted by opportunity score, highest first"
        bodyClass=""
      >
        <CustomerTable
          result={list.data} loading={list.loading} error={list.error} onRetry={list.refetch}
          page={page} pageSize={PAGE_SIZE} onPage={setPage}
          emptyMessage="Try widening your filters, or clear them to see the full book."
        />
      </Card>
    </div>
  )
}
