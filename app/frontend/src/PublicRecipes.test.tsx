import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import App from './App'
import type { PublicCard, PublicRecipe, RecipeDetail, User } from './api'

const ben: User = { id: 'ben', email: 'ben@example.com', name: 'Ben', picture_url: null, language: 'en' }

const card = (title: string, more: Partial<PublicCard> = {}): PublicCard => ({
  address: `${title.toLowerCase()}-k3v9x2`,
  language: 'en',
  title,
  description: `About ${title}.`,
  servings: 2,
  prep_minutes: 10,
  cook_minutes: 20,
  meals: ['dinner'],
  image_url: null,
  nutrition: null,
  ...more,
})
const CARDS = [card('Stew'), card('Toast', { meals: ['breakfast'] }), card('Salad', { meals: [] })]
const STEW: PublicRecipe = {
  ...CARDS[0],
  ingredients: [{ item: 'beans', amount: 200, unit: 'g', optional: false }],
  instructions: ['Cook it.'],
}
const COPY: RecipeDetail = {
  ...STEW,
  id: 'own-id',
  address: 'stew-w7tq4m',
  mine: true,
  owner_name: 'Ben',
  photo_generation: null,
}

/** Answers "METHOD url" with JSON, or a number as a failure; anything else is 404. */
function serve(answers: Record<string, object | number>) {
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    const answer = answers[`${init?.method ?? 'GET'} ${url}`] ?? 404
    return typeof answer === 'number' ? new Response(null, { status: answer }) : Response.json(answer)
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

const MEMBER = { 'GET /api/me': ben, 'GET /api/public': CARDS, 'GET /api/public/stew-k3v9x2': STEW }
const open = (path: string) => {
  window.history.replaceState(null, '', path)
  render(<App />)
}
const titles = () => screen.queryAllByRole('article').map((each) => within(each).getByRole('heading').textContent)

beforeEach(() => sessionStorage.clear())
afterEach(() => vi.unstubAllGlobals())

test('a visitor sees only the home page, at any address, and signing in leads to that address', async () => {
  const fetchMock = serve({ 'GET /api/me': 401 })
  for (const path of ['/', '/recipes', '/recipes?public', '/recipes/public/stew-k3v9x2', '/groceries', '/settings']) {
    open(path)
    expect(await screen.findByRole('heading', { level: 1, name: 'Cook what you like' })).toBeInTheDocument()
    const next = path === '/' ? '' : `?next=${encodeURIComponent(path)}`
    const signIn = screen.getByRole('link', { name: 'Sign in with Google' })
    expect(signIn).toHaveAttribute('href', `/api/auth/google/login${next}`)
    // Nothing leads to a page they can't open.
    for (const link of screen.getAllByRole('link')) {
      expect(link.getAttribute('href')).toMatch(/^(\/|\/privacy|\/api\/auth\/google\/login.*)$/)
    }
    cleanup()
  }
  expect(fetchMock.mock.calls.some(([url]) => url.startsWith('/api/public'))).toBe(false)
})

test('someone signed in finds a public recipe by its meal and opens it', async () => {
  serve({ ...MEMBER, 'GET /api/recipes': [], 'GET /api/invitations': [] })
  open('/recipes?public')
  fireEvent.click(await screen.findByRole('button', { name: 'Breakfast' }))
  expect(titles()).toEqual(['Toast'])
  // Nobody here can fill it in.
  expect(screen.getByText('1 recipe is left out because it has no meals yet.')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Breakfast' }))

  fireEvent.click(screen.getByRole('link', { name: 'Stew' }))
  expect(await screen.findByRole('heading', { level: 1, name: 'Stew' })).toBeInTheDocument()
  expect(screen.getByText('From CEPI')).toBeInTheDocument()
  expect(screen.getByText('200 g beans')).toBeInTheDocument()
})

test('when the session has ended, the public recipes give way to the home page', async () => {
  for (const [path, url] of [
    ['/recipes?public', '/api/public'],
    ['/recipes/public/stew-k3v9x2', '/api/public/stew-k3v9x2'],
  ]) {
    serve({ ...MEMBER, 'GET /api/recipes': [], 'GET /api/invitations': [], [`GET ${url}`]: 401 })
    open(path)
    expect(await screen.findByRole('link', { name: 'Sign in with Google' })).toBeInTheDocument()
    cleanup()
  }
})

test('someone signed in saves a copy and lands on it', async () => {
  const fetchMock = serve({
    ...MEMBER,
    'POST /api/public/stew-k3v9x2/copy': COPY,
    'GET /api/recipes/stew-w7tq4m': COPY,
  })
  open('/recipes/public/stew-k3v9x2')
  fireEvent.click(await screen.findByRole('button', { name: 'Save a copy' }))
  await waitFor(() => expect(window.location.pathname).toBe('/recipes/stew-w7tq4m'))
  expect(fetchMock).toHaveBeenCalledWith('/api/public/stew-k3v9x2/copy', { method: 'POST' })
})

test('someone without recipes is offered a few public ones', async () => {
  serve({ ...MEMBER, 'GET /api/recipes': [], 'GET /api/invitations': [] })
  open('/recipes')
  expect(await screen.findByRole('heading', { name: 'Or start with one of these' })).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Stew' })).toHaveAttribute('href', '/recipes/public/stew-k3v9x2')
})

test('with nothing public, the page says so', async () => {
  serve({ 'GET /api/me': ben, 'GET /api/public': [], 'GET /api/recipes': [], 'GET /api/invitations': [] })
  open('/recipes?public')
  expect(await screen.findByRole('heading', { name: 'No public recipes yet' })).toBeInTheDocument()
})

test('a recipe that is not public any more says so', async () => {
  serve({ 'GET /api/me': ben })
  open('/recipes/public/gone-k3v9x2')
  expect(await screen.findByRole('heading', { name: 'Recipe not found' })).toBeInTheDocument()
})

test('a refused sign-in says so on the home page', async () => {
  serve({ 'GET /api/me': 401 })
  open('/recipes/public/stew-k3v9x2?auth_error=not_invited')
  expect(await screen.findByRole('alert')).toHaveTextContent('CEPI is by invitation')
})

test('the Recipes page shows your own first and the public ones on request, and Back finds them again', async () => {
  serve({ ...MEMBER, 'GET /api/recipes': [COPY], 'GET /api/invitations': [] })
  open('/recipes?meal=dinner')
  await waitFor(() => expect(titles()).toEqual(['Stew']))
  expect(screen.getByRole('link', { name: 'Stew' })).toHaveAttribute('href', '/recipes/stew-w7tq4m')
  const whose = within(screen.getByRole('group', { name: 'Whose recipes' }))
  expect(whose.getAllByRole('button').map((each) => each.textContent)).toEqual(['Mine', 'Public'])
  expect(whose.getByRole('button', { name: 'Mine' })).toHaveAttribute('aria-pressed', 'true')

  fireEvent.click(whose.getByRole('button', { name: 'Public' }))
  // The filters stay.
  await waitFor(() =>
    expect(screen.getByRole('link', { name: 'Stew' })).toHaveAttribute('href', '/recipes/public/stew-k3v9x2'),
  )
  expect(titles()).toEqual(['Stew'])
  fireEvent.click(screen.getByRole('button', { name: 'Dinner' }))
  expect(titles()).toEqual(['Stew', 'Toast', 'Salad'])

  fireEvent.click(screen.getByRole('link', { name: 'Stew' }))
  fireEvent.click(await screen.findByRole('link', { name: 'Back' }))
  await waitFor(() => expect(titles()).toEqual(['Stew', 'Toast', 'Salad']))
  fireEvent.click(screen.getByRole('button', { name: 'Mine' }))
  await waitFor(() => expect(titles()).toEqual(['Stew']))
  expect(window.location.search).toBe('')
})
