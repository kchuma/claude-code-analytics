import {
  Paper,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableRow,
  Typography,
  useTheme,
} from '@mui/material'
import type { EChartsOption } from 'echarts'
import { api } from '../api/client'
import type {
  CostByRow,
  CostForecast,
  CostPoint,
  EffectiveCost,
  ErrorByStatusRow,
  ModelCost,
  VolumePoint,
} from '../api/types'
import { AsyncBlock } from '../components/AsyncBlock'
import { ChartCard } from '../components/ChartCard'
import { EChart } from '../components/EChart'
import { InsightsPanel } from '../components/InsightsPanel'
import { StatTile, formatInt, formatPct, formatUsd } from '../components/StatTile'
import { useApi } from '../hooks/useApi'
import { useFilters } from '../state/filters'
import { axisStyle, chartColors } from '../utils/chart'

function finopsInsights(
  models: ModelCost[] | null,
  eff: EffectiveCost | null,
  users: CostByRow[] | null,
  errors: ErrorByStatusRow[] | null,
): string[] {
  const out: string[] = []
  if (models && models.length > 0) {
    const totalReq = models.reduce((s, m) => s + m.requests, 0)
    const totalCost = models.reduce((s, m) => s + m.cost_usd, 0)
    const opus = models.filter((m) => m.model.includes('opus'))
    const oReq = opus.reduce((s, m) => s + m.requests, 0)
    const oCost = opus.reduce((s, m) => s + m.cost_usd, 0)
    if (totalReq > 0 && totalCost > 0) {
      out.push(`Opus models are ${formatPct(oReq / totalReq)} of requests but ${formatPct(oCost / totalCost)} of spend.`)
    }
  }
  if (eff) {
    out.push(`Cache reads cover ${formatPct(eff.cache_read_share)} of input tokens, cutting effective input cost ~${formatPct(eff.est_input_saved_pct)}.`)
  }
  if (users && users.length > 0) {
    out.push(`Top spender: ${users[0].group} (${formatUsd(users[0].cost_usd)}).`)
  }
  if (errors && errors.length > 0) {
    const top = [...errors].sort((a, b) => b.count - a.count)[0]
    out.push(`Most frequent error status: ${top.status_code} (${formatInt(top.count)} errors).`)
  }
  return out
}

