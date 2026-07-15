import { render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import type { Meta } from './api/types'

const META: Meta = {
  date_from: null,
  date_to: null,
  total_requests: 0,
  total_errors: 0,
  total_cost_usd: 0,
  distinct_users: 0,
  distinct_sessions: 0,
  models: [],
  practices: ['Backend Engineering'],
  levels: ['L5'],
  locations: ['Poland'],
}

beforeEach(() => {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string | URL) => {
      const body: unknown = String(url).includes('/meta') ? META : []
      return { ok: true, json: async () => body } as unknown as Response
    }),
  )
})

describe('App', () => {
  it('renders the sidebar navigation for all four personas', async () => {
    render(<App />)
    expect(await screen.findByText('Manager')).toBeInTheDocument()
    expect(screen.getByText('FinOps')).toBeInTheDocument()
    expect(screen.getByText('DevEx')).toBeInTheDocument()
    expect(screen.getByText('Live')).toBeInTheDocument()
  })

  it('shows an error state (not a blank screen) when the backend is unreachable', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => {
        throw new TypeError('network down')
      }),
    )
    render(<App />)
    // MUI Alert renders role="alert"; the view degrades instead of going blank.
    const alerts = await screen.findAllByRole('alert')
    expect(alerts.length).toBeGreaterThan(0)
  })
})
