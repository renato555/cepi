import { render, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import App from './App'

afterEach(() => vi.unstubAllGlobals())

test('shows the API health', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => Response.json({ status: 'ok', env: 'demo', database: 'ok' })),
  )
  render(<App />)
  expect(await screen.findByText('demo')).toBeInTheDocument()
})

test('says so when the API is unreachable', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => new Response(null, { status: 502 })))
  render(<App />)
  expect(await screen.findByRole('alert')).toHaveTextContent('502')
})
