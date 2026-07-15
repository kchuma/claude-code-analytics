// TypeScript mirror of the backend Pydantic response models (app/api/schemas.py).
// Hand-kept in one place so views never use `any`.

export interface Meta {
  date_from: string | null
  date_to: string | null
  total_requests: number
  total_errors: number
  total_cost_usd: number
  distinct_users: number
  distinct_sessions: number
  models: string[]
  practices: string[]
  levels: string[]
  locations: string[]
}

export interface ModelCost {
  model: string
  requests: number
  cost_usd: number
  input_tokens: number
  output_tokens: number
  cache_read_tokens: number
  cache_creation_tokens: number
}

export interface CostPoint {
  day: string
  cost_usd: number
  requests: number
  input_tokens: number
  output_tokens: number
}

export interface CacheEfficiency {
  model: string
  cache_read_tokens: number
  input_tokens: number
  cache_read_share: number
}

export interface VolumePoint {
  day: string
  requests: number
  errors: number
  error_rate: number
}

export interface AdoptionRow {
  group: string
  users: number
  requests: number
  cost_usd: number
}

export interface ActiveUsersPoint {
  day: string
  active_users: number
}

export interface SessionsPerUserRow {
  user_email: string
  sessions: number
  requests: number
  cost_usd: number
}

export interface TerminalRow {
  terminal_type: string
  users: number
  requests: number
}

export interface CliVersionRow {
  cli_version: string
  requests: number
}

export interface CostByRow {
  group: string
  cost_usd: number
  requests: number
}

export interface EffectiveCost {
  effective_cost_usd: number
  cache_read_tokens: number
  input_tokens: number
  cache_read_share: number
  est_input_saved_pct: number
}

export interface ErrorByStatusRow {
  status_code: string
  count: number
}

export interface ToolFunnelRow {
  tool_name: string
  decided: number
  accepted: number
  succeeded: number
}

export interface ToolSuccessRow {
  tool_name: string
  results: number
  success_rate: number
  p50_ms: number
  p90_ms: number
  p99_ms: number
}

export interface RejectionSourceRow {
  source: string
  count: number
}

export interface DepthBin {
  turns: number
  sessions: number
}

export interface SessionDepth {
  p50: number
  p90: number
  p99: number
  max: number
  histogram: DepthBin[]
}

export interface PromptLength {
  count: number
  p50: number
  p90: number
  p99: number
  min: number
  max: number
}

export interface HeatmapCell {
  dow: number
  hour: number
  prompts: number
}

export interface HistogramBin {
  lo: number
  hi: number
  count: number
}

export interface Histogram {
  metric: string
  scale: string
  count: number
  bins: HistogramBin[]
}

export interface LevelCorrelation {
  metric: string
  coefficient: number
  p_value: number
  n: number
  note: string
}

export interface PracticeCostRow {
  practice: string
  n_users: number
  mean_cost_per_user: number
  ci_low: number
  ci_high: number
}

export interface SeasonalityPoint {
  day: string
  observed: number
  trend: number | null
  seasonal: number | null
  resid: number | null
}

export interface LiveSnapshot {
  events_per_min: number
  events_total: number
  cost_today: number
  last_model: string | null
  last_event_ts: string | null
  last_anomaly: string | null
  model_mix: Record<string, number>
  streaming: boolean
}

export interface HistoryPoint {
  day: string
  cost: number
}

export interface ForecastPoint {
  day: string
  forecast: number
  lower: number
  upper: number
}

export interface CostForecast {
  history: HistoryPoint[]
  forecast: ForecastPoint[]
  backtest_mape: number | null
  horizon: number
}

export interface AnomalyRow {
  user_email: string
  day: string
  cost: number
  requests: number
  error_count: number
  off_hours_share: number
  score: number
  reason: string
}

export interface Filters {
  from?: string
  to?: string
  practice?: string
  level?: string
  location?: string
  model?: string
}
