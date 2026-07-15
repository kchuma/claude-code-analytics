import { createTheme, type Theme, type PaletteMode } from '@mui/material'

export function makeTheme(mode: PaletteMode): Theme {
  return createTheme({
    palette: {
      mode,
      primary: { main: '#6366f1' },
      secondary: { main: '#0ea5e9' },
    },
    shape: { borderRadius: 10 },
    typography: { fontSize: 13 },
  })
}
