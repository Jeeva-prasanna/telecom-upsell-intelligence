import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import {
  ArrowLeft, CalendarClock, CheckCircle2, Clock, Loader2, PhoneCall, PhoneOff,
  RefreshCw, ShieldCheck, ThumbsDown, ThumbsUp,
} from 'lucide-react'
import PredictionPanel from '../components/PredictionPanel'
import { HorizontalBarChart } from '../components/charts'
import { seriesColor } from '../components/charts/palette'
import {
  Card, EmptyState, ErrorState, Loading, Modal, PageHeader, StatusBadge,
  Toast, useToast,
} from '../components/ui'
import { useApi } from '../hooks/useApi'
import { endpoints, readError } from '../services/api'
import { useAuth } from '../context/AuthContext'
import { dateTime, money, num, pct } from '../utils/format'

const OUTCOMES = [
  { value: 'Interested', label: 'Interested', icon: ThumbsUp },
  { value: 'Accepted', label: 'Accepted offer', icon: CheckCircle2 },
  { value: 'Rejected', label: 'Rejected', icon: ThumbsDown },
  { value: 'Not Reachable', label: 'Not reachable', icon: PhoneOff },
  { value: 'Call Back Later', label: 'Call back later', icon: Clock },
  { value: 'Already Has Similar Plan', label: 'Already has a similar plan', icon: ShieldCheck },
  { value: 'Not Eligible', label: 'Not eligible', icon: PhoneOff },
  { value: 'Retention Required', label: 'Retention required', icon: ShieldCheck },
]

function ContactBadge({ contact }) {
  const safe = contact?.can_contact
  return (
    <div className={`rounded-md border px-3.5 py-3 ${
      safe ? 'border-emerald-200 bg-emerald-50' : 'border-amber-200 bg-amber-50'}`}>
      <p className={`flex items-center gap-1.5 text-sm font-semibold ${
        safe ? 'text-emerald-800' : 'text-amber-800'}`}>
        {safe ? <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
              : <Clock className="h-4 w-4" aria-hidden="true" />}
        {contact?.state || 'Contact Safe'}
      </p>
      <p className="mt-1 text-xs text-slate-600">{contact?.message}</p>
      <dl className="mt-2 grid grid-cols-2 gap-x-3 gap-y-1 text-[11px]">
        <dt className="text-slate-500">Contacts to date</dt>
        <dd className="text-slate-800 font-medium text-right">{contact?.contact_count ?? 0}</dd>
        <dt className="text-slate-500">Last result</dt>
        <dd className="text-slate-800 font-medium text-right">{contact?.last_contact_result || '—'}</dd>
        <dt className="text-slate-500">Next allowed</dt>
        <dd className="text-slate-800 font-medium text-right">
          {contact?.next_allowed_contact_date ? dateTime(contact.next_allowed_contact_date).split(',')[0] : 'Now'}
        </dd>
      </dl>
    </div>
  )
}

