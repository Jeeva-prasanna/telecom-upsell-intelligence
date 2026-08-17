/**
 * Recharts wrappers. Shared conventions:
 *  - thin marks, 4px rounded data-ends anchored to the baseline
 *  - a 2px surface gap between adjacent fills
 *  - recessive grid, no vertical gridlines on category axes
 *  - a tooltip on every plotted form (an HTML chart is interactive by default)
 *  - a legend whenever there are >= 2 series; direct labels where colour
 *    contrast alone would not carry the value (the relief rule)
 *  - NEVER a second y-axis
 */
import {
  Bar, BarChart, Cell, CartesianGrid, Legend, Line, LineChart, Pie, PieChart,
  ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import { EmptyState } from '../ui'
import {
  CATEGORICAL, INK, PRIORITY_COLORS, SHAP_NEGATIVE, SHAP_POSITIVE, seriesColor,
} from './palette'

const AXIS = { stroke: INK.axis, tick: { fill: INK.muted, fontSize: 11 }, tickLine: false }

function ChartTooltip({ active, payload, label, formatter }) {
  if (!active || !payload?.length) return null
  return (
    <div className="rounded-md border border-slate-200 bg-white px-3 py-2 shadow-lg">
      {label != null && <p className="text-xs font-semibold text-slate-900 mb-1">{label}</p>}
      {payload.map((entry, i) => (
        <p key={i} className="text-xs text-slate-600 flex items-center gap-1.5">
          <span
            className="inline-block h-2 w-2 rounded-sm shrink-0"
            style={{ background: entry.color || entry.payload?.fill }}
            aria-hidden="true"
          />
          <span>{entry.name}:</span>
          <span className="font-medium text-slate-900">
            {formatter ? formatter(entry.value, entry) : entry.value?.toLocaleString?.() ?? entry.value}
          </span>
        </p>
      ))}
    </div>
  )
}

const NoData = ({ height = 240 }) => (
  <div style={{ height }}>
    <EmptyState title="No data yet" message="This chart will fill in once data is available." className="py-8" />
  </div>
)

/* --------------------------------------------------------------- donut */
export function DonutChart({ data, height = 240, colors, onSliceClick, valueLabel = 'customers' }) {
  if (!data?.length) return <NoData height={height} />
  const total = data.reduce((sum, d) => sum + (d.value || 0), 0)

  return (
    <div>
      <ResponsiveContainer width="100%" height={height}>
        <PieChart>
          <Pie
            data={data}
            dataKey="value"
            nameKey="name"
            innerRadius="58%"
            outerRadius="82%"
            paddingAngle={2}          /* 2px surface gap between segments */
            stroke={INK.surface}
            strokeWidth={2}
            onClick={(slice) => onSliceClick?.(slice?.name)}
            cursor={onSliceClick ? 'pointer' : 'default'}
            isAnimationActive={false}
          >
            {data.map((entry, i) => (
              <Cell key={entry.name} fill={colors?.[entry.name] || seriesColor(i)} />
            ))}
          </Pie>
          <Tooltip content={<ChartTooltip />} />
        </PieChart>
      </ResponsiveContainer>
      {/* Legend doubles as the direct-label channel: identity is never colour alone. */}
      <ul className="mt-2 space-y-1">
        {data.map((entry, i) => (
          <li key={entry.name} className="flex items-center justify-between gap-2 text-xs">
            <span className="flex items-center gap-1.5 min-w-0">
              <span
                className="inline-block h-2.5 w-2.5 rounded-sm shrink-0"
                style={{ background: colors?.[entry.name] || seriesColor(i) }}
                aria-hidden="true"
              />
              <span className="text-slate-600 truncate">{entry.name}</span>
            </span>
            <span className="font-medium text-slate-900 shrink-0">
              {entry.value.toLocaleString()}
              <span className="text-slate-400 font-normal">
                {' '}({total ? Math.round((100 * entry.value) / total) : 0}%)
              </span>
            </span>
          </li>
        ))}
      </ul>
      <p className="sr-only">
        {data.map((d) => `${d.name}: ${d.value} ${valueLabel}`).join('. ')}
      </p>
    </div>
  )
}

/* ----------------------------------------------------------- histogram */
export function HistogramChart({ data, height = 240, xKey = 'range', yKey = 'count', onBarClick }) {
  if (!data?.length) return <NoData height={height} />
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} margin={{ top: 8, right: 8, left: -12, bottom: 0 }} barCategoryGap="12%">
        <CartesianGrid stroke={INK.grid} vertical={false} />
        <XAxis dataKey={xKey} {...AXIS} interval={0} angle={-30} textAnchor="end" height={52} />
        <YAxis {...AXIS} allowDecimals={false} />
        <Tooltip content={<ChartTooltip />} cursor={{ fill: 'rgba(15,23,42,0.04)' }} />
        <Bar
          dataKey={yKey}
          name="Customers"
          fill={CATEGORICAL[0]}
          radius={[4, 4, 0, 0]}
          onClick={(bar) => onBarClick?.(bar?.payload)}
          cursor={onBarClick ? 'pointer' : 'default'}
          isAnimationActive={false}
        />
      </BarChart>
    </ResponsiveContainer>
  )
}

