import { useState } from 'react'
import { Loader2, RotateCcw, Search, Sparkles, Wand2 } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import PredictionPanel from '../components/PredictionPanel'
import { Card, EmptyState, ErrorState, Loading, PageHeader, Toast, useToast } from '../components/ui'
import { endpoints, readError } from '../services/api'
import { num, pct } from '../utils/format'

/** Field definitions drive both the form layout AND the client-side validation. */
const FIELDS = [
  { group: 'Account', items: [
    { name: 'customer_id', label: 'Customer ID', type: 'text', required: false,
      placeholder: 'Optional — e.g. CUST1024', help: 'Leave blank for an ad-hoc what-if.' },
    { name: 'account_length', label: 'Account length (months)', type: 'number', min: 0, max: 300, required: true },
    { name: 'area_code', label: 'Area code', type: 'select', required: true,
      options: [[408, '408'], [415, '415'], [510, '510']] },
    { name: 'international_plan', label: 'International plan', type: 'select', required: true,
      options: [[0, 'No'], [1, 'Yes']] },
    { name: 'voice_mail_plan', label: 'Voicemail plan', type: 'select', required: true,
      options: [[0, 'No'], [1, 'Yes']] },
    { name: 'vmail_message', label: 'Voicemail messages', type: 'number', min: 0, max: 100, required: true,
      help: 'Must be 0 when there is no voicemail plan.' },
  ]},
  { group: 'Daytime usage', items: [
    { name: 'day_mins', label: 'Day minutes', type: 'number', min: 0, max: 500, step: 0.1, required: true },
    { name: 'day_calls', label: 'Day calls', type: 'number', min: 0, max: 250, required: true },
    { name: 'day_charge', label: 'Day charge (Rs)', type: 'number', min: 0, max: 100, step: 0.01, required: true },
  ]},
  { group: 'Evening usage', items: [
    { name: 'eve_mins', label: 'Evening minutes', type: 'number', min: 0, max: 500, step: 0.1, required: true },
    { name: 'eve_calls', label: 'Evening calls', type: 'number', min: 0, max: 250, required: true },
    { name: 'eve_charge', label: 'Evening charge (Rs)', type: 'number', min: 0, max: 100, step: 0.01, required: true },
  ]},
  { group: 'Night usage', items: [
    { name: 'night_mins', label: 'Night minutes', type: 'number', min: 0, max: 500, step: 0.1, required: true },
    { name: 'night_calls', label: 'Night calls', type: 'number', min: 0, max: 250, required: true },
    { name: 'night_charge', label: 'Night charge (Rs)', type: 'number', min: 0, max: 100, step: 0.01, required: true },
  ]},
  { group: 'International & service', items: [
    { name: 'intl_mins', label: 'International minutes', type: 'number', min: 0, max: 60, step: 0.1, required: true },
    { name: 'intl_calls', label: 'International calls', type: 'number', min: 0, max: 50, required: true },
    { name: 'intl_charge', label: 'International charge (Rs)', type: 'number', min: 0, max: 20, step: 0.01, required: true },
    { name: 'custserv_calls', label: 'Customer service calls', type: 'number', min: 0, max: 20, required: true,
      help: '4 or more triggers a retention check.' },
  ]},
]

const BLANK = {
  customer_id: '', account_length: 128, area_code: 415, international_plan: 0,
  voice_mail_plan: 1, vmail_message: 35,
  day_mins: 265.1, day_calls: 110, day_charge: 45.07,
  eve_mins: 197.4, eve_calls: 99, eve_charge: 16.78,
  night_mins: 244.7, night_calls: 91, night_charge: 11.01,
  intl_mins: 10.0, intl_calls: 3, intl_charge: 2.7, custserv_calls: 1,
}

const ALL_FIELDS = FIELDS.flatMap((g) => g.items)

function validate(values) {
  const errors = {}
  for (const field of ALL_FIELDS) {
    const raw = values[field.name]
    if (field.name === 'customer_id') continue
    if (raw === '' || raw === null || raw === undefined) {
      if (field.required) errors[field.name] = 'This field is required.'
      continue
    }
    const value = Number(raw)
    if (Number.isNaN(value)) { errors[field.name] = 'Enter a number.'; continue }
    if (field.min != null && value < field.min) errors[field.name] = `Must be at least ${field.min}.`
    if (field.max != null && value > field.max) errors[field.name] = `Must be ${field.max} or less.`
  }
  if (Number(values.voice_mail_plan) === 0 && Number(values.vmail_message) > 0) {
    errors.vmail_message = 'Cannot be above zero without a voicemail plan.'
  }
  return errors
}

