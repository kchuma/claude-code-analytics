import { Paper, Typography } from '@mui/material'

interface Props {
  label: string
  value: string
  hint?: string
}

export function StatTile({ label, value, hint }: Props) {
  return (
    <Paper variant="outlined" sx={{ p: 2, minWidth: 160, flex: '1 1 160px' }}>
      <Typography variant="caption" color="text.secondary" sx={{ textTransform: 'uppercase' }}>
        {label}
      </Typography>
      <Typography variant="h5" sx={{ fontWeight: 600, mt: 0.5 }}>
        {value}
      </Typography>
      {hint && (
        <Typography variant="caption" color="text.secondary">
          {hint}
        </Typography>
      )}
    </Paper>
  )
}

export function formatUsd(n: number): string {
  return `$${n.toLocaleString(undefined, { maximumFractionDigits: 0 })}`
}

export function formatInt(n: number): string {
  return n.toLocaleString()
}

export function formatPct(fraction: number): string {
  return `${(fraction * 100).toFixed(1)}%`
}
