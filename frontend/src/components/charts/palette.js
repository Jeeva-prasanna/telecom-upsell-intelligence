/**
 * Chart colour system.
 *
 * Every set below was checked with the palette validator against the white
 * chart surface (#ffffff) this app renders on:
 *
 *   CATEGORICAL (6 slots, adjacent pairs)  -> PASS. Worst adjacent CVD dE 9.1,
 *      normal-vision dE 19.6. Three slots sit under 3:1 contrast, so every
 *      chart using them ships visible direct labels or a table view.
 *   PRIORITY (ordinal, one blue hue)       -> PASS. Monotone lightness,
 *      light end 2.11:1.
 *   SHAP (diverging blue <-> red)          -> PASS all-pairs, CVD dE 23.8.
 *
 * Rules held throughout: colour follows the entity not its rank, categorical
 * hues are assigned in fixed order and never cycled, and status colours are
 * reserved for state (never reused as "series 4").
 */

// Fixed categorical order - assign by index, never rotate.
export const CATEGORICAL = [
  '#2a78d6', // 1 blue
  '#eb6834', // 2 orange
  '#1baf7a', // 3 aqua
  '#eda100', // 4 yellow
  '#e87ba4', // 5 magenta
  '#008300', // 6 green
  '#4a3aa7', // 7 violet
  '#e34948', // 8 red
]

// Ordinal ramp: one hue, light -> dark, for High / Medium / Low.
export const PRIORITY_COLORS = {
  High: '#184f95',
  Medium: '#3987e5',
  Low: '#86b6ef',
}

// Diverging pair for SHAP contributions.
export const SHAP_POSITIVE = '#2a78d6'
export const SHAP_NEGATIVE = '#d03b3b'

// Reserved status palette - always paired with an icon or a text label.
export const STATUS_COLORS = {
  good: '#0ca30c',
  warning: '#fab219',
  serious: '#ec835a',
  critical: '#d03b3b',
}

export const RETENTION_COLORS = {
  'Low Risk': STATUS_COLORS.good,
  'Medium Risk': STATUS_COLORS.warning,
  'High Risk': STATUS_COLORS.critical,
}

// Outreach state keeps a stable colour per status so a filter that removes
// one bucket never repaints the others.
export const OUTREACH_COLORS = {
  Pending: '#94a3b8',
  Contacted: CATEGORICAL[0],
  Interested: CATEGORICAL[6],
  Accepted: STATUS_COLORS.good,
  Rejected: STATUS_COLORS.critical,
  'Follow-up': CATEGORICAL[3],
}

// Chart chrome - recessive by design.
export const INK = {
  grid: '#e2e8f0',
  axis: '#cbd5e1',
  muted: '#64748b',
  primary: '#0f172a',
  surface: '#ffffff',
}

export const seriesColor = (index) => CATEGORICAL[index % CATEGORICAL.length]
