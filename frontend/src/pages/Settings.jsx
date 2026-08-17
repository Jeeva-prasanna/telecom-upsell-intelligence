import { useEffect, useState } from 'react'
import { Loader2, Save, ShieldCheck, UserPlus } from 'lucide-react'
import {
  Card, ConfirmDialog, EmptyState, ErrorState, Loading, PageHeader, TableSkeleton,
  Toast, useToast,
} from '../components/ui'
import { useApi } from '../hooks/useApi'
import { endpoints, readError } from '../services/api'
import { dateTime } from '../utils/format'

const ROLE_LABEL = {
  admin: 'Administrator', analyst: 'Data Analyst',
  employee: 'Outreach Employee', manager: 'Manager',
}

/* --------------------------------------------------- opportunity weights */
function WeightEditor({ rules, onSaved }) {
  const stored = rules?.find((r) => r.key === 'opportunity_weights')?.value
  const [weights, setWeights] = useState(stored || {})
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const toast = useToast()

  useEffect(() => { if (stored) setWeights(stored) }, [JSON.stringify(stored)])

  const total = Object.values(weights).reduce((sum, v) => sum + Number(v || 0), 0)
  const valid = Math.abs(total - 1) < 0.01

  async function save() {
    setBusy(true); setError('')
    try {
      await endpoints.updateRule({ key: 'opportunity_weights', value: weights })
      toast.show('Weights saved. New scoring runs will use them.')
      onSaved?.()
    } catch (err) { setError(readError(err)) } finally { setBusy(false) }
  }

  if (!stored) return <EmptyState title="No scoring rules found" />

  return (
    <>
      <p className="text-xs text-slate-500 mb-3">
        These weights control the Customer Opportunity Score — which decides the order of
        the call queue. They live in the backend, not in the React UI, so changing them
        here changes the API for everyone. Weights must sum to 1.00.
      </p>
      <div className="space-y-3">
        {Object.entries(weights).map(([key, value]) => (
          <div key={key}>
            <div className="flex items-center justify-between">
              <label htmlFor={`w-${key}`} className="label mb-0 capitalize">
                {key.replace(/_/g, ' ')}
              </label>
              <span className="text-xs font-medium tabular-nums text-slate-700">
                {Number(value).toFixed(2)}
              </span>
            </div>
            <input
              id={`w-${key}`} type="range" min="0" max="1" step="0.05" value={value}
              onChange={(e) => setWeights((w) => ({ ...w, [key]: Number(e.target.value) }))}
              className="mt-1 w-full accent-brand-500"
            />
          </div>
        ))}
      </div>

      <div className={`mt-4 flex items-center justify-between rounded-md px-3 py-2 ${
        valid ? 'bg-emerald-50 text-emerald-800' : 'bg-amber-50 text-amber-800'}`}>
        <span className="text-xs">Total weight</span>
        <span className="text-sm font-semibold tabular-nums">{total.toFixed(2)}</span>
      </div>
      {!valid && <p className="error-text">Weights must sum to 1.00 before saving.</p>}
      {error && <p className="error-text" role="alert">{error}</p>}

      <button type="button" className="btn-primary btn-sm mt-3" onClick={save} disabled={busy || !valid}>
        {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Save className="h-3.5 w-3.5" />}
        Save weights
      </button>
      <Toast toast={toast.toast} onDismiss={toast.dismiss} />
    </>
  )
}

