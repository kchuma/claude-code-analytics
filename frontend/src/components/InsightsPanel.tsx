import { Paper, Typography } from '@mui/material'

/** Auto-computed, plainly-worded findings shown at the top of a persona view. */
export function InsightsPanel({ insights }: { insights: string[] }) {
  if (insights.length === 0) return null
  return (
    <Paper variant="outlined" sx={{ p: 2, bgcolor: 'action.hover' }}>
      <Typography variant="subtitle2" gutterBottom>
        Key insights
      </Typography>
      <ul style={{ margin: 0, paddingLeft: 18 }}>
        {insights.map((text) => (
          <li key={text}>
            <Typography variant="body2">{text}</Typography>
          </li>
        ))}
      </ul>
    </Paper>
  )
}
