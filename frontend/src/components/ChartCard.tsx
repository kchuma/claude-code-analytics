import { Paper, Typography } from '@mui/material'
import type { ReactNode } from 'react'

export function ChartCard({
  title,
  subtitle,
  children,
  minWidth = 340,
}: {
  title: string
  subtitle?: string
  children: ReactNode
  minWidth?: number
}) {
  return (
    <Paper variant="outlined" sx={{ p: 2, flex: `1 1 ${minWidth}px`, minWidth }}>
      <Typography variant="subtitle2">{title}</Typography>
      {subtitle && (
        <Typography variant="caption" color="text.secondary">
          {subtitle}
        </Typography>
      )}
      {children}
    </Paper>
  )
}
