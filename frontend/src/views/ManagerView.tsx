import { Stack, Typography, useTheme } from '@mui/material'
import type { EChartsOption } from 'echarts'
import { api } from '../api/client'
import type { ActiveUsersPoint, AdoptionRow, TerminalRow } from '../api/types'
import { AsyncBlock } from '../components/AsyncBlock'
import { ChartCard } from '../components/ChartCard'
import { EChart } from '../components/EChart'
import { InsightsPanel } from '../components/InsightsPanel'
import { StatTile, formatInt, formatPct, formatUsd } from '../components/StatTile'
import { useApi } from '../hooks/useApi'
import { useFilters } from '../state/filters'
import { axisStyle, chartColors, sortLevels } from '../utils/chart'

function managerInsights(
  practices: AdoptionRow[] | null,
  terminals: TerminalRow[] | null,
): string[] {
  const out: string[] = []
  if (practices && practices.length > 0) {
    const users = practices.reduce((s, r) => s + r.users, 0)
    const cost = practices.reduce((s, r) => s + r.cost_usd, 0)
    out.push(`${formatInt(users)} engineers active across ${practices.length} practices.`)
    const top = [...practices].sort((a, b) => b.cost_usd - a.cost_usd)[0]
    if (top && cost > 0) {
      out.push(`Highest-spending practice: ${top.group} (${formatUsd(top.cost_usd)}, ${formatPct(top.cost_usd / cost)} of spend).`)
    }
  }
  if (terminals && terminals.length > 0) {
    const total = terminals.reduce((s, r) => s + r.requests, 0)
    const top = [...terminals].sort((a, b) => b.requests - a.requests)[0]
    if (top && total > 0) {
      out.push(`Most-used editor: ${top.terminal_type} (${formatPct(top.requests / total)} of requests).`)
    }
  }
  return out
}

export function ManagerView() {
  const { filters } = useFilters()
  const theme = useTheme()
  const c = chartColors(theme)

  const practices = useApi((s) => api.adoption('practice', filters, s), [filters])
  const levels = useApi((s) => api.adoption('level', filters, s), [filters])
  const active = useApi((s) => api.activeUsers(filters, s), [filters])
  const terminals = useApi((s) => api.terminalShare(filters, s), [filters])

  const activeOpt = (rows: ActiveUsersPoint[]): EChartsOption => ({
    tooltip: { trigger: 'axis' },
    grid: { left: 44, right: 16, top: 20, bottom: 28 },
    xAxis: { type: 'category', data: rows.map((r) => r.day), ...axisStyle(theme) },
    yAxis: { type: 'value', ...axisStyle(theme) },
    series: [{
      type: 'line', smooth: true, showSymbol: false,
      data: rows.map((r) => r.active_users),
      areaStyle: { opacity: 0.15 }, itemStyle: { color: c.series[0] },
    }],
  })

  const barOpt = (rows: AdoptionRow[], value: (r: AdoptionRow) => number): EChartsOption => ({
    tooltip: { trigger: 'axis' },
    grid: { left: 56, right: 16, top: 20, bottom: 56 },
    xAxis: { type: 'category', data: rows.map((r) => r.group), ...axisStyle(theme),
      axisLabel: { color: c.text, rotate: 20 } },
    yAxis: { type: 'value', ...axisStyle(theme) },
    series: [{ type: 'bar', data: rows.map(value), itemStyle: { color: c.series[0] } }],
  })

  const terminalOpt = (rows: TerminalRow[]): EChartsOption => ({
    tooltip: { trigger: 'item' },
    color: c.series,
    series: [{
      type: 'pie', radius: ['40%', '70%'],
      data: rows.map((r) => ({ name: r.terminal_type, value: r.requests })),
      label: { color: c.text },
    }],
  })

  return (
    <Stack spacing={2}>
      <Typography variant="h6">Manager overview</Typography>
      <InsightsPanel insights={managerInsights(practices.data, terminals.data)} />

      <AsyncBlock state={practices} empty={(r) => r.length === 0}>
        {(rows) => (
          <Stack direction="row" spacing={2} sx={{ flexWrap: 'wrap' }}>
            <StatTile label="Engineers" value={formatInt(rows.reduce((s, r) => s + r.users, 0))} />
            <StatTile label="Requests" value={formatInt(rows.reduce((s, r) => s + r.requests, 0))} />
            <StatTile label="Total cost" value={formatUsd(rows.reduce((s, r) => s + r.cost_usd, 0))} />
          </Stack>
        )}
      </AsyncBlock>

      <Stack direction="row" spacing={2} sx={{ flexWrap: 'wrap' }}>
        <ChartCard title="Active users over time">
          <AsyncBlock state={active} empty={(r) => r.length === 0}>
            {(rows) => <EChart option={activeOpt(rows)} />}
          </AsyncBlock>
        </ChartCard>
        <ChartCard title="Editor / terminal share" subtitle="by request volume">
          <AsyncBlock state={terminals} empty={(r) => r.length === 0}>
            {(rows) => <EChart option={terminalOpt(rows)} />}
          </AsyncBlock>
        </ChartCard>
      </Stack>

      <Stack direction="row" spacing={2} sx={{ flexWrap: 'wrap' }}>
        <ChartCard title="Cost by practice">
          <AsyncBlock state={practices} empty={(r) => r.length === 0}>
            {(rows) => <EChart option={barOpt([...rows].sort((a, b) => b.cost_usd - a.cost_usd), (r) => r.cost_usd)} />}
          </AsyncBlock>
        </ChartCard>
        <ChartCard title="Requests by seniority level">
          <AsyncBlock state={levels} empty={(r) => r.length === 0}>
            {(rows) => <EChart option={barOpt(sortLevels(rows), (r) => r.requests)} />}
          </AsyncBlock>
        </ChartCard>
      </Stack>
    </Stack>
  )
}
