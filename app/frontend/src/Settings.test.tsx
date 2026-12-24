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

type Failing = { method: string; status: number }

/** The settings part of the API, with one kind of request failing if asked. */
function fakeApi({ text = '', apps = [CLAUDE], failing }: { text?: string; apps?: ConnectedApp[]; failing?: Failing } = {}) {
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    const method = init?.method ?? 'GET'
    if (failing?.method === method) return new Response(null, { status: failing.status })
    if (method !== 'GET') return new Response(null, { status: 204 })
    if (url === '/api/household') return Response.json({ members: [{ id: 'me', name: 'Ana', me: true }], invitations: [] })
    if (url === '/api/invite-links') return Response.json([])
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

test('no app is connected: shows the address, copies it, and leads to how it is done in each app', async () => {
  const writeText = vi.fn(async () => {})
  vi.stubGlobal('navigator', { ...navigator, clipboard: { writeText } })
  fakeApi({ apps: [] })
  renderSettings()
  expect(await screen.findByRole('heading', { name: 'Connect your AI assistant' })).toBeInTheDocument()
  expect(screen.getByText(MCP_URL)).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Copy the address' }))
  expect(await screen.findByRole('button', { name: 'Copied' })).toBeInTheDocument()
  expect(writeText).toHaveBeenCalledWith(MCP_URL)
  for (const name of ['ChatGPT', 'Claude', 'Claude Code'])
    expect(screen.getByRole('link', { name })).toHaveAttribute('target', '_blank')
})

test('an app is connected: how to connect another one is folded away', async () => {
  fakeApi()
  renderSettings()
  expect(await screen.findByRole('heading', { name: 'Your AI assistant' })).toBeInTheDocument()
  const folded = screen.getByText('Connect another app').closest('details')!
  expect(folded).not.toHaveAttribute('open')
  expect(folded).toHaveTextContent(MCP_URL)
})

test('the account: Delete asks, then deletes it and signs out', async () => {
  const fetchMock = fakeApi()
  const onSignedOut = vi.fn()
  renderSettings(onSignedOut)
  const deletes = () => fetchMock.mock.calls.filter(([u, i]) => i?.method === 'DELETE' && u === '/api/me').length

  fireEvent.click(await screen.findByRole('button', { name: 'Delete account' }))
  const dialog = within(screen.getByRole('dialog'))
  expect(dialog.getByText('Your groceries are deleted too.')).toBeInTheDocument()
  fireEvent.click(dialog.getByRole('button', { name: 'Cancel' }))
  expect(deletes()).toBe(0)

  fireEvent.click(screen.getByRole('button', { name: 'Delete account' }))
  fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Delete account' }))
  await waitFor(() => expect(onSignedOut).toHaveBeenCalled())
  expect(deletes()).toBe(1)
})

test('the account: says so when it was not deleted', async () => {
  fakeApi({ failing: { method: 'DELETE', status: 500 } })
  const onSignedOut = vi.fn()
  renderSettings(onSignedOut)
  fireEvent.click(await screen.findByRole('button', { name: 'Delete account' }))
  fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Delete account' }))
  expect(await screen.findByRole('alert')).toHaveTextContent("Your account wasn't deleted")
  expect(onSignedOut).not.toHaveBeenCalled()
})

test('connected apps: Disconnect asks, then removes the app', async () => {
  const fetchMock = fakeApi()
  renderSettings()
  const app = (await screen.findByText('Claude Code', { selector: 'strong' })).closest('li')!
  expect(app).toHaveTextContent('Connected 1 Dec 2026, last used 20 Dec 2026')

  fireEvent.click(screen.getByRole('button', { name: 'Disconnect Claude Code' }))
  fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Cancel' }))
  expect(fetchMock.mock.calls.some(([, i]) => i?.method === 'DELETE')).toBe(false)

  fireEvent.click(screen.getByRole('button', { name: 'Disconnect Claude Code' }))
  fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Disconnect' }))
  expect(await screen.findByRole('heading', { name: 'Connect your AI assistant' })).toBeInTheDocument()
  expect(screen.queryByText('Claude Code', { selector: 'strong' })).not.toBeInTheDocument()
  expect(fetchMock.mock.calls.some(([u, i]) => i?.method === 'DELETE' && u === `/api/connected-apps/${CLAUDE.id}`)).toBe(true)
})

test.each([401, 500])('connected apps: a disconnect that fails (%i) says it is still connected', async (status) => {
  fakeApi({ failing: { method: 'DELETE', status } })
  renderSettings()
  fireEvent.click(await screen.findByRole('button', { name: 'Disconnect Claude Code' }))
  fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Disconnect' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Claude Code is still connected.')
  expect(screen.getByText('Claude Code', { selector: 'strong' })).toBeInTheDocument()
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
