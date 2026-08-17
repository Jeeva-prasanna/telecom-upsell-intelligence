import { useState } from 'react'
import { AlertTriangle, CheckCircle2, Info, Loader2, RefreshCw } from 'lucide-react'
import {
  ConfusionMatrix, CurveChart, HorizontalBarChart,
} from '../components/charts'
import { Card, ErrorState, Loading, PageHeader, Toast, useToast } from '../components/ui'
import { useApi } from '../hooks/useApi'
import { endpoints, readError } from '../services/api'
import { useAuth } from '../context/AuthContext'
import { dateTime, num, pct } from '../utils/format'

const METRIC_HELP = {
  accuracy: 'Share of all customers classified correctly. Misleading when one class is rare.',
  precision: 'Of the customers we flagged as opportunities, how many really were.',
  recall: 'Of the real opportunities, how many we found.',
  f1: 'The balance between precision and recall.',
  roc_auc: 'How well the model ranks a random opportunity above a random non-opportunity.',
  pr_auc: 'Precision-recall area. The metric that actually degrades when the positive class is small — judge the model by this one.',
}

function MetricGrid({ metrics, emphasisePr = false }) {
  if (!metrics || !Object.keys(metrics).length) {
    return <p className="text-sm text-slate-500">No metrics recorded for this target.</p>
  }
  const order = ['pr_auc', 'roc_auc', 'f1', 'precision', 'recall', 'accuracy']
  return (
    <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5">
      {order.map((key) => {
        const value = metrics[key]
        const highlight = emphasisePr && key === 'pr_auc'
        return (
          <div key={key}
               className={`rounded-md border px-3 py-2.5 ${highlight ? 'border-brand-300 bg-brand-50' : 'border-slate-200'}`}
               title={METRIC_HELP[key]}>
            <p className="text-[11px] font-medium uppercase tracking-wide text-slate-500">
              {key.replace('_', '-')}
            </p>
            <p className="mt-0.5 text-lg font-semibold tabular-nums text-slate-900">
              {value == null ? '—' : Number(value).toFixed(4)}
            </p>
            {key === 'pr_auc' && metrics.pr_auc_baseline != null && (
              <p className="text-[11px] text-slate-500">
                random guess = {Number(metrics.pr_auc_baseline).toFixed(3)}
              </p>
            )}
          </div>
        )
      })}
    </div>
  )
}

