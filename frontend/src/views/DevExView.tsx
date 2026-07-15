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
import { formatInt } from '../components/StatTile'
import { useApi } from '../hooks/useApi'
import { useFilters } from '../state/filters'

export function DevExView() {
  const { filters } = useFilters()
  const state = useApi((s) => api.toolFunnel(filters, s), [filters])

  return (
    <Stack spacing={2}>
      <Typography variant="h6">DevEx — Tool funnel</Typography>
      <AsyncBlock state={state} empty={(rows) => rows.length === 0}>
        {(rows) => (
          <Paper variant="outlined">
            <Table size="small">
              <TableHead>
                <TableRow>
                  <TableCell>Tool</TableCell>
                  <TableCell align="right">Decided</TableCell>
                  <TableCell align="right">Accepted</TableCell>
                  <TableCell align="right">Succeeded</TableCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {rows.map((r) => (
                  <TableRow key={r.tool_name}>
                    <TableCell>{r.tool_name}</TableCell>
                    <TableCell align="right">{formatInt(r.decided)}</TableCell>
                    <TableCell align="right">{formatInt(r.accepted)}</TableCell>
                    <TableCell align="right">{formatInt(r.succeeded)}</TableCell>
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
