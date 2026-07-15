import DarkModeIcon from '@mui/icons-material/DarkMode'
import LightModeIcon from '@mui/icons-material/LightMode'
import {
  AppBar,
  Box,
  Drawer,
  IconButton,
  List,
  ListItemButton,
  ListItemText,
  Toolbar,
  Typography,
} from '@mui/material'
import type { PaletteMode } from '@mui/material'
import type { ReactNode } from 'react'
import { FilterBar } from './FilterBar'

const DRAWER_WIDTH = 200

export interface NavItem {
  key: string
  label: string
}

interface Props {
  items: NavItem[]
  active: string
  onNavigate: (key: string) => void
  mode: PaletteMode
  onToggleMode: () => void
  children: ReactNode
}

export function AppLayout({ items, active, onNavigate, mode, onToggleMode, children }: Props) {
  return (
    <Box sx={{ display: 'flex' }}>
      <AppBar position="fixed" sx={{ zIndex: (t) => t.zIndex.drawer + 1 }}>
        <Toolbar variant="dense">
          <Typography variant="h6" sx={{ flex: 1, fontWeight: 700 }}>
            Claude Code Usage Analytics
          </Typography>
          <IconButton color="inherit" onClick={onToggleMode} aria-label="toggle theme">
            {mode === 'dark' ? <LightModeIcon /> : <DarkModeIcon />}
          </IconButton>
        </Toolbar>
      </AppBar>

      <Drawer
        variant="permanent"
        sx={{
          width: DRAWER_WIDTH,
          flexShrink: 0,
          [`& .MuiDrawer-paper`]: { width: DRAWER_WIDTH, boxSizing: 'border-box' },
        }}
      >
        <Toolbar variant="dense" />
        <List>
          {items.map((item) => (
            <ListItemButton
              key={item.key}
              selected={item.key === active}
              onClick={() => onNavigate(item.key)}
            >
              <ListItemText primary={item.label} />
            </ListItemButton>
          ))}
        </List>
      </Drawer>

      <Box component="main" sx={{ flexGrow: 1, minWidth: 0 }}>
        <Toolbar variant="dense" />
        <FilterBar />
        <Box sx={{ p: 2 }}>{children}</Box>
      </Box>
    </Box>
  )
}
