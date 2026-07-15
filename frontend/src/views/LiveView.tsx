import { Alert, Chip, Stack, Typography, useTheme } from '@mui/material'
import type { EChartsOption } from 'echarts'
import { useEffect, useState } from 'react'
import { ChartCard } from '../components/ChartCard'
import { EChart } from '../components/EChart'
import { StatTile, formatInt } from '../components/StatTile'
import { useSSE } from '../hooks/useSSE'
import { axisStyle, chartColors } from '../utils/chart'

type ChipColor = 'default' | 'info' | 'success' | 'warning'

export function LiveView() {
  const theme = useTheme()
  const c = chartColors(theme)
  const { data, connected } = useSSE('/stream')
  const [history, setHistory] = useState<number[]>([])

  useEffect(() => {
    if (data) setHistory((h) => [...h.slice(-59), data.events_per_min])
  }, [data])

  const status: { label: string; color: ChipColor } = !connected
    ? { label: 'Reconnecting…', color: 'warning' }
    : !data
      ? { label: 'Connecting…', color: 'default' }
      : !data.streaming
        ? { label: 'Streaming disabled', color: 'default' }
        : data.events_per_min === 0 && data.events_total > 0
          ? { label: 'Replay finished / idle', color: 'info' }
          : { label: 'Live', color: 'success' }

  const sparkOpt: EChartsOption = {
    grid: { left: 40, right: 10, top: 10, bottom: 20 },
    xAxis: { type: 'category', data: history.map((_, i) => String(i)), show: false },
    yAxis: { type: 'value', ...axisStyle(theme) },
    series: [{
      type: 'line', data: history, smooth: true, showSymbol: false,
      areaStyle: { opacity: 0.15 }, itemStyle: { color: c.series[0] },
    }],
  }

  const mix = data?.model_mix ?? {}
  const mixOpt: EChartsOption = {
    tooltip: { trigger: 'item' },
    color: c.series,
    series: [{
      type: 'pie', radius: ['40%', '70%'],
      data: Object.entries(mix).map(([name, value]) => ({ name, value })),
      label: { color: c.text },
    }],
  }

  return (
    <Stack spacing={2}>
      <Stack direction="row" spacing={2} sx={{ alignItems: 'center' }}>
        <Typography variant="h6">Live</Typography>
        <Chip size="small" label={status.label} color={status.color} />
      </Stack>

      {data?.last_anomaly && (
        <Alert severity="warning">Anomaly: {data.last_anomaly}</Alert>
      )}

      <Stack direction="row" spacing={2} sx={{ flexWrap: 'wrap' }}>
        <StatTile label="Events / min" value={formatInt(data?.events_per_min ?? 0)} />
        <StatTile label="Events total" value={formatInt(data?.events_total ?? 0)} />
        <StatTile label="Cost today" value={`$${(data?.cost_today ?? 0).toFixed(2)}`} />
        <StatTile label="Last model" value={data?.last_model ?? '—'} />
      </Stack>

      <Stack direction="row" spacing={2} sx={{ flexWrap: 'wrap' }}>
        <ChartCard title="Events / min (rolling)">
          <EChart option={sparkOpt} height={200} />
        </ChartCard>
        <ChartCard title="Live model mix">
          <EChart option={mixOpt} height={200} />
        </ChartCard>
      </Stack>

      <Typography variant="caption" color="text.secondary">
        Start the stream with <code>make up-live</code> (=&nbsp;
        <code>STREAM_ENABLED=1 docker compose --profile live up</code>), then watch
        these numbers move. Plain <code>docker compose --profile live up</code>
        runs the broker + replayer but keeps the API in read-only batch mode.
      </Typography>
    </Stack>
  )
}
