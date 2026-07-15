import { Stack, Typography, useTheme } from '@mui/material'
import type { EChartsOption } from 'echarts'
import { api } from '../api/client'
import type {
  HeatmapCell,
  Histogram,
  SessionDepth,
  ToolFunnelRow,
  ToolSuccessRow,
} from '../api/types'
import { AsyncBlock } from '../components/AsyncBlock'
import { ChartCard } from '../components/ChartCard'
import { EChart } from '../components/EChart'
import { InsightsPanel } from '../components/InsightsPanel'
import { formatPct } from '../components/StatTile'
import { useApi } from '../hooks/useApi'
import { useFilters } from '../state/filters'
import { axisStyle, chartColors } from '../utils/chart'

const DOW = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']

function devexInsights(
  success: ToolSuccessRow[] | null,
  heat: HeatmapCell[] | null,
  depth: SessionDepth | null,
): string[] {
  const out: string[] = []
  if (success && success.length > 0) {
    const worst = [...success].sort((a, b) => a.success_rate - b.success_rate)[0]
    out.push(`Least reliable tool: ${worst.tool_name} (${formatPct(worst.success_rate)} success).`)
  }
  if (heat && heat.length > 0) {
    const peak = [...heat].sort((a, b) => b.prompts - a.prompts)[0]
    out.push(`Peak activity: ${DOW[peak.dow]} at ${String(peak.hour).padStart(2, '0')}:00 UTC.`)
  }
  if (depth) {
    out.push(`Median session depth ${depth.p50} turns; p99 reaches ${depth.p99}.`)
  }
  return out
}

