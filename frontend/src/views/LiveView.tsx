import { Alert, Stack, Typography } from '@mui/material'

export function LiveView() {
  return (
    <Stack spacing={2}>
      <Typography variant="h6">Live</Typography>
      <Alert severity="info">
        The live streaming view (events/min, running cost, model mix) is delivered in
        Phase 5 once the Redpanda replayer and in-process consumer are wired up.
      </Alert>
    </Stack>
  )
}
