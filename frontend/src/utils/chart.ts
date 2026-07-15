import type { Theme } from '@mui/material'

/** Theme-aware colours so charts read in both light and dark mode. */
export function chartColors(theme: Theme) {
  return {
    text: theme.palette.text.secondary,
    axis: theme.palette.divider,
    series: [
      theme.palette.primary.main,
      theme.palette.secondary.main,
      '#f59e0b',
      '#10b981',
      '#ef4444',
      '#a855f7',
      '#14b8a6',
    ],
  }
}

/** Shared axis styling for a given theme. */
export function axisStyle(theme: Theme) {
  const c = chartColors(theme)
  return {
    axisLabel: { color: c.text },
    axisLine: { lineStyle: { color: c.axis } },
    splitLine: { lineStyle: { color: c.axis } },
  }
}

const LEVEL_RE = /^L(\d+)$/

/** Order levels L1..L10 numerically rather than lexically. */
export function sortLevels<T extends { group: string }>(rows: T[]): T[] {
  return [...rows].sort((a, b) => {
    const na = LEVEL_RE.exec(a.group)?.[1]
    const nb = LEVEL_RE.exec(b.group)?.[1]
    return Number(na ?? 0) - Number(nb ?? 0)
  })
}
