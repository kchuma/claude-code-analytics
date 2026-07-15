import { useTheme } from '@mui/material'
import type { EChartsOption } from 'echarts'
import ReactECharts from 'echarts-for-react'

/** Thin ECharts wrapper: transparent background + theme-aware default text. */
export function EChart({ option, height = 300 }: { option: EChartsOption; height?: number }) {
  const theme = useTheme()
  const themed: EChartsOption = {
    backgroundColor: 'transparent',
    textStyle: { color: theme.palette.text.secondary },
    ...option,
  }
  return (
    <ReactECharts
      option={themed}
      notMerge
      lazyUpdate
      style={{ height, width: '100%' }}
    />
  )
}