/* ------------------------------------------------------------ what-if panel */
const SIM_FIELDS = [
  { name: 'custserv_calls', label: 'Service complaints', min: 0, max: 10, step: 1 },
  { name: 'day_mins', label: 'Day minutes', min: 0, max: 400, step: 5 },
  { name: 'intl_mins', label: 'International minutes', min: 0, max: 25, step: 0.5 },
  { name: 'voice_mail_plan', label: 'Voicemail plan (0 = no, 1 = yes)', min: 0, max: 1, step: 1 },
]

function Simulator({ base, onClose }) {
  const [values, setValues] = useState(() =>
    Object.fromEntries(SIM_FIELDS.map((f) => [f.name, Number(base[f.name] ?? 0)])))
  const [result, setResult] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function run() {
    setBusy(true); setError('')
    try {
      const overrides = Object.fromEntries(
        Object.entries(values).filter(([k, v]) => Number(v) !== Number(base[k] ?? 0)))
      if (!Object.keys(overrides).length) {
        setError('Change at least one value to see the effect.')
        setBusy(false)
        return
      }
      const { data } = await endpoints.simulate({ base, overrides })
      setResult(data)
    } catch (err) { setError(readError(err)) } finally { setBusy(false) }
  }

  const delta = result?.delta
  return (
    <Card
      title="What-if analysis"
      subtitle="Change an input and see how the recommendation moves"
      action={<button type="button" className="btn-ghost btn-sm" onClick={onClose}>Close</button>}
    >
      <div className="grid gap-4 lg:grid-cols-2">
        <div className="space-y-3">
          {SIM_FIELDS.map((field) => (
            <div key={field.name}>
              <div className="flex items-center justify-between">
                <label htmlFor={`sim-${field.name}`} className="label mb-0">{field.label}</label>
                <span className="text-xs tabular-nums text-slate-600">
                  {base[field.name]} → <span className="font-medium text-brand-700">{values[field.name]}</span>
                </span>
              </div>
              <input
                id={`sim-${field.name}`} type="range"
                min={field.min} max={field.max} step={field.step}
                value={values[field.name]}
                onChange={(e) => setValues((v) => ({ ...v, [field.name]: Number(e.target.value) }))}
                className="mt-1.5 w-full accent-brand-500"
              />
            </div>
          ))}
          <button type="button" className="btn-primary btn-sm" onClick={run} disabled={busy}>
            {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Wand2 className="h-3.5 w-3.5" />}
            Recalculate
          </button>
          {error && <p className="error-text">{error}</p>}
        </div>

        <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
          {!result ? (
            <EmptyState
              title="No simulation yet"
              message="Move a slider and press Recalculate to see the impact."
              className="py-8"
            />
          ) : (
            <dl className="space-y-2.5">
              {[
                ['Upsell probability', pct(result.before.probability, 0), pct(result.after.probability, 0), delta.probability],
                ['Opportunity score', num(result.before.opportunity_score, 1), num(result.after.opportunity_score, 1), delta.opportunity_score],
                ['Leaving risk', pct(result.before.churn_probability, 0), pct(result.after.churn_probability, 0), delta.churn_probability],
              ].map(([label, before, after, d]) => (
                <div key={label} className="flex items-center justify-between gap-2">
                  <dt className="text-xs text-slate-600">{label}</dt>
                  <dd className="text-sm tabular-nums">
                    <span className="text-slate-400">{before}</span>
                    <span className="mx-1.5 text-slate-400">→</span>
                    <span className="font-semibold text-slate-900">{after}</span>
                    {d !== 0 && (
                      <span className={`ml-1.5 text-xs ${d > 0 ? 'text-emerald-700' : 'text-red-700'}`}>
                        ({d > 0 ? '+' : ''}{typeof d === 'number' ? d.toFixed(2) : d})
                      </span>
                    )}
                  </dd>
                </div>
              ))}
              <div className="border-t border-slate-200 pt-2.5 space-y-1.5">
                <p className="text-xs text-slate-600">
                  Priority: <span className="text-slate-400">{result.before.priority}</span>
                  <span className="mx-1.5 text-slate-400">→</span>
                  <span className="font-medium text-slate-900">{result.after.priority}</span>
                </p>
                <p className="text-xs text-slate-600">
                  Retention: <span className="text-slate-400">{result.before.retention_status}</span>
                  <span className="mx-1.5 text-slate-400">→</span>
                  <span className="font-medium text-slate-900">{result.after.retention_status}</span>
                </p>
                <p className="text-xs text-slate-600">Action now: </p>
                <p className="text-sm font-medium text-brand-700">{result.after.recommended_action}</p>
                {result.delta.recommendation_changed && (
                  <p className="text-[11px] text-emerald-700">
                    The recommended offer changed as a result of this scenario.
                  </p>
                )}
              </div>
            </dl>
          )}
        </div>
      </div>
    </Card>
  )
}