/* ------------------------------------------------- horizontal category bars */
export function HorizontalBarChart({
  data, height, xKey = 'name', yKey = 'value', colors, onBarClick, unit = '',
}) {
  if (!data?.length) return <NoData height={height || 240} />
  const chartHeight = height || Math.max(160, data.length * 34 + 24)

  return (
    <ResponsiveContainer width="100%" height={chartHeight}>
      <BarChart data={data} layout="vertical" margin={{ top: 4, right: 56, left: 4, bottom: 4 }} barCategoryGap="18%">
        <CartesianGrid stroke={INK.grid} horizontal={false} />
        <XAxis type="number" {...AXIS} allowDecimals={false} />
        <YAxis type="category" dataKey={xKey} {...AXIS} width={150} tick={{ fill: INK.muted, fontSize: 11 }} />
        <Tooltip content={<ChartTooltip formatter={(v) => `${v.toLocaleString()}${unit}`} />} cursor={{ fill: 'rgba(15,23,42,0.04)' }} />
        <Bar
          dataKey={yKey}
          name="Customers"
          radius={[0, 4, 4, 0]}
          onClick={(bar) => onBarClick?.(bar?.payload)}
          cursor={onBarClick ? 'pointer' : 'default'}
          isAnimationActive={false}
          label={{ position: 'right', fill: INK.muted, fontSize: 11,
                   formatter: (v) => `${Number(v).toLocaleString()}${unit}` }}
        >
          {data.map((entry, i) => (
            <Cell key={entry[xKey]} fill={colors?.[entry[xKey]] || seriesColor(i)} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  )
}

/* -------------------------------------------------- SHAP contributions */
/**
 * Diverging horizontal bars: blue increases upsell potential, red reduces it.
 * The raw SHAP number is never the primary label - the plain-English sentence
 * sits beside the bar (spec sections 5 and 33).
 */
export function ShapContributionChart({ factors }) {
  if (!factors?.length) {
    return <EmptyState title="No explanation available" message="Re-score this customer to generate an explanation." className="py-6" />
  }
  return (
    <ul className="space-y-3">
      {factors.map((factor) => {
        const positive = factor.impact === 'positive'
        return (
          <li key={factor.feature}>
            <div className="flex items-baseline justify-between gap-3">
              <span className="text-sm font-medium text-slate-800">{factor.label}</span>
              <span className="text-xs font-medium tabular-nums shrink-0"
                    style={{ color: positive ? SHAP_POSITIVE : SHAP_NEGATIVE }}>
                {positive ? '+' : '−'} {factor.display_value}
              </span>
            </div>
            <div className="mt-1 flex items-center gap-2">
              {/* Direction is carried by the +/− sign and the wording, not colour alone. */}
              <div className="h-2 flex-1 rounded-full bg-slate-100 overflow-hidden">
                <div
                  className="h-full rounded-full"
                  style={{ width: `${Math.max(factor.weight, 3)}%`,
                           background: positive ? SHAP_POSITIVE : SHAP_NEGATIVE }}
                  role="img"
                  aria-label={`${factor.label} ${positive ? 'increases' : 'reduces'} upsell potential, strength ${Math.round(factor.weight)} out of 100`}
                />
              </div>
              <span className="w-9 text-right text-[11px] text-slate-400 tabular-nums">
                {Math.round(factor.weight)}
              </span>
            </div>
            <p className="mt-1 text-xs leading-snug text-slate-600">{factor.explanation}</p>
          </li>
        )
      })}
    </ul>
  )
}

/* -------------------------------------------------------- ROC / PR curves */
export function CurveChart({ points, xKey, yKey, xLabel, yLabel, diagonal = false, baseline, height = 260, name }) {
  if (!points?.length) return <NoData height={height} />
  return (
    <ResponsiveContainer width="100%" height={height}>
      <LineChart data={points} margin={{ top: 8, right: 16, left: -8, bottom: 34 }}>
        <CartesianGrid stroke={INK.grid} />
        <XAxis
          dataKey={xKey} type="number" domain={[0, 1]} {...AXIS}
          tickFormatter={(v) => v.toFixed(1)}
          label={{ value: xLabel, position: 'insideBottom', offset: -20, fill: INK.muted, fontSize: 11 }}
        />
        <YAxis
          type="number" domain={[0, 1]} {...AXIS} tickFormatter={(v) => v.toFixed(1)}
          label={{ value: yLabel, angle: -90, position: 'insideLeft', offset: 14, fill: INK.muted, fontSize: 11 }}
        />
        <Tooltip content={<ChartTooltip formatter={(v) => Number(v).toFixed(3)} />} />
        {diagonal && (
          <Line
            data={[{ [xKey]: 0, ref: 0 }, { [xKey]: 1, ref: 1 }]}
            dataKey="ref" name="Random guess" stroke={INK.axis}
            strokeDasharray="4 4" strokeWidth={2} dot={false} isAnimationActive={false}
          />
        )}
        {baseline != null && (
          <ReferenceLine
            y={baseline} stroke={INK.axis} strokeDasharray="4 4" strokeWidth={2}
            label={{ value: `Random guess (${baseline.toFixed(2)})`, fill: INK.muted, fontSize: 10, position: 'insideTopRight' }}
          />
        )}
        <Line
          type="monotone" dataKey={yKey} name={name} stroke={CATEGORICAL[0]}
          strokeWidth={2} dot={false} isAnimationActive={false}
        />
        <Legend verticalAlign="top" height={24} wrapperStyle={{ fontSize: 11 }} />
      </LineChart>
    </ResponsiveContainer>
  )
}

/* ------------------------------------------------------- confusion matrix */
export function ConfusionMatrix({ matrix }) {
  if (!matrix) return <NoData height={160} />
  const { tn = 0, fp = 0, fn = 0, tp = 0 } = matrix
  const total = tn + fp + fn + tp || 1
  const cells = [
    { label: 'True negative', value: tn, hint: 'Correctly identified as not an upsell candidate', good: true },
    { label: 'False positive', value: fp, hint: 'Flagged as an opportunity but is not one — wasted calls', good: false },
    { label: 'False negative', value: fn, hint: 'A real opportunity the model missed — lost revenue', good: false },
    { label: 'True positive', value: tp, hint: 'Correctly identified as an upsell candidate', good: true },
  ]
  return (
    <div className="grid grid-cols-2 gap-2">
      {cells.map((cell) => (
        <div
          key={cell.label}
          className={`rounded-md border p-3 ${cell.good ? 'border-emerald-200 bg-emerald-50/60' : 'border-red-200 bg-red-50/60'}`}
          title={cell.hint}
        >
          <p className="text-[11px] font-medium text-slate-600">{cell.label}</p>
          <p className="mt-0.5 text-lg font-semibold text-slate-900 tabular-nums">
            {cell.value.toLocaleString()}
          </p>
          <p className="text-[11px] text-slate-500">{((100 * cell.value) / total).toFixed(1)}% of test set</p>
          <p className="mt-1 text-[11px] leading-snug text-slate-500">{cell.hint}</p>
        </div>
      ))}
    </div>
  )
}

/* ------------------------------------------------------------ trend line */
export function TrendChart({ data, height = 240, xKey = 'date', series = [] }) {
  if (!data?.length) return <NoData height={height} />
  return (
    <ResponsiveContainer width="100%" height={height}>
      <LineChart data={data} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
        <CartesianGrid stroke={INK.grid} vertical={false} />
        <XAxis dataKey={xKey} {...AXIS} minTickGap={24} />
        <YAxis {...AXIS} allowDecimals={false} />
        <Tooltip content={<ChartTooltip />} />
        {series.length > 1 && <Legend wrapperStyle={{ fontSize: 11 }} />}
        {series.map((s, i) => (
          <Line
            key={s.key} type="monotone" dataKey={s.key} name={s.label}
            stroke={s.color || seriesColor(i)} strokeWidth={2}
            dot={{ r: 0 }} activeDot={{ r: 4 }} isAnimationActive={false}
          />
        ))}
      </LineChart>
    </ResponsiveContainer>
  )
}

export { PRIORITY_COLORS }