/* -------------------------------------------------------------- user admin */
function Users() {
  const toast = useToast()
  const { data, loading, error, refetch } = useApi(endpoints.users, [])
  const [form, setForm] = useState({ username: '', email: '', full_name: '', password: '', role: 'employee' })
  const [busy, setBusy] = useState(false)
  const [formError, setFormError] = useState('')
  const [confirm, setConfirm] = useState(null)

  async function create(event) {
    event.preventDefault()
    setBusy(true); setFormError('')
    try {
      await endpoints.createUser(form)
      toast.show(`Created ${form.username}.`)
      setForm({ username: '', email: '', full_name: '', password: '', role: 'employee' })
      refetch()
    } catch (err) { setFormError(readError(err)) } finally { setBusy(false) }
  }

  async function toggle() {
    if (!confirm) return
    setBusy(true)
    try {
      const { data: res } = await endpoints.setUserStatus(confirm.id, !confirm.is_active)
      toast.show(res.message)
      refetch()
    } catch (err) { toast.show(readError(err), 'error') } finally { setBusy(false); setConfirm(null) }
  }

  return (
    <div className="grid gap-4 lg:grid-cols-3">
      <Card title="Add a user" subtitle="Role determines what they can see and do">
        <form onSubmit={create} className="space-y-3" noValidate>
          {[
            ['username', 'Username', 'text'],
            ['full_name', 'Full name', 'text'],
            ['email', 'Email', 'email'],
            ['password', 'Password', 'password'],
          ].map(([name, label, type]) => (
            <div key={name}>
              <label htmlFor={`u-${name}`} className="label">
                {label}{name !== 'full_name' && <span className="text-red-500"> *</span>}
              </label>
              <input
                id={`u-${name}`} type={type} className="input"
                value={form[name]} required={name !== 'full_name'}
                minLength={name === 'password' ? 8 : undefined}
                onChange={(e) => setForm((f) => ({ ...f, [name]: e.target.value }))}
              />
              {name === 'password' && (
                <p className="help">At least 8 characters, mixing letters with numbers or symbols.</p>
              )}
            </div>
          ))}
          <div>
            <label htmlFor="u-role" className="label">Role <span className="text-red-500">*</span></label>
            <select id="u-role" className="input" value={form.role}
                    onChange={(e) => setForm((f) => ({ ...f, role: e.target.value }))}>
              {Object.entries(ROLE_LABEL).map(([value, label]) => (
                <option key={value} value={value}>{label}</option>
              ))}
            </select>
          </div>
          {formError && <p className="error-text" role="alert">{formError}</p>}
          <button type="submit" className="btn-primary w-full" disabled={busy}>
            {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <UserPlus className="h-4 w-4" />}
            Create user
          </button>
        </form>
      </Card>

      <Card title="Users" className="lg:col-span-2" bodyClass="">
        {loading ? <TableSkeleton rows={5} cols={5} /> :
         error ? <ErrorState message={error} onRetry={refetch} /> : (
          <div className="table-wrap">
            <table className="tbl">
              <thead>
                <tr>
                  <th scope="col">User</th>
                  <th scope="col">Role</th>
                  <th scope="col">Last login</th>
                  <th scope="col">Status</th>
                  <th scope="col" className="text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {(data || []).map((u) => (
                  <tr key={u.id}>
                    <td>
                      <p className="font-medium text-slate-800">{u.full_name || u.username}</p>
                      <p className="text-xs text-slate-400">{u.email}</p>
                    </td>
                    <td className="text-xs text-slate-600">{ROLE_LABEL[u.role] || u.role}</td>
                    <td className="text-xs text-slate-500 whitespace-nowrap">
                      {u.last_login ? dateTime(u.last_login) : 'Never'}
                    </td>
                    <td>
                      <span className={`badge ${u.is_active
                        ? 'bg-emerald-50 text-emerald-800' : 'bg-slate-100 text-slate-600'}`}>
                        {u.is_active ? 'Active' : 'Deactivated'}
                      </span>
                    </td>
                    <td className="text-right">
                      <button type="button" className="btn-secondary btn-sm" onClick={() => setConfirm(u)}>
                        {u.is_active ? 'Deactivate' : 'Reactivate'}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <ConfirmDialog
        open={!!confirm}
        title={confirm?.is_active ? 'Deactivate user?' : 'Reactivate user?'}
        message={confirm?.is_active
          ? `${confirm?.username} will be signed out and unable to log in until reactivated.`
          : `${confirm?.username} will be able to sign in again.`}
        confirmLabel={confirm?.is_active ? 'Deactivate' : 'Reactivate'}
        tone={confirm?.is_active ? 'danger' : 'primary'}
        onConfirm={toggle} onCancel={() => setConfirm(null)} busy={busy}
      />
      <Toast toast={toast.toast} onDismiss={toast.dismiss} />
    </div>
  )
}

/* -------------------------------------------------------------- audit log */
function Audit() {
  const [page, setPage] = useState(1)
  const { data, loading, error, refetch } = useApi(
    () => endpoints.audit({ page, page_size: 50 }), [page])

  if (loading) return <TableSkeleton rows={8} cols={5} />
  if (error) return <ErrorState message={error} onRetry={refetch} />
  if (!data?.items?.length) return <EmptyState title="No audit entries yet" />

  return (
    <>
      <div className="table-wrap">
        <table className="tbl">
          <thead>
            <tr>
              <th scope="col">When</th>
              <th scope="col">User</th>
              <th scope="col">Action</th>
              <th scope="col">Entity</th>
              <th scope="col">Detail</th>
            </tr>
          </thead>
          <tbody>
            {data.items.map((row) => (
              <tr key={row.id}>
                <td className="text-xs text-slate-500 whitespace-nowrap">{dateTime(row.created_at)}</td>
                <td className="text-xs font-medium text-slate-800">{row.username}</td>
                <td><span className="badge bg-slate-100 text-slate-700">{row.action}</span></td>
                <td className="text-xs text-slate-600">
                  {row.entity_type}{row.entity_id ? ` · ${row.entity_id}` : ''}
                </td>
                <td className="text-xs text-slate-500 font-mono max-w-md truncate">
                  {JSON.stringify(row.detail)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="flex items-center justify-between px-4 py-3 border-t border-slate-200">
        <p className="text-xs text-slate-500">{data.total.toLocaleString()} entries</p>
        <div className="flex gap-1">
          <button type="button" className="btn-secondary btn-sm" disabled={page <= 1}
                  onClick={() => setPage((p) => p - 1)}>Previous</button>
          <button type="button" className="btn-secondary btn-sm"
                  disabled={page * 50 >= data.total} onClick={() => setPage((p) => p + 1)}>Next</button>
        </div>
      </div>
    </>
  )
}

/* ------------------------------------------------------------------- page */
export default function Settings() {
  const [tab, setTab] = useState('rules')
  const rules = useApi(endpoints.rules, [])

  const tabs = [
    { key: 'rules', label: 'Scoring rules' },
    { key: 'users', label: 'Users & roles' },
    { key: 'audit', label: 'Audit log' },
  ]

  return (
    <div>
      <PageHeader title="Settings" subtitle="Scoring configuration, user management and the audit trail." />

      <div className="mb-4 flex gap-1 border-b border-slate-200 overflow-x-auto" role="tablist">
        {tabs.map(({ key, label }) => (
          <button key={key} type="button" role="tab" aria-selected={tab === key}
                  onClick={() => setTab(key)}
                  className={`whitespace-nowrap px-3.5 py-2 text-sm font-medium border-b-2 -mb-px transition-colors ${
                    tab === key ? 'border-brand-500 text-brand-700'
                      : 'border-transparent text-slate-500 hover:text-slate-700'}`}>
            {label}
          </button>
        ))}
      </div>

      {tab === 'rules' && (
        <div className="grid gap-4 lg:grid-cols-2">
          <Card title="Opportunity score weights" subtitle="Configurable in the backend, applied immediately">
            {rules.loading ? <Loading /> :
             rules.error ? <ErrorState message={rules.error} onRetry={rules.refetch} /> :
             <WeightEditor rules={rules.data?.rules} onSaved={rules.refetch} />}
          </Card>

          <Card title="All business rules" subtitle="Read-only view of every tunable value">
            {rules.loading ? <Loading /> : (
              <div className="space-y-3 max-h-[32rem] overflow-y-auto">
                {(rules.data?.rules || []).map((rule) => (
                  <details key={rule.key} className="rounded-md border border-slate-200">
                    <summary className="cursor-pointer px-3 py-2 text-sm font-medium text-slate-800">
                      {rule.key.replace(/_/g, ' ')}
                    </summary>
                    <div className="px-3 pb-3">
                      <p className="text-xs text-slate-500 mb-1.5">{rule.description}</p>
                      <pre className="overflow-x-auto rounded bg-slate-50 p-2 text-[11px] text-slate-700">
                        {JSON.stringify(rule.value, null, 2)}
                      </pre>
                    </div>
                  </details>
                ))}
              </div>
            )}
          </Card>
        </div>
      )}

      {tab === 'users' && <Users />}

      {tab === 'audit' && (
        <Card title="Audit log" subtitle="Every login, prediction, outreach and configuration change"
              bodyClass="" action={<ShieldCheck className="h-4 w-4 text-slate-400" />}>
          <Audit />
        </Card>
      )}
    </div>
  )
}
