import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import App from './App'
import type { PublicCard, User } from './api'
import { currentLanguage, startLanguage } from './language'

const ana: User = { id: 'ana', email: 'ana@example.com', name: 'Ana', picture_url: null, language: 'en' }

const card = (title: string, language: 'en' | 'hr'): PublicCard => ({
  address: `${title.toLowerCase().replaceAll(' ', '-')}-k3v9x2`,
  language,
  title,
  description: '',
  servings: 2,
  prep_minutes: 10,
  cook_minutes: 65,
  meals: [],
  image_url: null,
  nutrition: null,
})

function serve(answers: Record<string, object | number>) {
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    const answer = answers[`${init?.method ?? 'GET'} ${url}`] ?? 404
    return typeof answer === 'number' ? new Response(null, { status: answer }) : Response.json(answer)
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

function open(path: string) {
  window.history.pushState(null, '', path)
  return render(<App />)
}

const titles = () => [...document.querySelectorAll('.card-link')].map((link) => link.textContent)

test('a visitor switches the language, which is remembered and goes along to the sign-in', async () => {
  serve({ 'GET /api/me': 401 })
  open('/')
  expect(await screen.findByRole('heading', { level: 1, name: 'Cook what you like' })).toBeInTheDocument()
  const signIn = () => screen.getByRole('link', { name: /with Google|putem Googlea/ }).getAttribute('href')
  expect(signIn()).not.toContain('language')

  fireEvent.click(screen.getByRole('button', { name: 'Hrvatski' }))
  expect(screen.getByRole('heading', { level: 1, name: 'Kuhaj što voliš' })).toBeInTheDocument()
  expect(document.documentElement.lang).toBe('hr')
  expect(document.cookie).toContain('cepi_language=hr')
  expect(signIn()).toContain('language=hr')
})

test('the home page has only the logo and the languages at the top', async () => {
  serve({ 'GET /api/me': 401, 'GET /api/public': [] })
  open('/')
  expect(await screen.findByRole('link', { name: 'Sign in with Google' })).toBeInTheDocument()
  expect(screen.queryByRole('navigation')).not.toBeInTheDocument()
  expect(within(screen.getByRole('banner')).getAllByRole('link')).toHaveLength(1)

  const top = within(screen.getByRole('banner'))
  expect(top.getByRole('button', { name: 'English' })).toHaveAttribute('aria-pressed', 'true')
  fireEvent.click(top.getByRole('button', { name: 'Hrvatski' }))
  expect(screen.getByRole('link', { name: 'Prijavi se putem Googlea' })).toBeInTheDocument()
  expect(top.getByRole('button', { name: 'Hrvatski' })).toHaveAttribute('aria-pressed', 'true')
})

test('public recipes in the language of the reader come first, the others say theirs', async () => {
  const PUBLIC = [card('Juha', 'hr'), card('Stew', 'en'), card('Toast', 'en')]
  const member = { 'GET /api/public': PUBLIC, 'GET /api/recipes': [], 'GET /api/invitations': [] }
  serve({ ...member, 'GET /api/me': ana })
  const page = open('/recipes?public')
  await screen.findByText('Stew')
  expect(titles()).toEqual(['Stew', 'Toast', 'Juha'])
  page.unmount()

  serve({ ...member, 'GET /api/me': { ...ana, language: 'hr' } })
  open('/recipes?public')
  await screen.findByText('Stew')
  expect(titles()).toEqual(['Juha', 'Stew', 'Toast'])
  expect(screen.getAllByText('Na engleskom')).toHaveLength(2)
  expect(screen.getByText('Juha')).toHaveAttribute('lang', 'hr')
})

test('without a choice, the browser decides', () => {
  const languages = vi.spyOn(navigator, 'languages', 'get')
  languages.mockReturnValue(['de-DE', 'hr-HR', 'en'])
  startLanguage()
  expect(currentLanguage()).toBe('hr')
  languages.mockReturnValue(['de-DE'])
  startLanguage()
  expect(currentLanguage()).toBe('en')
  languages.mockRestore()
})

test('Settings saves the language for the account and keeps what is typed', async () => {
  const fetchMock = serve({
    'GET /api/me': ana,
    'PUT /api/me/language': { ...ana, language: 'hr' },
    'GET /api/preferences': { text: '' },
    'GET /api/connected-apps': { mcp_url: 'http://localhost/mcp', apps: [] },
    'GET /api/household': { members: [], invitations: [], links: [] },
    'GET /api/invite-links': [],
  })
  open('/settings')
  fireEvent.change(await screen.findByRole('textbox', { name: 'Preferences' }), { target: { value: 'No nuts' } })
  fireEvent.click(screen.getByRole('button', { name: 'Hrvatski' }))
  expect(await screen.findByRole('heading', { name: 'Postavke' })).toBeInTheDocument()
  expect(screen.getByRole('textbox', { name: 'Preferencije' })).toHaveValue('No nuts')
  expect(screen.getByRole('button', { name: 'Hrvatski' })).toHaveAttribute('aria-pressed', 'true')
  const [, init] = fetchMock.mock.calls.find(([url]) => url === '/api/me/language')!
  expect(JSON.parse(init!.body as string)).toEqual({ language: 'hr' })
})

test('a language that could not be saved is not shown as chosen', async () => {
  serve({ 'GET /api/me': ana, 'PUT /api/me/language': 500 })
  open('/settings')
  fireEvent.click(await screen.findByRole('button', { name: 'Hrvatski' }))
  await waitFor(() => expect(screen.getAllByRole('alert').some((each) => each.textContent?.startsWith('Not saved'))).toBe(true))
  expect(screen.getByRole('button', { name: 'English' })).toHaveAttribute('aria-pressed', 'true')
})

test("the account's language wins over the one the visitor saw", async () => {
  serve({ 'GET /api/me': { ...ana, language: 'hr' }, 'GET /api/recipes': [] })
  open('/recipes')
  expect(await screen.findByRole('heading', { name: 'Recepti' })).toBeInTheDocument()
})
