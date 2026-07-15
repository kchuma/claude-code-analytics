import { Box, MenuItem, TextField, Toolbar } from '@mui/material'
import { useCallback } from 'react'
import { api } from '../api/client'
import type { Filters } from '../api/types'
import { useApi } from '../hooks/useApi'
import { useFilters } from '../state/filters'

const ALL = '__all__'

export function FilterBar() {
  const { filters, setFilters } = useFilters()
  const meta = useApi(useCallback((s: AbortSignal) => api.meta({}, s), []), [])

  const update = (patch: Partial<Filters>) => setFilters({ ...filters, ...patch })
  const selectVal = (v: string | undefined) => v ?? ALL
  const onSelect =
    (key: keyof Filters) =>
    (e: { target: { value: string } }) =>
      update({ [key]: e.target.value === ALL ? undefined : e.target.value })

  const options = meta.data
  const dropdown = (
    key: 'practice' | 'level' | 'location',
    label: string,
    values: string[] | undefined,
  ) => (
    <TextField
      select
      size="small"
      label={label}
      value={selectVal(filters[key])}
      onChange={onSelect(key)}
      sx={{ minWidth: 150 }}
      disabled={!values}
    >
      <MenuItem value={ALL}>All</MenuItem>
      {(values ?? []).map((v) => (
        <MenuItem key={v} value={v}>
          {v}
        </MenuItem>
      ))}
    </TextField>
  )

  return (
    <Toolbar
      sx={{
        gap: 1.5,
        flexWrap: 'wrap',
        borderBottom: 1,
        borderColor: 'divider',
        py: 1.5,
      }}
    >
      <TextField
        type="date"
        size="small"
        label="From"
        slotProps={{ inputLabel: { shrink: true } }}
        value={filters.from ?? ''}
        onChange={(e) => update({ from: e.target.value || undefined })}
      />
      <TextField
        type="date"
        size="small"
        label="To"
        slotProps={{ inputLabel: { shrink: true } }}
        value={filters.to ?? ''}
        onChange={(e) => update({ to: e.target.value || undefined })}
      />
      {dropdown('practice', 'Practice', options?.practices)}
      {dropdown('level', 'Level', options?.levels)}
      {dropdown('location', 'Location', options?.locations)}
      <Box sx={{ flex: 1 }} />
    </Toolbar>
  )
}
