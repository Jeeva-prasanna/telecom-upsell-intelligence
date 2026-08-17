import { ArrowRight, Info, Lightbulb, ShieldAlert } from 'lucide-react'
import { ShapContributionChart } from './charts'
import { Card, ConfidenceBadge, InfoHint, PriorityBadge, RetentionBadge } from './ui'
import { num, pct } from '../utils/format'

/**
 * The full "Predict -> Explain -> Recommend" block.
 * Shared by the Prediction form and the Customer Detail page so the two can
 * never drift apart.
 */
export default function PredictionPanel({ result, compact = false }) {
  if (!result) return null

  const isUpsell = result.prediction === 'Upsell'
  const positives = (result.top_factors || []).filter((f) => f.impact === 'positive')
  const negatives = (result.top_factors || []).filter((f) => f.impact === 'negative')

  return (
    <div className="space-y-4">
      {/* -------------------------------------------------------- headline */}
      <Card title="Prediction" subtitle={`Model ${result.model_version} · ${result.customer_id}`}>
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          <div>
            <p className="text-xs text-slate-500">Upsell potential</p>
            <p className={`mt-1 text-xl font-semibold ${isUpsell ? 'text-brand-700' : 'text-slate-700'}`}>
              {isUpsell ? 'HIGH' : 'LOW'}
            </p>
            <p className="text-xs text-slate-500 mt-0.5">{result.prediction}</p>
          </div>

          <div>
            <p className="text-xs text-slate-500 flex items-center gap-1">
              {result.probability_is_calibrated ? 'Probability' : 'Model basis'}
              <InfoHint text={result.probability_is_calibrated
                ? 'Calibrated likelihood of offer acceptance, based on recorded historical outcomes.'
                : 'Rule-based potential ranking. A real purchase probability will appear after enough Accepted and Rejected outcomes are collected and the model is retrained.'} />
            </p>
            <p className="mt-1 text-xl font-semibold text-slate-900 tabular-nums">
              {result.probability_is_calibrated ? pct(result.probability, 0) : 'Rule-based'}
            </p>
            <div className="mt-1">{result.probability_is_calibrated
              ? <ConfidenceBadge value={result.confidence} />
              : <span className="text-xs text-slate-500">Outcome data required</span>}</div>
          </div>

          <div>
            <p className="text-xs text-slate-500 flex items-center gap-1">
              Opportunity score
              <InfoHint text="Business priority: blends the model score with customer value, engagement, product fit and contact history. This is what ranks the call queue." />
            </p>
            <p className="mt-1 text-xl font-semibold text-slate-900 tabular-nums">
              {num(result.opportunity_score, 1)}<span className="text-sm font-normal text-slate-400">/100</span>
            </p>
            <div className="mt-1.5 h-1.5 w-full rounded-full bg-slate-100 overflow-hidden">
              <div className="h-full rounded-full bg-brand-500" style={{ width: `${result.opportunity_score}%` }} />
            </div>
          </div>

          <div>
            <p className="text-xs text-slate-500">Priority</p>
            <div className="mt-1.5"><PriorityBadge value={result.priority} /></div>
            <div className="mt-1.5"><RetentionBadge value={result.retention_status} /></div>
          </div>
        </div>

        {/* Model score and business priority are different things (spec s28). */}
        {result.score_components && (
          <div className="mt-4 border-t border-slate-100 pt-3">
            <p className="text-xs font-medium text-slate-600 mb-2">
              What makes up the opportunity score
            </p>
            <div className="grid grid-cols-2 sm:grid-cols-5 gap-2">
              {[
                ['model_probability', 'Model probability'],
                ['customer_value', 'Customer value'],
                ['engagement', 'Engagement'],
                ['product_affinity', 'Product fit'],
                ['business_priority', 'Business priority'],
              ].map(([key, label]) => {
                const value = result.score_components[key]
                const weight = result.score_components.weights?.[key]
                return (
                  <div key={key} className="rounded-md bg-slate-50 px-2.5 py-2">
                    <p className="text-[11px] text-slate-500 leading-tight">{label}</p>
                    <p className="mt-0.5 text-sm font-semibold text-slate-900 tabular-nums">
                      {value == null ? '—' : num(value, 0)}
                    </p>
                    {weight != null && (
                      <p className="text-[10px] text-slate-400">weight {Math.round(weight * 100)}%</p>
                    )}
                  </div>
                )
              })}
            </div>
            {result.score_components.retention_penalty > 0 && (
              <p className="mt-2 flex items-start gap-1.5 text-xs text-amber-700">
                <ShieldAlert className="h-3.5 w-3.5 mt-0.5 shrink-0" aria-hidden="true" />
                {num(result.score_components.retention_penalty, 0)} points were deducted
                because this customer shows retention risk.
              </p>
            )}
          </div>
        )}
      </Card>

      {/* ----------------------------------------------------------- why? */}
      <Card
        title="Why this prediction?"
        subtitle="The factors that moved this customer's score, strongest first"
      >
        <ShapContributionChart factors={result.top_factors} />
        {(positives.length > 0 || negatives.length > 0) && (
          <div className="mt-4 grid gap-3 sm:grid-cols-2 border-t border-slate-100 pt-3">
            {positives.length > 0 && (
              <div>
                <p className="text-xs font-medium text-brand-700">Increasing upsell potential</p>
                <ul className="mt-1 space-y-0.5">
                  {positives.map((f) => (
                    <li key={f.feature} className="text-xs text-slate-600">+ {f.label}</li>
                  ))}
                </ul>
              </div>
            )}
            {negatives.length > 0 && (
              <div>
                <p className="text-xs font-medium text-red-700">Reducing upsell potential</p>
                <ul className="mt-1 space-y-0.5">
                  {negatives.map((f) => (
                    <li key={f.feature} className="text-xs text-slate-600">− {f.label}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}
      </Card>

      {/* ---------------------------------------------------- recommendation */}
      <Card
        title="Recommended action"
        subtitle="Generated by the business-rule engine, not the classifier"
      >
        <div className="flex items-start gap-3">
          <div className="grid h-9 w-9 shrink-0 place-items-center rounded-md bg-brand-50 text-brand-700">
            <Lightbulb className="h-4 w-4" aria-hidden="true" />
          </div>
          <div className="min-w-0">
            <p className="text-base font-semibold text-slate-900">{result.recommended_action}</p>
            {result.recommended_offer && (
              <p className="mt-0.5 text-sm text-slate-700">
                Offer: <span className="font-medium">{result.recommended_offer}</span>
                {result.offer_category && (
                  <span className="ml-2 badge bg-slate-100 text-slate-600">{result.offer_category}</span>
                )}
                {result.monthly_price > 0 && (
                  <span className="ml-2 text-xs text-slate-500">Rs {result.monthly_price}/month</span>
                )}
              </p>
            )}
            <p className="mt-2 text-sm leading-relaxed text-slate-600">{result.recommendation_reason}</p>

            {result.alternatives?.length > 0 && (
              <p className="mt-2 text-xs text-slate-500">
                Alternatives: {result.alternatives.map((a) => a.name).join(', ')}
              </p>
            )}
          </div>
        </div>

        {result.retention_reasons?.length > 0 && (
          <div className={`mt-4 rounded-md border px-3 py-2.5 ${
            result.retention_status === 'High Risk'
              ? 'border-red-200 bg-red-50' : 'border-slate-200 bg-slate-50'}`}>
            <p className="flex items-center gap-1.5 text-xs font-medium text-slate-700">
              <Info className="h-3.5 w-3.5" aria-hidden="true" />
              Relationship check — {result.retention_status}
              {result.churn_probability != null && (
                <span className="text-slate-500">
                  (leaving risk {pct(result.churn_probability, 0)})
                </span>
              )}
            </p>
            <ul className="mt-1.5 space-y-0.5">
              {result.retention_reasons.map((reason, i) => (
                <li key={i} className="flex items-start gap-1.5 text-xs text-slate-600">
                  <ArrowRight className="h-3 w-3 mt-0.5 shrink-0 text-slate-400" aria-hidden="true" />
                  {reason}
                </li>
              ))}
            </ul>
          </div>
        )}

        {!compact && (
          <p className="mt-3 text-[11px] text-slate-400">
            Rule-based Upsell Score: {result.rule_upsell_score}/100 ({result.rule_upsell_category}).
            The model probability and this score answer different questions —
            see the Model Performance page.
          </p>
        )}
      </Card>
    </div>
  )
}