/* -------------------------------------------------------------------- page */
export default function Prediction() {
  const navigate = useNavigate()
  const toast = useToast()
  const [values, setValues] = useState(BLANK)
  const [errors, setErrors] = useState({})
  const [result, setResult] = useState(null)
  const [busy, setBusy] = useState(false)
  const [apiError, setApiError] = useState('')
  const [lookup, setLookup] = useState('')
  const [lookupBusy, setLookupBusy] = useState(false)
  const [showSimulator, setShowSimulator] = useState(false)

  const setField = (name, value) => {
    setValues((v) => ({ ...v, [name]: value }))
    setErrors((e) => ({ ...e, [name]: undefined }))
  }

  async function onSubmit(event) {
    event.preventDefault()
    setApiError('')
    const found = validate(values)
    setErrors(found)
    if (Object.keys(found).length) {
      setApiError('Please correct the highlighted fields before predicting.')
      return
    }
    setBusy(true)
    try {
      const payload = { ...values }
      if (!payload.customer_id?.trim()) delete payload.customer_id
      for (const key of Object.keys(payload)) {
        if (key !== 'customer_id') payload[key] = Number(payload[key])
      }
      const { data } = await endpoints.predict(payload)
      setResult(data)
      setShowSimulator(false)
      toast.show('Prediction complete.')
    } catch (err) { setApiError(readError(err)) } finally { setBusy(false) }
  }

  async function onLookup(event) {
    event.preventDefault()
    if (!lookup.trim()) return
    setLookupBusy(true); setApiError('')
    try {
      const { data } = await endpoints.customer(lookup.trim().toUpperCase())
      const p = data.profile
      setValues({
        customer_id: p.customer_id,
        account_length: p.account_length, area_code: p.area_code,
        international_plan: p.international_plan, voice_mail_plan: p.voice_mail_plan,
        vmail_message: p.vmail_message,
        day_mins: p.day_mins, day_calls: p.day_calls, day_charge: p.day_charge,
        eve_mins: p.eve_mins, eve_calls: p.eve_calls, eve_charge: p.eve_charge,
        night_mins: p.night_mins, night_calls: p.night_calls, night_charge: p.night_charge,
        intl_mins: p.intl_mins, intl_calls: p.intl_calls, intl_charge: p.intl_charge,
        custserv_calls: p.custserv_calls,
      })
      setResult(data.prediction ? { ...data.prediction, alternatives: [], offer_category: '', monthly_price: 0 } : null)
      setErrors({})
      toast.show(`Loaded ${p.customer_id}.`)
    } catch (err) { setApiError(readError(err)) } finally { setLookupBusy(false) }
  }

  return (
    <div>
      <PageHeader
        title="Customer Prediction"
        subtitle="Enter customer details or look up an existing customer ID to score them."
      >
        <button type="button" className="btn-secondary btn-sm"
                onClick={() => { setValues(BLANK); setErrors({}); setResult(null); setApiError('') }}>
          <RotateCcw className="h-3.5 w-3.5" /> Reset form
        </button>
      </PageHeader>

      {/* -------------------------------------------------- lookup by ID */}
      <Card title="Look up an existing customer" subtitle="Enter a customer ID to load their details and prediction"
            className="mb-4">
        <form onSubmit={onLookup} className="flex flex-col sm:flex-row gap-2">
          <label htmlFor="lookup" className="sr-only">Customer ID</label>
          <input id="lookup" className="input sm:max-w-xs" placeholder="e.g. CUST00001"
                 value={lookup} onChange={(e) => setLookup(e.target.value)} />
          <button type="submit" className="btn-secondary" disabled={lookupBusy || !lookup.trim()}>
            {lookupBusy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Search className="h-4 w-4" />}
            Find customer
          </button>
          {values.customer_id && (
            <button type="button" className="btn-ghost"
                    onClick={() => navigate(`/customers/${values.customer_id}`)}>
              Open full profile
            </button>
          )}
        </form>
      </Card>

      <div className="grid gap-4 xl:grid-cols-5">
        {/* ------------------------------------------------------- form */}
        {false && <div className="xl:col-span-2">
          <Card title="Customer attributes" subtitle="All usage figures are per month">
            <form onSubmit={onSubmit} noValidate>
              <div className="space-y-5">
                {FIELDS.map((group) => (
                  <fieldset key={group.group}>
                    <legend className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-2">
                      {group.group}
                    </legend>
                    <div className="grid grid-cols-2 gap-3">
                      {group.items.map((field) => (
                        <div key={field.name} className={field.name === 'customer_id' ? 'col-span-2' : ''}>
                          <label htmlFor={field.name} className="label">
                            {field.label}
                            {field.required && <span className="text-red-500" aria-hidden="true"> *</span>}
                          </label>
                          {field.type === 'select' ? (
                            <select
                              id={field.name} className={`input ${errors[field.name] ? 'input-error' : ''}`}
                              value={values[field.name]}
                              onChange={(e) => setField(field.name, Number(e.target.value))}
                            >
                              {field.options.map(([value, label]) => (
                                <option key={value} value={value}>{label}</option>
                              ))}
                            </select>
                          ) : (
                            <input
                              id={field.name} type={field.type}
                              min={field.min} max={field.max} step={field.step || 1}
                              placeholder={field.placeholder}
                              className={`input ${errors[field.name] ? 'input-error' : ''}`}
                              value={values[field.name]}
                              onChange={(e) => setField(field.name, e.target.value)}
                              aria-invalid={!!errors[field.name]}
                              aria-describedby={errors[field.name] ? `${field.name}-error` : undefined}
                            />
                          )}
                          {errors[field.name] ? (
                            <p id={`${field.name}-error`} className="error-text" role="alert">
                              {errors[field.name]}
                            </p>
                          ) : field.help ? <p className="help">{field.help}</p> : null}
                        </div>
                      ))}
                    </div>
                  </fieldset>
                ))}
              </div>

              {apiError && (
                <div role="alert" className="mt-4 rounded-md border border-red-200 bg-red-50 px-3 py-2">
                  <p className="text-sm text-red-700">{apiError}</p>
                </div>
              )}

              <button type="submit" className="btn-primary w-full mt-5" disabled={busy}>
                {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
                {busy ? 'Scoring…' : 'Predict Upsell'}
              </button>
            </form>
          </Card>
        </div>}

        {/* ----------------------------------------------------- result */}
        <div className="xl:col-span-5 space-y-4">
          {busy && !result && <Card><Loading label="Running the model…" /></Card>}

          {!busy && !result && !apiError && (
            <Card>
              <EmptyState
                title="No prediction yet"
                icon={Sparkles}
                message="Look up an existing customer ID to view their probability, opportunity score, explanation, and recommended offer."
                className="py-16"
              />
            </Card>
          )}

          {apiError && !result && (
            <Card><ErrorState message={apiError} onRetry={() => setApiError('')} /></Card>
          )}

          {result && (
            <>
              <div className="flex justify-end">
                <button type="button" className="btn-secondary btn-sm"
                        onClick={() => setShowSimulator((v) => !v)}>
                  <Wand2 className="h-3.5 w-3.5" />
                  {showSimulator ? 'Hide' : 'Open'} what-if analysis
                </button>
              </div>
              {showSimulator && (
                <Simulator
                  base={Object.fromEntries(
                    Object.entries(values).filter(([k]) => k !== 'customer_id')
                      .map(([k, v]) => [k, Number(v)]))}
                  onClose={() => setShowSimulator(false)}
                />
              )}
              <PredictionPanel result={result} />
            </>
          )}
        </div>
      </div>

      <Toast toast={toast.toast} onDismiss={toast.dismiss} />
    </div>
  )
}