export default function ModelPerformance() {
  const { can } = useAuth()
  const toast = useToast()
  const [target, setTarget] = useState('retention')
  const [busy, setBusy] = useState(false)

  const metrics = useApi(endpoints.modelMetrics, [])
  const versions = useApi(endpoints.modelVersions, [])

  async function reload() {
    setBusy(true)
    try {
      const { data } = await endpoints.reloadModel()
      toast.show(data.message)
      metrics.refetch()
    } catch (err) { toast.show(readError(err), 'error') } finally { setBusy(false) }
  }

  if (metrics.loading) return <Loading label="Loading model metrics…" className="py-24" />
  if (metrics.error) return <ErrorState message={metrics.error} onRetry={metrics.refetch} className="py-24" />

  const m = metrics.data
  const block = target === 'upsell' ? m.upsell : m.retention
  const test = block?.test || {}

  return (
    <div>
      <PageHeader
        title="Model Performance"
        subtitle="Full evaluation, reported honestly — including where the numbers flatter the model."
      >
        {can('model:manage') && (
          <button type="button" className="btn-secondary btn-sm" onClick={reload} disabled={busy}>
            {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
            Reload artifacts
          </button>
        )}
      </PageHeader>

      {/* ------------------------------------------------------ model card */}
      <Card title="Active model" className="mb-4">
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-4">
          {[
            ['Model version', m.model?.version],
            ['Algorithm', m.model?.algorithm],
            ['Training date', m.model?.training_date ? dateTime(m.model.training_date) : '—'],
            ['Dataset size', num(m.model?.dataset_size)],
            ['Features used', m.model?.feature_count],
            ['Status', m.model?.status],
          ].map(([label, value]) => (
            <div key={label}>
              <p className="text-xs text-slate-500">{label}</p>
              <p className="mt-0.5 text-sm font-medium text-slate-900 break-words">{value ?? '—'}</p>
            </div>
          ))}
        </div>
        <div className="mt-4 grid grid-cols-3 gap-4 border-t border-slate-100 pt-3">
          {[
            ['Train rows', m.model?.training_rows],
            ['Validation rows', m.model?.validation_rows],
            ['Test rows', m.model?.test_rows],
          ].map(([label, value]) => (
            <div key={label}>
              <p className="text-xs text-slate-500">{label}</p>
              <p className="text-sm font-medium text-slate-900 tabular-nums">{num(value)}</p>
            </div>
          ))}
        </div>
      </Card>

      {/* -------------------------------------------------- honesty notice */}
      {m.honesty_note && (
        <div className="mb-4 flex items-start gap-2.5 rounded-md border border-amber-200 bg-amber-50 px-4 py-3">
          <AlertTriangle className="h-4 w-4 text-amber-600 mt-0.5 shrink-0" aria-hidden="true" />
          <div>
            <p className="text-sm font-medium text-amber-900">How to read these numbers</p>
            <p className="mt-1 text-xs leading-relaxed text-amber-800">{m.honesty_note}</p>
            {m.ablation?.pr_auc != null && (
              <p className="mt-2 text-xs text-amber-800">
                <span className="font-medium">Ablation check:</span> retrained on only the{' '}
                {m.ablation.n_features} features the scoring rule does not use, PR-AUC falls to{' '}
                <span className="font-medium tabular-nums">{m.ablation.pr_auc}</span> and ROC-AUC to{' '}
                <span className="font-medium tabular-nums">{m.ablation.roc_auc}</span> — that is
                the genuinely learnable signal.
              </p>
            )}
          </div>
        </div>
      )}

      {/* ---------------------------------------------------- target toggle */}
      <div className="mb-4 flex gap-1 border-b border-slate-200" role="tablist">
        {[
          { key: 'retention', label: 'Retention model (real outcomes)' },
          { key: 'upsell', label: 'Upsell model (rule-derived label)' },
        ].map(({ key, label }) => (
          <button
            key={key} type="button" role="tab" aria-selected={target === key}
            onClick={() => setTarget(key)}
            className={`px-3.5 py-2 text-sm font-medium border-b-2 -mb-px transition-colors ${
              target === key ? 'border-brand-500 text-brand-700'
                : 'border-transparent text-slate-500 hover:text-slate-700'}`}
          >
            {label}
          </button>
        ))}
      </div>

      <div className="mb-4 flex items-start gap-2 rounded-md border border-slate-200 bg-slate-50 px-3.5 py-2.5">
        <Info className="h-4 w-4 text-slate-400 mt-0.5 shrink-0" aria-hidden="true" />
        <p className="text-xs text-slate-600">
          {target === 'retention'
            ? 'Trained on observed churn outcomes — a genuinely hard problem. These are the metrics that show real modelling quality, and PR-AUC is the headline because only about a quarter of customers churn.'
            : 'The upsell label is produced by the documented business rule, so LightGBM reproduces it almost exactly. Near-perfect scores here demonstrate a correct pipeline, not predictive difficulty.'}
        </p>
      </div>

      {/* ------------------------------------------------------- metrics */}
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Test-set metrics"
              subtitle={`${num(test.n_samples)} held-out customers · ${pct(test.positive_rate, 1)} positive`}>
          <MetricGrid metrics={test} emphasisePr />
        </Card>

        <Card title="Confusion matrix" subtitle="At the 0.5 decision threshold">
          <ConfusionMatrix matrix={test.confusion_matrix} />
        </Card>
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card title="ROC curve" subtitle="Ranking quality across every threshold">
          <CurveChart
            points={block?.curves?.roc} xKey="fpr" yKey="tpr"
            xLabel="False positive rate" yLabel="True positive rate"
            name={`ROC (AUC ${test.roc_auc ?? '—'})`} diagonal
          />
        </Card>

        <Card title="Precision-recall curve"
              subtitle="The curve that matters when the positive class is small">
          <CurveChart
            points={block?.curves?.pr} xKey="recall" yKey="precision"
            xLabel="Recall" yLabel="Precision"
            name={`PR (AP ${test.pr_auc ?? '—'})`}
            baseline={test.pr_auc_baseline}
          />
        </Card>
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card title="SHAP summary" subtitle="Average impact of each factor across all customers">
          <HorizontalBarChart
            data={(m.shap_summary || []).slice(0, 12).map((r) => ({
              name: r.label, value: Number((r.importance).toFixed(4)),
            }))}
          />
        </Card>

        <Card title="Feature importance" subtitle="LightGBM split gain">
          <HorizontalBarChart
            data={(m.feature_importance || []).slice(0, 12).map((r) => ({
              name: r.feature.replace(/_/g, ' '), value: Math.round(r.gain),
            }))}
          />
        </Card>
      </div>

      {/* --------------------------------------------------- leakage note */}
      <Card title="Excluded features" subtitle="Fields deliberately kept out of the model (spec section 40)"
            className="mt-4">
        <ul className="space-y-2">
          {Object.entries(m.excluded_features || {}).map(([field, reason]) => (
            <li key={field} className="flex items-start gap-2 rounded-md bg-slate-50 px-3 py-2">
              <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600 mt-0.5 shrink-0" aria-hidden="true" />
              <span className="text-xs">
                <span className="font-mono font-medium text-slate-800">{field}</span>
                <span className="block text-slate-600 mt-0.5">{reason}</span>
              </span>
            </li>
          ))}
        </ul>
        {m.label_definition && (
          <p className="mt-3 text-xs text-slate-500 border-t border-slate-100 pt-3">
            <span className="font-medium text-slate-700">Label definition:</span> {m.label_definition}
          </p>
        )}
      </Card>

      {/* ------------------------------------------------------- versions */}
      <Card title="Model versions" subtitle="Exactly one version is active for production scoring"
            className="mt-4" bodyClass="">
        {versions.loading ? <Loading /> : (
          <div className="table-wrap">
            <table className="tbl">
              <thead>
                <tr>
                  <th scope="col">Model</th>
                  <th scope="col">Version</th>
                  <th scope="col">Algorithm</th>
                  <th scope="col">Trained</th>
                  <th scope="col" className="text-right">Rows</th>
                  <th scope="col" className="text-right">Features</th>
                  <th scope="col">Status</th>
                </tr>
              </thead>
              <tbody>
                {(versions.data?.versions || []).map((v) => (
                  <tr key={v.id}>
                    <td className="font-medium text-slate-800">{v.model_id}</td>
                    <td className="tabular-nums">{v.version}</td>
                    <td className="text-xs text-slate-600">{v.algorithm}</td>
                    <td className="text-xs text-slate-500 whitespace-nowrap">{dateTime(v.training_date)}</td>
                    <td className="text-right tabular-nums">{num(v.training_rows)}</td>
                    <td className="text-right tabular-nums">{v.feature_count}</td>
                    <td>
                      <span className={`badge ${v.status === 'active'
                        ? 'bg-emerald-50 text-emerald-800 border border-emerald-200'
                        : 'bg-slate-100 text-slate-600'}`}>
                        {v.status === 'active' && <CheckCircle2 className="h-3 w-3" aria-hidden="true" />}
                        {v.status}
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
