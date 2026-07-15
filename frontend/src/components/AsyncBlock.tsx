import { Alert, Box, CircularProgress, Typography } from '@mui/material'
import type { ReactNode } from 'react'
import type { AsyncState } from '../hooks/useApi'

interface Props<T> {
  state: AsyncState<T>
  children: (data: T) => ReactNode
  empty?: (data: T) => boolean
}

/** Renders loading / error / empty / content for a useApi() state. */
export function AsyncBlock<T>({ state, children, empty }: Props<T>) {
  if (state.loading && state.data === null) {
    return (
      <Box sx={{ display: 'flex', justifyContent: 'center', p: 4 }}>
        <CircularProgress size={28} />
      </Box>
    )
  }
  if (state.error !== null) {
    return (
      <Alert severity="error" sx={{ my: 1 }}>
        {state.error}
      </Alert>
    )
  }
  if (state.data === null || (empty && empty(state.data))) {
    return (
      <Typography variant="body2" color="text.secondary" sx={{ p: 2 }}>
        No data for the current filters.
      </Typography>
    )
  }
  return <>{children(state.data)}</>
}
