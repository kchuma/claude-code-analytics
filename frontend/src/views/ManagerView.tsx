import {
  Paper,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableRow,
  Typography,
} from '@mui/material'
import { api } from '../api/client'
import { AsyncBlock } from '../components/AsyncBlock'
import { formatInt, formatUsd } from '../components/StatTile'
import { useApi } from '../hooks/useApi'
import { useFilters } from '../state/filters'

export function ManagerView() {
  const { filters } = useFilters()
  const state = useApi((s) => api.adoption('practice', filters, s), [filters])

  return (
    <Stack spacing={2}>
      <Typography variant="h6">Manager — Adoption by practice</Typography>
      <AsyncBlock state={state} empty={(rows) => rows.length === 0}>
        {(rows) => (
          <Paper variant="outlined">
            <Table size="small">
              <TableHead>
                <TableRow>
                  <TableCell>Practice</TableCell>
                  <TableCell align="right">Engineers</TableCell>
                  <TableCell align="right">Requests</TableCell>
                  <TableCell align="right">Cost</TableCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {rows.map((r) => (
                  <TableRow key={r.group}>
                    <TableCell>{r.group}</TableCell>
                    <TableCell align="right">{formatInt(r.users)}</TableCell>
                    <TableCell align="right">{formatInt(r.requests)}</TableCell>
                    <TableCell align="right">{formatUsd(r.cost_usd)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </Paper>
        )}
      </AsyncBlock>
    </Stack>
  )
}