export function DevExView() {
  const { filters } = useFilters()
  const theme = useTheme()
  const c = chartColors(theme)

  const funnel = useApi((s) => api.toolFunnel(filters, s), [filters])
  const success = useApi((s) => api.toolSuccess(filters, s), [filters])
  const depth = useApi((s) => api.sessionDepth(filters, s), [filters])
  const prompts = useApi((s) => api.histogram('prompt_length', false, filters, s), [filters])
  const heat = useApi((s) => api.activityHeatmap(filters, s), [filters])

  const funnelOpt = (rows: ToolFunnelRow[]): EChartsOption => {
    const top = rows.slice(0, 10)
    return {
      tooltip: { trigger: 'axis' },
      legend: { data: ['Decided', 'Accepted', 'Succeeded'], textStyle: { color: c.text } },
      grid: { left: 56, right: 16, top: 34, bottom: 64 },
      xAxis: { type: 'category', data: top.map((r) => r.tool_name), ...axisStyle(theme),
        axisLabel: { color: c.text, rotate: 30 } },
      yAxis: { type: 'value', name: 'events', ...axisStyle(theme) },
      series: [
        { name: 'Decided', type: 'bar', data: top.map((r) => r.decided), itemStyle: { color: c.series[0] } },
        { name: 'Accepted', type: 'bar', data: top.map((r) => r.accepted), itemStyle: { color: c.series[1] } },
        { name: 'Succeeded', type: 'bar', data: top.map((r) => r.succeeded), itemStyle: { color: c.series[3] } },
      ],
    }
  }

  const successOpt = (rows: ToolSuccessRow[]): EChartsOption => {
    const sorted = [...rows].sort((a, b) => a.success_rate - b.success_rate)
    return {
      tooltip: { trigger: 'axis', valueFormatter: (v) => `${(Number(v) * 100).toFixed(1)}%` },
      grid: { left: 56, right: 16, top: 20, bottom: 64 },
      xAxis: { type: 'category', data: sorted.map((r) => r.tool_name), ...axisStyle(theme),
        axisLabel: { color: c.text, rotate: 30 } },
      yAxis: { type: 'value', name: '% success', min: 0, max: 1, ...axisStyle(theme),
        axisLabel: { color: c.text, formatter: (v: number) => `${(v * 100).toFixed(0)}%` } },
      series: [{ type: 'bar', data: sorted.map((r) => r.success_rate),
        itemStyle: { color: c.series[4] } }],
    }
  }

  const durationOpt = (rows: ToolSuccessRow[]): EChartsOption => {
    const top = [...rows].sort((a, b) => b.p99_ms - a.p99_ms).slice(0, 10)
    const clamp = (v: number) => Math.max(v, 0.1)
    return {
      tooltip: { trigger: 'axis' },
      legend: { data: ['p50', 'p90', 'p99'], textStyle: { color: c.text } },
      grid: { left: 64, right: 16, top: 34, bottom: 64 },
      xAxis: { type: 'category', data: top.map((r) => r.tool_name), ...axisStyle(theme),
        axisLabel: { color: c.text, rotate: 30 } },
      yAxis: { type: 'log', name: 'ms (log)', ...axisStyle(theme) },
      series: [
        { name: 'p50', type: 'bar', data: top.map((r) => clamp(r.p50_ms)), itemStyle: { color: c.series[0] } },
        { name: 'p90', type: 'bar', data: top.map((r) => clamp(r.p90_ms)), itemStyle: { color: c.series[2] } },
        { name: 'p99', type: 'bar', data: top.map((r) => clamp(r.p99_ms)), itemStyle: { color: c.series[4] } },
      ],
    }
  }

  const heatOpt = (rows: HeatmapCell[]): EChartsOption => {
    const max = Math.max(...rows.map((r) => r.prompts), 1)
    return {
      tooltip: { position: 'top' },
      grid: { left: 48, right: 16, top: 10, bottom: 60 },
      xAxis: { type: 'category', data: Array.from({ length: 24 }, (_, h) => String(h)),
        name: 'hour (UTC)', ...axisStyle(theme) },
      yAxis: { type: 'category', data: DOW, ...axisStyle(theme) },
      visualMap: { min: 0, max, calculable: true, orient: 'horizontal', left: 'center', bottom: 0,
        inRange: { color: ['#1e293b', c.series[0], '#fde68a'] }, textStyle: { color: c.text } },
      series: [{ type: 'heatmap', data: rows.map((r) => [r.hour, r.dow, r.prompts]) }],
    }
  }

  const depthOpt = (d: SessionDepth): EChartsOption => ({
    tooltip: { trigger: 'axis' },
    grid: { left: 52, right: 16, top: 20, bottom: 40 },
    xAxis: { type: 'category', data: d.histogram.map((b) => String(b.turns)), name: 'turns',
      ...axisStyle(theme) },
    yAxis: { type: 'value', name: 'sessions', ...axisStyle(theme) },
    series: [{ type: 'bar', data: d.histogram.map((b) => b.sessions), itemStyle: { color: c.series[1] } }],
  })

  const promptOpt = (h: Histogram): EChartsOption => ({
    tooltip: { trigger: 'axis' },
    grid: { left: 52, right: 16, top: 20, bottom: 40 },
    xAxis: { type: 'category', data: h.bins.map((b) => String(Math.round(b.lo))), name: 'chars',
      ...axisStyle(theme) },
    yAxis: { type: 'value', name: 'prompts', ...axisStyle(theme) },
    series: [{ type: 'bar', data: h.bins.map((b) => b.count), itemStyle: { color: c.series[5] } }],
  })

  return (
    <Stack spacing={2}>
      <Typography variant="h6">Developer Experience</Typography>
      <InsightsPanel insights={devexInsights(success.data, heat.data, depth.data)} />

      <ChartCard title="Tool funnel" subtitle="decided → accepted → succeeded (top 10 tools)">
        <AsyncBlock state={funnel} empty={(r) => r.length === 0}>
          {(rows) => <EChart option={funnelOpt(rows)} height={320} />}
        </AsyncBlock>
      </ChartCard>

      <Stack direction="row" spacing={2} sx={{ flexWrap: 'wrap' }}>
        <ChartCard title="Tool success rate" subtitle="lowest first">
          <AsyncBlock state={success} empty={(r) => r.length === 0}>
            {(rows) => <EChart option={successOpt(rows)} />}
          </AsyncBlock>
        </ChartCard>
        <ChartCard title="Tool duration percentiles" subtitle="log scale, ms">
          <AsyncBlock state={success} empty={(r) => r.length === 0}>
            {(rows) => <EChart option={durationOpt(rows)} />}
          </AsyncBlock>
        </ChartCard>
      </Stack>

      <ChartCard title="Activity heatmap" subtitle="prompts by weekday × hour (UTC)">
        <AsyncBlock state={heat} empty={(r) => r.length === 0}>
          {(rows) => <EChart option={heatOpt(rows)} height={280} />}
        </AsyncBlock>
      </ChartCard>

      <Stack direction="row" spacing={2} sx={{ flexWrap: 'wrap' }}>
        <ChartCard title="Session depth" subtitle="turns per session">
          <AsyncBlock state={depth}>{(d) => <EChart option={depthOpt(d)} />}</AsyncBlock>
        </ChartCard>
        <ChartCard title="Prompt length" subtitle="characters (lognormal)">
          <AsyncBlock state={prompts} empty={(h) => h.bins.length === 0}>
            {(h) => <EChart option={promptOpt(h)} />}
          </AsyncBlock>
        </ChartCard>
      </Stack>
    </Stack>
  )
}
