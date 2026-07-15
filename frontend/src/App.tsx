import { CssBaseline, ThemeProvider, useMediaQuery } from '@mui/material'
import type { PaletteMode } from '@mui/material'
import { useMemo, useState } from 'react'
import { AppLayout, type NavItem } from './components/AppLayout'
import { FilterProvider } from './state/filters'
import { makeTheme } from './theme'
import { DevExView } from './views/DevExView'
import { FinOpsView } from './views/FinOpsView'
import { LiveView } from './views/LiveView'
import { ManagerView } from './views/ManagerView'

const NAV: NavItem[] = [
  { key: 'manager', label: 'Manager' },
  { key: 'finops', label: 'FinOps' },
  { key: 'devex', label: 'DevEx' },
  { key: 'live', label: 'Live' },
]

function App() {
  const prefersDark = useMediaQuery('(prefers-color-scheme: dark)')
  const [override, setOverride] = useState<PaletteMode | null>(null)
  const mode: PaletteMode = override ?? (prefersDark ? 'dark' : 'light')
  const theme = useMemo(() => makeTheme(mode), [mode])
  const [active, setActive] = useState('manager')

  return (
    <ThemeProvider theme={theme}>
      <CssBaseline />
      <FilterProvider>
        <AppLayout
          items={NAV}
          active={active}
          onNavigate={setActive}
          mode={mode}
          onToggleMode={() => setOverride(mode === 'dark' ? 'light' : 'dark')}
        >
          {active === 'manager' && <ManagerView />}
          {active === 'finops' && <FinOpsView />}
          {active === 'devex' && <DevExView />}
          {active === 'live' && <LiveView />}
        </AppLayout>
      </FilterProvider>
    </ThemeProvider>
  )
}

export default App