function OutreachModal({ open, onClose, customerId, offer, canOverride, blocked, onDone }) {
  const [outcome, setOutcome] = useState('Interested')
  const [notes, setNotes] = useState('')
  const [channel, setChannel] = useState('Call')
  const [followupDate, setFollowupDate] = useState('')
  const [override, setOverride] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function submit() {
    setBusy(true); setError('')
    try {
      await endpoints.recordOutreach({
        customer_id: customerId, outcome, channel, notes,
        offer_presented: offer || '',
        followup_date: followupDate || null,
        override_cooldown: override,
      })
      onDone(`Recorded '${outcome}'.`)
      onClose()
      setNotes(''); setFollowupDate(''); setOverride(false)
    } catch (err) { setError(readError(err)) } finally { setBusy(false) }
  }

  return (
    <Modal
      open={open} onClose={onClose} title="Record outreach outcome"
      footer={
        <>
          <button type="button" className="btn-secondary" onClick={onClose} disabled={busy}>Cancel</button>
          <button type="button" className="btn-primary" onClick={submit} disabled={busy}>
            {busy && <Loader2 className="h-3.5 w-3.5 animate-spin" />} Save outcome
          </button>
        </>
      }
    >
      <div className="space-y-3">
        {blocked && (
          <div className="rounded-md border border-amber-200 bg-amber-50 px-3 py-2">
            <p className="text-xs text-amber-800">
              This customer is inside a contact cooldown.
              {canOverride
                ? ' As a manager you can override it, but do so sparingly.'
                : ' Only a manager or administrator can override this.'}
            </p>
            {canOverride && (
              <label className="mt-2 flex items-center gap-2 text-xs text-amber-900">
                <input type="checkbox" checked={override} onChange={(e) => setOverride(e.target.checked)}
                       className="rounded border-amber-300 text-amber-600" />
                Override the cooldown for this contact
              </label>
            )}
          </div>
        )}

        <div>
          <label htmlFor="outcome" className="label">Outcome <span className="text-red-500">*</span></label>
          <select id="outcome" className="input" value={outcome} onChange={(e) => setOutcome(e.target.value)}>
            {OUTCOMES.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
          </select>
        </div>

        <div>
          <label htmlFor="channel" className="label">Channel</label>
          <select id="channel" className="input" value={channel} onChange={(e) => setChannel(e.target.value)}>
            {['Call', 'SMS', 'Email', 'WhatsApp', 'In-Store'].map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
        </div>

        {offer && (
          <div>
            <span className="label">Offer presented</span>
            <p className="text-sm text-slate-700 rounded-md bg-slate-50 px-3 py-2">{offer}</p>
          </div>
        )}

        <div>
          <label htmlFor="followup" className="label">Schedule a follow-up (optional)</label>
          <input id="followup" type="date" className="input" value={followupDate}
                 min={new Date().toISOString().slice(0, 10)}
                 onChange={(e) => setFollowupDate(e.target.value)} />
        </div>

        <div>
          <label htmlFor="notes" className="label">Notes</label>
          <textarea id="notes" rows={3} className="input" maxLength={2000} value={notes}
                    placeholder="What did the customer say?"
                    onChange={(e) => setNotes(e.target.value)} />
          <p className="help">{notes.length}/2000</p>
        </div>

        {error && <p className="error-text" role="alert">{error}</p>}
      </div>
    </Modal>
  )
}

export default function CustomerDetail() {
  const { customerId } = useParams()
  const navigate = useNavigate()
  const { user, can } = useAuth()
  const toast = useToast()
  const [modalOpen, setModalOpen] = useState(false)
  const [rescoring, setRescoring] = useState(false)

  const { data, loading, error, refetch } = useApi(
    () => endpoints.customer(customerId), [customerId])

  async function rescore() {
    setRescoring(true)
    try {
      await endpoints.predictStored(customerId, true)
      toast.show('Customer re-scored with the current model.')
      refetch()
    } catch (err) { toast.show(readError(err), 'error') } finally { setRescoring(false) }
  }

  if (loading) return <Loading label="Loading customer…" className="py-24" />
  if (error) return <ErrorState message={error} onRetry={refetch} className="py-24" />
  if (!data) return <EmptyState title="Customer not found" />

  const { profile, prediction, contact, outreach_history: history,
          followups, usage_breakdown: usage, peer_comparison: peers } = data
  const canOverride = ['admin', 'manager'].includes(user?.role)

  return (
    <div>
      <button type="button" onClick={() => navigate(-1)} className="btn-ghost btn-sm mb-3 -ml-2">
        <ArrowLeft className="h-3.5 w-3.5" /> Back
      </button>

      <PageHeader
        title={profile.customer_id}
        subtitle={`${profile.segment} · ${profile.phone_masked} · Area ${profile.area_code}`}
      >
        <button type="button" className="btn-secondary btn-sm" onClick={rescore} disabled={rescoring}>
          {rescoring ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
          Re-score
        </button>
        {can('outreach:record') && (
          <button
            type="button"
            className={contact?.can_contact ? 'btn-primary btn-sm' : 'btn-secondary btn-sm'}
            onClick={() => setModalOpen(true)}
          >
            <PhoneCall className="h-3.5 w-3.5" />
            {contact?.can_contact ? 'Contact & record outcome' : 'Record outcome (in cooldown)'}
          </button>
        )}
      </PageHeader>

      <div className="grid gap-4 xl:grid-cols-3">
        {/* ------------------------------------------------ left column */}
        <div className="space-y-4">
          <Card title="Customer summary">
            <dl className="grid grid-cols-2 gap-x-4 gap-y-2.5 text-sm">
              {[
                ['Tenure', profile.tenure_label],
                ['Account length', `${profile.account_length} months`],
                ['Current plan', profile.current_plan],
                ['Monthly usage', `${num(profile.total_mins, 0)} mins`],
                ['Monthly spend', money(profile.total_charge)],
                ['Total calls', num(profile.total_calls)],
                ['Avg call length', `${num(profile.avg_mins_per_call, 2)} mins`],
                ['International share', pct(profile.intl_usage_ratio, 1)],
                ['Service calls', profile.custserv_calls],
                ['Voicemail messages', profile.vmail_message],
              ].map(([label, value]) => (
                <div key={label}>
                  <dt className="text-xs text-slate-500">{label}</dt>
                  <dd className="font-medium text-slate-900">{value}</dd>
                </div>
              ))}
            </dl>
          </Card>

          <Card title="Contact fatigue protection"
                subtitle="Stops the same customer being called again and again">
            <ContactBadge contact={contact} />
          </Card>

          <Card title="Usage breakdown" subtitle="Minutes by time of day">
            <HorizontalBarChart
              data={usage.map((u) => ({ name: u.period, value: Math.round(u.minutes) }))}
              unit=" min"
            />
          </Card>

          <Card title="Compared with the average customer">
            <ul className="space-y-2.5">
              {peers.map((row) => {
                const ratio = row.average ? row.customer / row.average : 1
                const width = Math.min(Math.max(ratio * 50, 4), 100)
                return (
                  <li key={row.metric}>
                    <div className="flex items-baseline justify-between text-xs">
                      <span className="text-slate-600">{row.metric}</span>
                      <span className="tabular-nums">
                        <span className="font-medium text-slate-900">{num(row.customer, 1)}</span>
                        <span className="text-slate-400"> vs {num(row.average, 1)} avg</span>
                      </span>
                    </div>
                    <div className="mt-1 h-1.5 w-full rounded-full bg-slate-100 overflow-hidden">
                      <div className="h-full rounded-full"
                           style={{ width: `${width}%`, background: seriesColor(0) }} />
                    </div>
                  </li>
                )
              })}
            </ul>
          </Card>
        </div>

        {/* ----------------------------------------------- right columns */}
        <div className="xl:col-span-2 space-y-4">
          {prediction ? (
            <PredictionPanel result={prediction} compact />
          ) : (
            <Card>
              <EmptyState
                title="Not scored yet"
                message="This customer has no current prediction. Press Re-score to run the model."
                action={<button type="button" className="btn-primary btn-sm" onClick={rescore}>Re-score now</button>}
              />
            </Card>
          )}

          {followups?.length > 0 && (
            <Card title="Scheduled follow-ups">
              <ul className="space-y-2">
                {followups.map((f) => (
                  <li key={f.id} className={`flex items-center justify-between gap-3 rounded-md border px-3 py-2 ${
                    f.overdue ? 'border-amber-200 bg-amber-50' : 'border-slate-200'}`}>
                    <span className="flex items-center gap-2 text-sm text-slate-700">
                      <CalendarClock className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
                      {f.reason}
                    </span>
                    <span className={`text-xs ${f.overdue ? 'text-amber-800 font-medium' : 'text-slate-500'}`}>
                      {new Date(f.due_date).toLocaleDateString()} {f.completed ? '· done' : f.overdue ? '· overdue' : ''}
                    </span>
                  </li>
                ))}
              </ul>
            </Card>
          )}
          {can('outreach:record') && (
            <Card title="Employee actions" subtitle="Record what happened after you contacted this customer">
              <div className="flex flex-wrap gap-2">
                {OUTCOMES.slice(0, 5).map(({ value, label, icon: Icon }) => (
                  <button key={value} type="button" className="btn-secondary btn-sm"
                          onClick={() => setModalOpen(true)}>
                    <Icon className="h-3.5 w-3.5" aria-hidden="true" /> {label}
                  </button>
                ))}
              </div>
              <p className="mt-2 text-xs text-slate-500">
                Every outcome is written to the audit trail with your name and the model
                version that produced the recommendation.
              </p>
            </Card>
          )}

          <p className="text-xs text-slate-400">
            Need the full book? <Link to="/explorer" className="link">Back to Customer Explorer</Link>
          </p>
        </div>
      </div>
      <OutreachModal
        open={modalOpen} onClose={() => setModalOpen(false)}
        customerId={profile.customer_id}
        offer={prediction?.recommended_offer}
        canOverride={canOverride}
        blocked={!contact?.can_contact}
        onDone={(message) => { toast.show(message); refetch() }}
      />
      <Toast toast={toast.toast} onDismiss={toast.dismiss} />
    </div>
  )
}
