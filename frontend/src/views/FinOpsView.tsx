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
import { StatTile, formatPct, formatUsd } from '../components/StatTile'
import { useApi } from '../hooks/useApi'
import { useFilters } from '../state/filters'

export function FinOpsView() {
  const { filters } = useFilters()
  const byModel = useApi((s) => api.costByModel(filters, s), [filters])
  const effective = useApi((s) => api.effectiveCost(filters, s), [filters])

  return (
    <Stack spacing={2}>
      <Typography variant="h6">FinOps — Cost</Typography>

      <AsyncBlock state={effective}>
        {(e) => (
          <Stack direction="row" spacing={2} sx={{ flexWrap: 'wrap' }}>
            <StatTile label="Effective cost" value={formatUsd(e.effective_cost_usd)} />
            <StatTile label="Cache read share" value={formatPct(e.cache_read_share)} />
            <StatTile
              label="Est. input saved"
              value={formatPct(e.est_input_saved_pct)}
              hint="assumes cache read ≈ 10% of input"
            />
          </Stack>
        )}
      </AsyncBlock>

      <AsyncBlock state={byModel} empty={(rows) => rows.length === 0}>
        {(rows) => (
          <Paper variant="outlined">
            <Table size="small">
              <TableHead>
                <TableRow>
                  <TableCell>Model</TableCell>
                  <TableCell align="right">Requests</TableCell>
                  <TableCell align="right">Cost</TableCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {rows.map((r) => (
                  <TableRow key={r.model}>
                    <TableCell>{r.model}</TableCell>
                    <TableCell align="right">{r.requests.toLocaleString()}</TableCell>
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
