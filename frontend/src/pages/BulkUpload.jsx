import { useRef, useState } from 'react'
import {
  AlertTriangle, CheckCircle2, Download, FileSpreadsheet, Loader2, Upload, X,
} from 'lucide-react'
import { Card, EmptyState, ErrorState, PageHeader, PriorityBadge, Toast, useToast } from '../components/ui'
import KpiCard from '../components/ui/KpiCard'
import { downloadFile, endpoints, readError } from '../services/api'
import { announceDatasetUpdate } from '../services/datasetSync'
import { useApi } from '../hooks/useApi'
import { useAuth } from '../context/AuthContext'
import { num, pct } from '../utils/format'

const MAX_MB = 25
const ALLOWED = ['.csv', '.xlsx']

const STEPS = [
  'Upload file', 'Validate columns', 'Check quality', 'Preview records',
  'Run model', 'Show summary',
]

export default function BulkUpload() {
  const { can } = useAuth()
  const toast = useToast()
  const fileInput = useRef(null)
  const [file, setFile] = useState(null)
  const [preview, setPreview] = useState(null)
  const [result, setResult] = useState(null)
  const [busy, setBusy] = useState(false)
  const [processing, setProcessing] = useState(false)
  const [error, setError] = useState('')
  const [dragging, setDragging] = useState(false)
  const [selectedEmployees, setSelectedEmployees] = useState([])
  const [assigning, setAssigning] = useState(false)
  const employees = useApi(endpoints.employees, [], { immediate: can('customers:assign') })

  const step = result ? 6 : preview ? 4 : file ? 2 : 1

  function pick(selected) {
    setError('')
    if (!selected) return
    const ext = selected.name.slice(selected.name.lastIndexOf('.')).toLowerCase()
    if (!ALLOWED.includes(ext)) {
      setError(`Unsupported file type "${ext}". Upload a CSV or XLSX file.`)
      return
    }
    if (selected.size > MAX_MB * 1024 * 1024) {
      setError(`That file is ${(selected.size / 1024 / 1024).toFixed(1)} MB. The limit is ${MAX_MB} MB.`)
      return
    }
    setFile(selected)
    setPreview(null)
    setResult(null)
  }

  async function validateFile() {
    if (!file) return
    setBusy(true); setError('')
    try {
      const form = new FormData()
      form.append('file', file)
      const { data } = await endpoints.uploadPreview(form)
      setPreview(data)
      if (!data.can_proceed) {
        setError(`Missing required columns: ${data.quality.missing_columns.join(', ')}`)
      }
    } catch (err) { setError(readError(err)) } finally { setBusy(false) }
  }

  async function runModel() {
    if (!preview?.upload_token) return
    setProcessing(true); setError('')
    try {
      const { data } = await endpoints.uploadProcess(preview.upload_token)
      setResult(data)
      // Dashboard and list pages can refresh their live database metrics
      // immediately after this completed, persisted upload.
      announceDatasetUpdate(data)
      toast.show(`Added ${data.inserted_records?.toLocaleString?.() || 0} new customers. Total dataset: ${data.total_dataset_count?.toLocaleString?.() || 'updated'}.`)
    } catch (err) { setError(readError(err)) } finally { setProcessing(false) }
  }

  async function downloadResults() {
    try {
      await downloadFile(result.download_url.replace('/api', ''), `predictions_${Date.now()}.csv`)
    } catch (err) { toast.show(readError(err), 'error') }
  }

  function toggleEmployee(id) {
    setSelectedEmployees((current) => current.includes(id)
      ? current.filter((value) => value !== id) : [...current, id])
  }

  async function autoAssign() {
    if (!preview?.upload_token || !selectedEmployees.length) return
    setAssigning(true)
    try {
      const { data } = await endpoints.assignUploadBatch({
        upload_batch_id: preview.upload_token,
        employee_ids: selectedEmployees,
      })
      toast.show(data.message)
    } catch (err) { toast.show(readError(err), 'error') } finally { setAssigning(false) }
  }

  function reset() {
    setFile(null); setPreview(null); setResult(null); setError('')
    if (fileInput.current) fileInput.current.value = ''
  }

  const q = preview?.quality

  return (
    <div>
      <PageHeader
        title="Bulk Upload"
        subtitle="Score a whole customer file at once. Nothing is written until you review the preview."
      />

      {/* ------------------------------------------------------------- steps */}
      <ol className="mb-4 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs">
        {STEPS.map((label, i) => {
          const index = i + 1
          const done = step > index
          const current = step === index || (step > 4 && index >= 5 && step >= index)
          return (
            <li key={label} className="flex items-center gap-2">
              <span className={`grid h-5 w-5 place-items-center rounded-full text-[10px] font-medium ${
                done ? 'bg-emerald-100 text-emerald-800'
                : current ? 'bg-brand-500 text-white' : 'bg-slate-200 text-slate-500'}`}>
                {done ? '✓' : index}
              </span>
              <span className={done || current ? 'text-slate-700' : 'text-slate-400'}>{label}</span>
              {i < STEPS.length - 1 && <span className="text-slate-300">→</span>}
            </li>
          )
        })}
      </ol>

      {/* ------------------------------------------------------------ picker */}
      <Card title="1. Choose a file" subtitle="CSV or XLSX, up to 25 MB" className="mb-4">
        <div
          onDragOver={(e) => { e.preventDefault(); setDragging(true) }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => { e.preventDefault(); setDragging(false); pick(e.dataTransfer.files?.[0]) }}
          className={`rounded-lg border-2 border-dashed px-6 py-8 text-center transition-colors ${
            dragging ? 'border-brand-400 bg-brand-50' : 'border-slate-300 bg-slate-50'}`}
        >
          <FileSpreadsheet className="mx-auto h-7 w-7 text-slate-400" aria-hidden="true" />
          <p className="mt-2 text-sm text-slate-700">
            Drop a file here, or{' '}
            <button type="button" className="link font-medium" onClick={() => fileInput.current?.click()}>
              browse
            </button>
          </p>
          <p className="mt-1 text-xs text-slate-500">Accepted: {ALLOWED.join(', ')}</p>
          <input ref={fileInput} type="file" accept=".csv,.xlsx" className="sr-only"
                 onChange={(e) => pick(e.target.files?.[0])} />
        </div>

        {file && (
          <div className="mt-3 flex items-center justify-between gap-3 rounded-md border border-slate-200 px-3 py-2">
            <span className="flex items-center gap-2 min-w-0">
              <FileSpreadsheet className="h-4 w-4 text-slate-400 shrink-0" aria-hidden="true" />
              <span className="text-sm text-slate-800 truncate">{file.name}</span>
              <span className="text-xs text-slate-400 shrink-0">
                {(file.size / 1024).toFixed(0)} KB
              </span>
            </span>
            <span className="flex items-center gap-2 shrink-0">
              <button type="button" className="btn-primary btn-sm" onClick={validateFile} disabled={busy}>
                {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Upload className="h-3.5 w-3.5" />}
                Validate
              </button>
              <button type="button" className="btn-ghost btn-sm p-1.5" onClick={reset} aria-label="Remove file">
                <X className="h-4 w-4" />
              </button>
            </span>
          </div>
        )}

        {error && (
          <div role="alert" className="mt-3 flex items-start gap-2 rounded-md border border-red-200 bg-red-50 px-3 py-2">
            <AlertTriangle className="h-4 w-4 text-red-600 mt-0.5 shrink-0" aria-hidden="true" />
            <p className="text-sm text-red-700">{error}</p>
          </div>
        )}
      </Card>

      {/* ----------------------------------------------------------- preview */}
      {preview && (
        <Card
          title="2. Validation & preview"
          subtitle={`${preview.filename} · ${q.total_records.toLocaleString()} rows`}
          className="mb-4"
          action={
            preview.can_proceed && !result ? (
              <button type="button" className="btn-primary btn-sm" onClick={runModel} disabled={processing}>
                {processing ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <CheckCircle2 className="h-3.5 w-3.5" />}
                {processing ? 'Scoring…' : 'Run the model'}
              </button>
            ) : null
          }
        >
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3 mb-4">
            <KpiCard label="Rows" value={q.total_records} />
            <KpiCard label="Valid rows" value={q.valid_records} tone="good" />
            <KpiCard label="Invalid rows" value={q.total_records - q.valid_records}
                     tone={q.total_records - q.valid_records ? 'critical' : 'default'} />
            <KpiCard label="Duplicate rows" value={q.duplicate_rows} />
            <KpiCard label="Missing values" value={q.missing_values} />
            <KpiCard label="Quality score" value={`${q.quality_score}/100`} format={false}
                     tone={q.quality_score > 90 ? 'good' : q.quality_score > 70 ? 'warning' : 'critical'} />
          </div>

          {q.issues?.length > 0 && (
            <div className="mb-4 space-y-1.5">
              {q.issues.slice(0, 6).map((issue, i) => (
                <div key={i} className={`flex items-start gap-2 rounded-md border px-3 py-2 text-xs ${
                  issue.severity === 'critical' ? 'border-red-200 bg-red-50 text-red-800'
                  : issue.severity === 'warning' ? 'border-amber-200 bg-amber-50 text-amber-800'
                  : 'border-slate-200 bg-slate-50 text-slate-600'}`}>
                  <AlertTriangle className="h-3.5 w-3.5 mt-0.5 shrink-0" aria-hidden="true" />
                  <span><span className="font-medium">{issue.type}</span>
                    {issue.field ? ` (${issue.field})` : ''}: {issue.detail}</span>
                </div>
              ))}
            </div>
          )}

          <p className="text-xs font-medium text-slate-600 mb-2">First 10 rows</p>
          <div className="table-wrap max-h-72 overflow-y-auto">
            <table className="tbl">
              <thead className="sticky top-0">
                <tr>{preview.columns.slice(0, 12).map((c) => <th key={c} scope="col">{c}</th>)}</tr>
              </thead>
              <tbody>
                {preview.preview.map((row, i) => (
                  <tr key={i}>
                    {preview.columns.slice(0, 12).map((c) => (
                      <td key={c} className="text-xs whitespace-nowrap">
                        {row[c] == null ? <span className="text-red-500">missing</span> : String(row[c])}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {/* ------------------------------------------------------------ result */}
      {processing && !result && (
        <Card>
          <div className="flex flex-col items-center justify-center py-10 text-slate-500">
            <Loader2 className="h-5 w-5 animate-spin" aria-hidden="true" />
            <p className="mt-2 text-sm">Scoring every row and generating explanations…</p>
            <p className="text-xs text-slate-400">Large files can take a minute.</p>
          </div>
        </Card>
      )}

      {result && (
        <Card
          title="3. Prediction summary"
          subtitle="Results are stored and available to download"
          action={
            <span className="flex gap-2">
              <button type="button" className="btn-secondary btn-sm" onClick={downloadResults}>
                <Download className="h-3.5 w-3.5" /> Download results
              </button>
              <button type="button" className="btn-ghost btn-sm" onClick={reset}>Upload another</button>
            </span>
          }
        >
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-4">
            <KpiCard label="Predicted upsell" value={result.summary.predicted_upsell} tone="brand"
                     sub={pct(result.summary.predicted_upsell / (result.summary.valid_rows || 1), 1)} />
            <KpiCard label="Predicted non-upsell" value={result.summary.predicted_non_upsell} />
            <KpiCard label="High opportunities" value={result.summary.high_opportunities} tone="good" />
            <KpiCard label="Medium opportunities" value={result.summary.medium_opportunities} />
          </div>

          {can('customers:assign') && (
            <div className="mb-4 rounded-md border border-slate-200 bg-slate-50 p-3">
              <p className="text-sm font-medium text-slate-900">Fairly assign this upload</p>
              <p className="mt-0.5 text-xs text-slate-500">
                Pending customers are distributed separately within High, Medium, and Low priority groups.
              </p>
              <div className="mt-2 flex flex-wrap gap-2">
                {(employees.data || []).map((employee) => (
                  <label key={employee.id} className="flex items-center gap-1.5 rounded border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700">
                    <input type="checkbox" checked={selectedEmployees.includes(employee.id)}
                           onChange={() => toggleEmployee(employee.id)} />
                    {employee.full_name || employee.username}
                  </label>
                ))}
              </div>
              <button type="button" className="btn-primary btn-sm mt-3" onClick={autoAssign}
                      disabled={assigning || !selectedEmployees.length}>
                {assigning && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                Auto-assign fairly
              </button>
            </div>
          )}

          <div className="table-wrap max-h-96 overflow-y-auto">
            <table className="tbl">
              <thead className="sticky top-0">
                <tr>
                  <th scope="col">Customer</th>
                  <th scope="col">Prediction</th>
                  <th scope="col" className="text-right">Upsell signal</th>
                  <th scope="col" className="text-right">Opportunity</th>
                  <th scope="col">Priority</th>
                  <th scope="col">Retention</th>
                  <th scope="col">Recommended offer</th>
                </tr>
              </thead>
              <tbody>
                {result.results_preview.map((row) => (
                  <tr key={row.customer_id}>
                    <td className="font-medium">{row.customer_id}</td>
                    <td className="text-xs">{row.prediction}</td>
                    <td className="text-right text-xs">Rule-based</td>
                    <td className="text-right tabular-nums">{num(row.opportunity_score, 1)}</td>
                    <td><PriorityBadge value={row.priority} /></td>
                    <td className="text-xs">{row.retention_status}</td>
                    <td className="text-xs text-slate-600">{row.recommended_offer}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="mt-2 text-xs text-slate-400">
            Showing the first {result.results_preview.length} rows. Download the CSV for the full set.
          </p>
        </Card>
      )}

      {!file && !preview && !result && (
        <Card>
          <EmptyState
            title="No file uploaded yet"
            icon={Upload}
            message="Upload a customer file to score everyone in it at once."
          />
        </Card>
      )}

      <Toast toast={toast.toast} onDismiss={toast.dismiss} />
    </div>
  )
}
