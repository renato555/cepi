import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { createMemoryRouter, Link } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { afterEach, expect, test, vi } from 'vitest'
import type { ConnectedApp } from './api'
import Settings from './Settings'

const MCP_URL = 'https://cepi.example/mcp'

const CLAUDE: ConnectedApp = {
  id: '00000000-0000-4000-8000-00000000000a',
  name: 'Claude Code',
  connected_at: '2026-12-01T12:00:00Z',
  last_used_at: '2026-12-20T12:00:00Z',
}

const NO_TARGETS = { calories: null, protein: null, carbs: null, fat: null }

type Failing = { method: string; status: number }

/** The settings part of the API, with one kind of request failing if asked. */
function fakeApi({ text = '', apps = [CLAUDE], failing }: { text?: string; apps?: ConnectedApp[]; failing?: Failing } = {}) {
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    const method = init?.method ?? 'GET'
    if (failing?.method === method) return new Response(null, { status: failing.status })
    if (url === '/api/targets') return Response.json(init?.body ? { ...NO_TARGETS, ...JSON.parse(String(init.body)) } : NO_TARGETS)
    if (method !== 'GET') return new Response(null, { status: 204 })
    if (url === '/api/household') return Response.json({ members: [{ id: 'me', name: 'Ana', me: true }], invitations: [] })
    if (url === '/api/invitations') return Response.json([])
    return url === '/api/preferences' ? Response.json({ text }) : Response.json({ mcp_url: MCP_URL, apps })
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

function renderSettings(onSignedOut = () => {}) {
  const page = (
    <>
      <Link to="/">Home</Link>
      <Settings onSignedOut={onSignedOut} />
    </>
  )
  const router = createMemoryRouter(
    [
      { path: '/', element: <p>The gallery</p> },
      { path: '/settings', element: page },
    ],
    { initialEntries: ['/settings'] },
  )
  return render(<RouterProvider router={router} />)
}

const preferences = () => screen.findByRole('textbox', { name: 'Preferences' })

afterEach(() => vi.unstubAllGlobals())

test('preferences: shows the text and saves a change', async () => {
  const fetchMock = fakeApi({ text: '- No coriander' })
  renderSettings()
  expect(await preferences()).toHaveValue('- No coriander')
  const save = screen.getByRole('button', { name: 'Save' })
  expect(save).toBeDisabled()

  fireEvent.change(await preferences(), { target: { value: '- No coriander\n- Loves lemon' } })
  fireEvent.click(save)
  expect(await screen.findByText('Saved')).toBeInTheDocument()
  const [, init] = fetchMock.mock.calls.find(([, i]) => i?.method === 'PUT')!
  expect(JSON.parse(String(init!.body))).toEqual({ text: '- No coriander\n- Loves lemon' })
  expect(save).toBeDisabled()
})

test('preferences: signed out while typing keeps the text and offers to sign in', async () => {
  fakeApi({ failing: { method: 'PUT', status: 401 } })
  renderSettings()
  fireEvent.change(await preferences(), { target: { value: 'Quick dinners' } })
  fireEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Nothing you typed is lost')
  expect(screen.getByRole('link', { name: /Sign in again/ })).toHaveAttribute('target', '_blank')
  expect(await preferences()).toHaveValue('Quick dinners')
  expect(screen.getByRole('button', { name: 'Save' })).toBeEnabled()
})

test('preferences: leaving with unsaved changes asks first', async () => {
  fakeApi()
  renderSettings()
  fireEvent.change(await preferences(), { target: { value: 'Quick dinners' } })
  fireEvent.click(screen.getByRole('link', { name: 'Home' }))
  fireEvent.click(await screen.findByRole('button', { name: 'Keep editing' }))
  expect(await preferences()).toHaveValue('Quick dinners')

  fireEvent.click(screen.getByRole('link', { name: 'Home' }))
  fireEvent.click(await screen.findByRole('button', { name: 'Leave' }))
  expect(await screen.findByText('The gallery')).toBeInTheDocument()
})

test('targets: saves what is filled in, and leaving with unsaved ones asks first', async () => {
  const fetchMock = fakeApi()
  renderSettings()
  fireEvent.change(await screen.findByLabelText('Protein (g)'), { target: { value: '150' } })
  fireEvent.click(screen.getByRole('link', { name: 'Home' }))
  fireEvent.click(await screen.findByRole('button', { name: 'Keep editing' }))

  const save = screen.getByRole('button', { name: 'Save targets' })
  fireEvent.click(save)
  expect(await screen.findByText('Saved')).toBeInTheDocument()
  const [url, init] = fetchMock.mock.calls.find(([, i]) => i?.method === 'PUT')!
  expect([url, JSON.parse(String(init!.body))]).toEqual(['/api/targets', { protein: 150 }])
  expect(save).toBeDisabled()

  fireEvent.click(screen.getByRole('link', { name: 'Home' }))
  expect(await screen.findByText('The gallery')).toBeInTheDocument()
})

test('targets: a problem shows at its field', async () => {
  const problem = { loc: ['body', 'fat'], type: 'float_type', msg: 'x' }
  const working = fakeApi()
  renderSettings()
  fireEvent.change(await screen.findByLabelText('Fat (g)'), { target: { value: 'low' } })
  working.mockImplementation(async () => Response.json({ detail: [problem] }, { status: 422 }))
  fireEvent.click(screen.getByRole('button', { name: 'Save targets' }))
  await waitFor(() => expect(screen.getByLabelText('Fat (g)')).toHaveAccessibleDescription(/Write a number/))
  expect(screen.getByLabelText('Fat (g)')).toHaveValue('low')
})

test('shows the address for Claude and the command, and copies them', async () => {
  const writeText = vi.fn(async () => {})
  vi.stubGlobal('navigator', { ...navigator, clipboard: { writeText } })
  fakeApi()
  renderSettings()
  const command = `claude mcp add --transport http --scope user cepi ${MCP_URL}`
  expect(await screen.findByText(MCP_URL)).toBeInTheDocument()
  expect(screen.getByText(command)).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Copy the command' }))
  expect(await screen.findByRole('button', { name: 'Copied' })).toBeInTheDocument()
  expect(writeText).toHaveBeenCalledWith(command)
})

test('connected apps: Disconnect asks, then removes the app', async () => {
  const fetchMock = fakeApi()
  renderSettings()
  const app = (await screen.findByText('Claude Code')).closest('li')!
  expect(app).toHaveTextContent('Connected 1 Dec 2026, last used 20 Dec 2026')

  fireEvent.click(screen.getByRole('button', { name: 'Disconnect Claude Code' }))
  fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Cancel' }))
  expect(fetchMock.mock.calls.some(([, i]) => i?.method === 'DELETE')).toBe(false)

  fireEvent.click(screen.getByRole('button', { name: 'Disconnect Claude Code' }))
  fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Disconnect' }))
  expect(await screen.findByText('No app is connected.')).toBeInTheDocument()
  expect(screen.queryByText('Claude Code')).not.toBeInTheDocument()
  expect(fetchMock.mock.calls.some(([u, i]) => i?.method === 'DELETE' && u === `/api/connected-apps/${CLAUDE.id}`)).toBe(true)
})

test.each([401, 500])('connected apps: a disconnect that fails (%i) says it is still connected', async (status) => {
  fakeApi({ failing: { method: 'DELETE', status } })
  renderSettings()
  fireEvent.click(await screen.findByRole('button', { name: 'Disconnect Claude Code' }))
  fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Disconnect' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Claude Code is still connected.')
  expect(screen.getByText('Claude Code')).toBeInTheDocument()
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
})

test('a session that has ended goes back to signing in; another error is shown', async () => {
  fakeApi({ failing: { method: 'GET', status: 401 } })
  const onSignedOut = vi.fn()
  const { unmount } = renderSettings(onSignedOut)
  await waitFor(() => expect(onSignedOut).toHaveBeenCalledOnce())
  unmount()

  fakeApi({ failing: { method: 'GET', status: 500 } })
  renderSettings()
  expect(await screen.findByRole('alert')).toHaveTextContent('500')
})
