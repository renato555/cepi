import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import App from './App'
import type { LinkInfo, OpenLink, User } from './api'

const ben: User = { id: 'ben', email: 'ben@example.com', name: 'Ben', picture_url: null, language: 'en' }
const HOME = { members: [{ id: 'ben', name: 'Ben', me: true, picture_url: null, language: 'en' }], invitations: [], links: [] }
const APP: LinkInfo = { household: false, invited_by: 'Ana', state: 'open' }
const HOUSEHOLD: LinkInfo = { household: true, invited_by: 'Ana', state: 'open' }

type Answer = object | number | (() => object | number)

/** Answers "METHOD url" with an object as JSON, or a number as a failure; anything else is 404. */
function fakeApi(answers: Record<string, Answer>) {
  const all: Record<string, Answer> = {
    'GET /api/me': 401,
    'GET /api/household': HOME,
    'GET /api/invitations': [],
    'GET /api/recipes': [],
    'GET /api/groceries': { items: [], usual: [] },
    'GET /api/groceries/suggestions': [],
    'GET /api/preferences': { text: '' },
    'GET /api/connected-apps': { mcp_url: 'https://cepi.example/mcp', apps: [] },
    'GET /api/invite-links': [],
    ...answers,
  }
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    const found = all[`${init?.method ?? 'GET'} ${url}`] ?? 404
    const answer = typeof found === 'function' ? found() : found
    return typeof answer === 'number' ? new Response(null, { status: answer }) : Response.json(answer)
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

const open = (path: string) => {
  window.history.replaceState(null, '', path)
  render(<App />)
}

beforeEach(() => localStorage.clear())
afterEach(() => vi.unstubAllGlobals())

// --- the link's page ------------------------------------------------------------------------------

test('a visitor reads who invites them, and signing in brings the link along in a form', async () => {
  const fetchMock = fakeApi({ 'POST /api/invite-links/look': APP })
  open('/invite#the-token')
  expect(await screen.findByRole('heading', { name: 'Ana invites you to CEPI' })).toBeInTheDocument()
  const form = screen.getByRole('button', { name: 'Sign in with Google' }).closest('form')!
  expect(form).toHaveAttribute('method', 'post')
  expect(form).toHaveAttribute('action', '/api/auth/google/login')
  expect(Object.fromEntries(new FormData(form))).toEqual({ invite: 'the-token', language: 'en' })
  // The header's would leave the link behind.
  expect(screen.queryByRole('link', { name: 'Sign in' })).not.toBeInTheDocument()
  expect(document.querySelector('meta[name=robots]')).toHaveAttribute('content', 'noindex')

  const [, sent] = fetchMock.mock.calls.find(([url]) => url === '/api/invite-links/look')!
  expect(sent?.body).toBe('{"token":"the-token"}')
  expect(fetchMock.mock.calls.every(([url]) => !url.includes('the-token'))).toBe(true)
})

test('a visitor can read the invitation in Croatian, and takes that along to the sign-in', async () => {
  fakeApi({ 'POST /api/invite-links/look': HOUSEHOLD })
  open('/invite#the-token')
  fireEvent.click(await screen.findByRole('button', { name: 'Hrvatski' }))
  expect(await screen.findByRole('heading', { name: 'Ana te poziva u svoje kućanstvo u CEPI-ju' })).toBeInTheDocument()
  const form = screen.getByRole('button', { name: 'Prijavi se putem Googlea' }).closest('form')!
  expect(Object.fromEntries(new FormData(form))).toEqual({ invite: 'the-token', language: 'hr' })
  expect(window.location.hash).toBe('#the-token')
})

test('a link into a household says so, also from someone without a name', async () => {
  fakeApi({ 'POST /api/invite-links/look': { ...HOUSEHOLD, invited_by: null } })
  open('/invite#the-token')
  const title = 'Someone who uses CEPI invites you to their household on CEPI'
  expect(await screen.findByRole('heading', { name: title })).toBeInTheDocument()
  expect(screen.getByText(/You are asked before you join/)).toBeInTheDocument()
})

test.each(['/invite#used-or-made-up', '/invite', '/invite?auth_error=not_invited#used-in-the-meantime'])(
  'a link that does not work says one thing: %s',
  async (path) => {
    fakeApi({})
    open(path)
    expect(await screen.findByRole('heading', { name: "This link doesn't work" })).toBeInTheDocument()
    expect(screen.getByText(/Ask whoever sent it to you for a new one/)).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Sign in with Google' })).not.toBeInTheDocument()
  },
)

test('a sign-in that was cancelled can be tried again from the link', async () => {
  fakeApi({ 'POST /api/invite-links/look': APP })
  open('/invite?auth_error=cancelled#the-token')
  expect(await screen.findByRole('button', { name: 'Sign in with Google' })).toBeInTheDocument()
  expect(screen.getByRole('alert')).toHaveTextContent('Sign-in was cancelled.')
  expect(window.location.search + window.location.hash).toBe('#the-token')
})

test('a link that cannot be looked up is not called broken', async () => {
  fakeApi({ 'POST /api/invite-links/look': 500 })
  open('/invite#the-token')
  expect(await screen.findByRole('alert')).toHaveTextContent("Couldn't load this invitation")
  expect(screen.queryByRole('heading', { name: "This link doesn't work" })).not.toBeInTheDocument()
})

test.each([
  [{ ...APP, state: 'own' }, 'This is your own link', '/recipes'],
  [{ ...APP, state: 'has_access' }, 'You can use CEPI already', '/recipes'],
  [{ ...HOUSEHOLD, state: 'member' }, 'You are in this household already', '/groceries'],
] as [LinkInfo, string, string][])('signed in, a link that is not for the user says so: %o', async (info, title, page) => {
  const fetchMock = fakeApi({ 'GET /api/me': ben, 'POST /api/invite-links/look': info })
  open('/invite#the-token')
  expect(await screen.findByRole('heading', { name: title })).toBeInTheDocument()
  expect(screen.getByRole('link', { name: /^Go to/ })).toHaveAttribute('href', page)
  expect(fetchMock.mock.calls.some(([url]) => url === '/api/invite-links/use')).toBe(false)
})

test("signed in, a household's link leads to its question only when the user asks", async () => {
  const fetchMock = fakeApi({
    'GET /api/me': ben,
    'POST /api/invite-links/look': HOUSEHOLD,
    'POST /api/invite-links/use': { page: '/groceries?invitation=i1' },
    'GET /api/invitations': [{ id: 'i1', invited_by: 'Ana', others: [] }],
  })
  open('/invite#the-token')
  expect(await screen.findByRole('heading', { name: 'Ana invites you to their household' })).toBeInTheDocument()
  expect(fetchMock.mock.calls.some(([url]) => url === '/api/invite-links/use')).toBe(false)

  fireEvent.click(screen.getByRole('button', { name: 'See the invitation' }))
  const dialog = await screen.findByRole('dialog', { name: 'Join Ana in a household?' })
  expect(dialog).toHaveTextContent('your own groceries are deleted')
  expect(window.location.pathname).toBe('/groceries')
  expect(fetchMock.mock.calls.some(([url]) => url.endsWith('/accept'))).toBe(false)
})

test('a household link that someone else used in the meantime says so', async () => {
  fakeApi({ 'GET /api/me': ben, 'POST /api/invite-links/look': HOUSEHOLD })
  open('/invite#the-token')
  fireEvent.click(await screen.findByRole('button', { name: 'See the invitation' }))
  expect(await screen.findByRole('heading', { name: "This link doesn't work" })).toBeInTheDocument()
})

test('when the session has ended, the page is as for any visitor', async () => {
  fakeApi({ 'GET /api/me': ben, 'POST /api/invite-links/look': APP })
  open('/invite#the-token')
  expect(await screen.findByRole('button', { name: 'Sign in with Google' })).toBeInTheDocument()
})

test('someone without access reads how to get it', async () => {
  fakeApi({})
  open('/?auth_error=not_invited')
  expect(await screen.findByRole('alert')).toHaveTextContent('CEPI is by invitation')
  expect(screen.getByRole('alert')).toHaveTextContent('Ask someone who uses CEPI for a link.')
})

// --- Settings -------------------------------------------------------------------------------------

const OLD: OpenLink = { id: 'l1', created_at: '2026-12-20T10:00:00Z', expires_at: '2026-12-27T10:00:00Z' }
const NEW: OpenLink = { id: 'l2', created_at: '2026-12-24T10:00:00Z', expires_at: '2026-12-31T10:00:00Z' }

async function openSettings(answers: Record<string, Answer>) {
  const fetchMock = fakeApi({ 'GET /api/me': ben, ...answers })
  open('/settings')
  return { fetchMock, section: within(await screen.findByRole('region', { name: 'Invite someone to CEPI' })) }
}

test('in Settings a link is made, shown once, listed and cancelled', async () => {
  const { section } = await openSettings({
    'GET /api/invite-links': [OLD],
    'POST /api/invite-links': { link: 'https://cepi.example/invite#new', links: [NEW, OLD] },
    'DELETE /api/invite-links/l1': [NEW],
    'DELETE /api/invite-links/l2': [],
  })
  expect(section.getByText(/doesn't add them to your household/)).toBeInTheDocument()
  expect(section.getByRole('link', { name: 'Groceries' })).toHaveAttribute('href', '/groceries')
  const rows = () => section.queryAllByRole('listitem')
  expect(rows()).toHaveLength(1)
  expect(rows()[0]).toHaveTextContent('Made on 20 Dec 2026Works until 27 Dec 2026')

  fireEvent.click(section.getByRole('button', { name: 'Create invite link' }))
  expect(await section.findByText('https://cepi.example/invite#new')).toBeInTheDocument()
  expect(section.getByText(/CEPI can't show it again/)).toBeInTheDocument()
  expect(section.getByRole('button', { name: 'Create another link' })).toBeInTheDocument()
  expect(rows()).toHaveLength(2)

  // Another one goes, the new one stays in sight.
  fireEvent.click(section.getByRole('button', { name: 'Cancel the link made on 20 Dec 2026' }))
  await waitFor(() => expect(rows()).toHaveLength(1))
  expect(section.getByText('https://cepi.example/invite#new')).toBeInTheDocument()

  fireEvent.click(section.getByRole('button', { name: 'Cancel the link made on 24 Dec 2026' }))
  await waitFor(() => expect(rows()).toHaveLength(0))
  expect(section.queryByText('https://cepi.example/invite#new')).not.toBeInTheDocument()
  expect(section.getByRole('button', { name: 'Create invite link' })).toBeInTheDocument()
})

test('in Settings a failure says so and stays on the page', async () => {
  const { section } = await openSettings({ 'POST /api/invite-links': 401 })
  fireEvent.click(section.getByRole('button', { name: 'Create invite link' }))
  expect(await section.findByRole('alert')).toHaveTextContent('You have been signed out')
  expect(screen.getByRole('textbox', { name: 'Preferences' })).toBeInTheDocument()
})
