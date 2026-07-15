// Typed API client. One thin generic over fetch, plus a function per endpoint.

import type {
  ActiveUsersPoint,
  AdoptionRow,
  AnomalyRow,
  CostForecast,
  CacheEfficiency,
  CliVersionRow,
  CostByRow,
  CostPoint,
  EffectiveCost,
  ErrorByStatusRow,
  Filters,
  Histogram,
  HeatmapCell,
  LevelCorrelation,
  Meta,
  ModelCost,
  PracticeCostRow,
  PromptLength,
  RejectionSourceRow,
  SeasonalityPoint,
  SessionDepth,
  SessionsPerUserRow,
  TerminalRow,
  ToolFunnelRow,
  ToolSuccessRow,
  VolumePoint,
} from './types'

const BASE: string =
  (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? 'http://localhost:8000/api/v1'

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
    this.name = 'ApiError'
  }
}

type QueryValue = string | number | boolean | undefined | null

/** Build a `?a=b&c=d` string, skipping empty/undefined values. Exported for tests. */
export function buildQuery(params: Record<string, QueryValue>): string {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== '') {
      search.append(key, String(value))
    }
  }
  const qs = search.toString()
  return qs ? `?${qs}` : ''
}

async function apiGet<T>(
  path: string,
  filters: Filters,
  extra: Record<string, QueryValue> = {},
  signal?: AbortSignal,
): Promise<T> {
  const params: Record<string, QueryValue> = { ...extra }
  for (const [key, value] of Object.entries(filters)) {
    params[key] = value
  }
  let res: Response
  try {
    res = await fetch(`${BASE}${path}${buildQuery(params)}`, { signal })
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') throw err
    throw new ApiError(0, 'Cannot reach the API. Is the backend running?')
  }
  if (!res.ok) {
    throw new ApiError(res.status, `Request failed (${res.status})`)
  }
  return (await res.json()) as T
}

export const api = {
  meta: (f: Filters = {}, s?: AbortSignal) => apiGet<Meta>('/meta', f, {}, s),

  costByModel: (f: Filters, s?: AbortSignal) =>
    apiGet<ModelCost[]>('/metrics/cost-by-model', f, {}, s),
  costOverTime: (f: Filters, s?: AbortSignal) =>
    apiGet<CostPoint[]>('/metrics/cost-over-time', f, {}, s),
  cacheEfficiency: (f: Filters, s?: AbortSignal) =>
    apiGet<CacheEfficiency[]>('/metrics/cache-efficiency', f, {}, s),
  volumeOverTime: (f: Filters, s?: AbortSignal) =>
    apiGet<VolumePoint[]>('/metrics/volume-over-time', f, {}, s),

  adoption: (by: string, f: Filters, s?: AbortSignal) =>
    apiGet<AdoptionRow[]>('/manager/adoption', f, { by }, s),
  activeUsers: (f: Filters, s?: AbortSignal) =>
    apiGet<ActiveUsersPoint[]>('/manager/active-users-over-time', f, {}, s),
  sessionsPerUser: (f: Filters, s?: AbortSignal) =>
    apiGet<SessionsPerUserRow[]>('/manager/sessions-per-user', f, {}, s),
  terminalShare: (f: Filters, s?: AbortSignal) =>
    apiGet<TerminalRow[]>('/manager/terminal-share', f, {}, s),
  cliVersionShare: (f: Filters, s?: AbortSignal) =>
    apiGet<CliVersionRow[]>('/manager/cli-version-share', f, {}, s),

  costBy: (by: string, limit: number, f: Filters, s?: AbortSignal) =>
    apiGet<CostByRow[]>('/finops/cost-by', f, { by, limit }, s),
  effectiveCost: (f: Filters, s?: AbortSignal) =>
    apiGet<EffectiveCost>('/finops/effective-cost', f, {}, s),
  errorByStatus: (f: Filters, s?: AbortSignal) =>
    apiGet<ErrorByStatusRow[]>('/finops/error-by-status', f, {}, s),

  toolFunnel: (f: Filters, s?: AbortSignal) =>
    apiGet<ToolFunnelRow[]>('/devex/tool-funnel', f, {}, s),
  toolSuccess: (f: Filters, s?: AbortSignal) =>
    apiGet<ToolSuccessRow[]>('/devex/tool-success', f, {}, s),
  rejectionSources: (f: Filters, s?: AbortSignal) =>
    apiGet<RejectionSourceRow[]>('/devex/rejection-sources', f, {}, s),
  sessionDepth: (f: Filters, s?: AbortSignal) =>
    apiGet<SessionDepth>('/devex/session-depth', f, {}, s),
  promptLength: (f: Filters, s?: AbortSignal) =>
    apiGet<PromptLength>('/devex/prompt-length', f, {}, s),
  activityHeatmap: (f: Filters, s?: AbortSignal) =>
    apiGet<HeatmapCell[]>('/devex/activity-heatmap', f, {}, s),

  histogram: (metric: string, log: boolean, f: Filters, s?: AbortSignal) =>
    apiGet<Histogram>('/stats/histogram', f, { metric, log }, s),
  levelCorrelation: (metric: string, f: Filters, s?: AbortSignal) =>
    apiGet<LevelCorrelation>('/stats/correlation/level-usage', f, { metric }, s),
  practiceCost: (f: Filters, s?: AbortSignal) =>
    apiGet<PracticeCostRow[]>('/stats/practice-cost-comparison', f, {}, s),
  costSeasonality: (f: Filters, s?: AbortSignal) =>
    apiGet<SeasonalityPoint[]>('/stats/cost-seasonality', f, {}, s),

  anomalies: (limit: number, s?: AbortSignal) =>
    apiGet<AnomalyRow[]>('/ml/anomalies', {}, { limit }, s),
  costForecast: (s?: AbortSignal) => apiGet<CostForecast>('/forecast/cost', {}, {}, s),
}