export function FinOpsView() {
  const { filters } = useFilters()
  const theme = useTheme()
  const c = chartColors(theme)

  const models = useApi((s) => api.costByModel(filters, s), [filters])
  const daily = useApi((s) => api.costOverTime(filters, s), [filters])
  const byPractice = useApi((s) => api.costBy('practice', 20, filters, s), [filters])
  const topUsers = useApi((s) => api.costBy('user', 10, filters, s), [filters])
  const effective = useApi((s) => api.effectiveCost(filters, s), [filters])
  const volume = useApi((s) => api.volumeOverTime(filters, s), [filters])
  const errors = useApi((s) => api.errorByStatus(filters, s), [filters])
  const anomalies = useApi((s) => api.anomalies(15, s), [])
  const forecast = useApi((s) => api.costForecast(s), [])

  const forecastOpt = (f: CostForecast): EChartsOption => {
    const x = [...f.history.map((h) => h.day), ...f.forecast.map((p) => p.day)]
    const hist: (number | null)[] = [
      ...f.history.map((h) => Number(h.cost.toFixed(2))),
      ...f.forecast.map(() => null),
    ]
    const fc: (number | null)[] = [
      ...f.history.map(() => null),
      ...f.forecast.map((p) => Number(p.forecast.toFixed(2))),
    ]
    const lowerBase: (number | null)[] = [
      ...f.history.map(() => null),
      ...f.forecast.map((p) => Number(p.lower.toFixed(2))),
    ]
    const span: (number | null)[] = [
      ...f.history.map(() => null),
      ...f.forecast.map((p) => Number((p.upper - p.lower).toFixed(2))),
    ]
    const mape = f.backtest_mape === null ? 'n/a' : `${(f.backtest_mape * 100).toFixed(1)}%`
    interface TP { axisValue?: string; seriesName?: string; value?: number | null }
    return {
      tooltip: {
        trigger: 'axis',
        formatter: (raw: unknown) => {
          const arr = raw as TP[]
          const head = arr[0]?.axisValue ?? ''
          const lines = arr
            .filter((p) => (p.seriesName === 'History' || p.seriesName === 'Forecast') && p.value != null)
            .map((p) => `${p.seriesName}: $${p.value}`)
          return `${head}<br/>${lines.join('<br/>')}<br/><i>backtest MAPE: ${mape}</i>`
        },
      },
      legend: { data: ['History', 'Forecast'], textStyle: { color: c.text } },
      grid: { left: 52, right: 16, top: 34, bottom: 40 },
      xAxis: { type: 'category', data: x, ...axisStyle(theme) },
      yAxis: { type: 'value', name: 'USD/day', ...axisStyle(theme) },
      series: [
        { name: 'History', type: 'line', data: hist, showSymbol: false, itemStyle: { color: c.series[0] } },
        { name: 'Forecast', type: 'line', data: fc, showSymbol: false,
          lineStyle: { type: 'dashed', color: c.series[2] }, itemStyle: { color: c.series[2] } },
        { name: 'lower', type: 'line', data: lowerBase, stack: 'conf', showSymbol: false,
          lineStyle: { opacity: 0 }, silent: true },
        { name: 'band', type: 'line', data: span, stack: 'conf', showSymbol: false,
          lineStyle: { opacity: 0 }, areaStyle: { color: c.series[2], opacity: 0.15 }, silent: true },
      ],
    }
  }

  const lineOpt = (rows: CostPoint[]): EChartsOption => ({
    tooltip: { trigger: 'axis' },
    grid: { left: 52, right: 16, top: 20, bottom: 28 },
    xAxis: { type: 'category', data: rows.map((r) => r.day), ...axisStyle(theme) },
    yAxis: { type: 'value', ...axisStyle(theme) },
    series: [{
      type: 'line', smooth: true, showSymbol: false,
      data: rows.map((r) => Number(r.cost_usd.toFixed(2))),
      areaStyle: { opacity: 0.15 }, itemStyle: { color: c.series[0] },
    }],
  })

  const donutOpt = (rows: ModelCost[]): EChartsOption => ({
    tooltip: { trigger: 'item', formatter: '{b}: ${c} ({d}%)' },
    color: c.series,
    series: [{
      type: 'pie', radius: ['40%', '70%'],
      data: rows.map((r) => ({ name: r.model, value: Number(r.cost_usd.toFixed(2)) })),
      label: { color: c.text },
    }],
  })

  const practiceOpt = (rows: CostByRow[]): EChartsOption => ({
    tooltip: { trigger: 'axis' },
    grid: { left: 60, right: 16, top: 20, bottom: 56 },
    xAxis: { type: 'category', data: rows.map((r) => r.group), ...axisStyle(theme),
      axisLabel: { color: c.text, rotate: 20 } },
    yAxis: { type: 'value', ...axisStyle(theme) },
    series: [{ type: 'bar', data: rows.map((r) => Number(r.cost_usd.toFixed(2))),
      itemStyle: { color: c.series[1] } }],
  })

  const errorRateOpt = (rows: VolumePoint[]): EChartsOption => ({
    tooltip: { trigger: 'axis', valueFormatter: (v) => `${(Number(v) * 100).toFixed(2)}%` },
    grid: { left: 52, right: 16, top: 20, bottom: 28 },
    xAxis: { type: 'category', data: rows.map((r) => r.day), ...axisStyle(theme) },
    yAxis: { type: 'value', ...axisStyle(theme) },
    series: [{
      type: 'line', smooth: true, showSymbol: false,
      data: rows.map((r) => r.error_rate), itemStyle: { color: c.series[4] },
    }],
  })

  return (
    <Stack spacing={2}>
      <Typography variant="h6">FinOps overview</Typography>
      <InsightsPanel
        insights={finopsInsights(models.data, effective.data, topUsers.data, errors.data)}
      />

      <AsyncBlock state={effective}>
        {(e) => (
          <Stack direction="row" spacing={2} sx={{ flexWrap: 'wrap' }}>
            <StatTile label="Effective cost" value={formatUsd(e.effective_cost_usd)} />
            <StatTile label="Cache read share" value={formatPct(e.cache_read_share)} />
            <StatTile label="Est. input saved" value={formatPct(e.est_input_saved_pct)}
              hint="assumes cache read ≈ 10% of input" />
          </Stack>
        )}
      </AsyncBlock>

      <ChartCard title="Cost forecast (14-day)" subtitle="Holt-Winters with 95% band; MAPE in tooltip">
        <AsyncBlock state={forecast} empty={(f) => f.history.length === 0}>
          {(f) => <EChart option={forecastOpt(f)} height={320} />}
        </AsyncBlock>
      </ChartCard>

      <Stack direction="row" spacing={2} sx={{ flexWrap: 'wrap' }}>
        <ChartCard title="Daily cost">
          <AsyncBlock state={daily} empty={(r) => r.length === 0}>
            {(rows) => <EChart option={lineOpt(rows)} />}
          </AsyncBlock>
        </ChartCard>
        <ChartCard title="Cost by model">
          <AsyncBlock state={models} empty={(r) => r.length === 0}>
            {(rows) => <EChart option={donutOpt(rows)} />}
          </AsyncBlock>
        </ChartCard>
      </Stack>

      <Stack direction="row" spacing={2} sx={{ flexWrap: 'wrap' }}>
        <ChartCard title="Cost by practice">
          <AsyncBlock state={byPractice} empty={(r) => r.length === 0}>
            {(rows) => <EChart option={practiceOpt(rows)} />}
          </AsyncBlock>
        </ChartCard>
        <ChartCard title="Error rate over time" subtitle="api_errors ÷ api_requests per day">
          <AsyncBlock state={volume} empty={(r) => r.length === 0}>
            {(rows) => <EChart option={errorRateOpt(rows)} />}
          </AsyncBlock>
        </ChartCard>
      </Stack>

      <ChartCard
        title="Cost & usage anomalies"
        subtitle="IsolationForest + robust z-score, per user-day"
        minWidth={320}
      >
        <AsyncBlock state={anomalies} empty={(r) => r.length === 0}>
          {(rows) => (
            <Paper variant="outlined" sx={{ mt: 1 }}>
              <Table size="small">
                <TableHead>
                  <TableRow>
                    <TableCell>Day</TableCell>
                    <TableCell>User</TableCell>
                    <TableCell align="right">Cost</TableCell>
                    <TableCell align="right">Requests</TableCell>
                    <TableCell align="right">Errors</TableCell>
                    <TableCell>Why it's flagged</TableCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {rows.map((r) => (
                    <TableRow key={`${r.user_email}-${r.day}`}>
                      <TableCell>{r.day}</TableCell>
                      <TableCell>{r.user_email}</TableCell>
                      <TableCell align="right">{formatUsd(r.cost)}</TableCell>
                      <TableCell align="right">{formatInt(r.requests)}</TableCell>
                      <TableCell align="right">{formatInt(r.error_count)}</TableCell>
                      <TableCell>{r.reason}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </Paper>
          )}
        </AsyncBlock>
      </ChartCard>

      <ChartCard title="Top 10 users by cost" minWidth={320}>
        <AsyncBlock state={topUsers} empty={(r) => r.length === 0}>
          {(rows) => (
            <Paper variant="outlined" sx={{ mt: 1 }}>
              <Table size="small">
                <TableHead>
                  <TableRow>
                    <TableCell>User</TableCell>
                    <TableCell align="right">Requests</TableCell>
                    <TableCell align="right">Cost</TableCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {rows.map((r) => (
                    <TableRow key={r.group}>
                      <TableCell>{r.group}</TableCell>
                      <TableCell align="right">{formatInt(r.requests)}</TableCell>
                      <TableCell align="right">{formatUsd(r.cost_usd)}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </Paper>
          )}
        </AsyncBlock>
      </ChartCard>
    </Stack>
  )
}
