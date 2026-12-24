import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import App from './App'
import type { PublicCard, PublicRecipe, RecipeDetail, User } from './api'

const ben: User = { id: 'ben', email: 'ben@example.com', name: 'Ben', picture_url: null }

const card = (title: string, more: Partial<PublicCard> = {}): PublicCard => ({
  address: `${title.toLowerCase()}-k3v9x2`,
  title,
  description: `About ${title}.`,
  servings: 2,
  prep_minutes: 10,
  cook_minutes: 20,
  prep_time: '10 min',
  cook_time: '20 min',
  total_time: '30 min',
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

const VISITOR = { 'GET /api/me': 401, 'GET /api/public': CARDS, 'GET /api/public/stew-k3v9x2': STEW }
const open = (path: string) => {
  window.history.replaceState(null, '', path)
  render(<App />)
}
const titles = () => screen.queryAllByRole('article').map((each) => within(each).getByRole('heading').textContent)

beforeEach(() => sessionStorage.clear())
afterEach(() => vi.unstubAllGlobals())

test('a visitor goes from the landing page to the public recipes and one of them, and signs in to keep it', async () => {
  serve(VISITOR)
  open('/')
  expect(await screen.findByRole('heading', { name: 'Start with a good one' })).toBeInTheDocument()
  expect(titles()).toEqual(['Stew', 'Toast', 'Salad'])
  fireEvent.click(screen.getByRole('link', { name: 'Browse recipes' }))
  expect(await screen.findByRole('heading', { level: 1, name: 'Recipes' })).toBeInTheDocument()

  fireEvent.click(await screen.findByRole('button', { name: 'Breakfast' }))
  expect(titles()).toEqual(['Toast'])
  // Nobody here can fill it in.
  expect(screen.getByText('1 recipe is left out because it has no meals yet.')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Breakfast' }))

  fireEvent.click(screen.getByRole('link', { name: 'Stew' }))
  expect(await screen.findByRole('heading', { level: 1, name: 'Stew' })).toBeInTheDocument()
  expect(screen.getByText('From CEPI')).toBeInTheDocument()
  expect(screen.getByText('200 g beans')).toBeInTheDocument()
  expect(document.querySelector('meta[name="robots"]')).toBeNull()
  const next = '/api/auth/google/login?next=%2Frecipes%2Fpublic%2Fstew-k3v9x2'
  expect(screen.getByRole('link', { name: 'Sign in to save a copy' })).toHaveAttribute('href', next)
  expect(screen.getByRole('link', { name: 'Sign in' })).toHaveAttribute('href', next)
})

test('someone signed in saves a copy and lands on it', async () => {
  const fetchMock = serve({
    ...VISITOR,
    'GET /api/me': ben,
    'POST /api/public/stew-k3v9x2/copy': COPY,
    'GET /api/recipes/stew-w7tq4m': COPY,
  })
  open('/recipes/public/stew-k3v9x2')
  fireEvent.click(await screen.findByRole('button', { name: 'Save a copy' }))
  await waitFor(() => expect(window.location.pathname).toBe('/recipes/stew-w7tq4m'))
  expect(fetchMock).toHaveBeenCalledWith('/api/public/stew-k3v9x2/copy', { method: 'POST' })
})

test('someone without recipes is offered a few public ones', async () => {
  serve({ ...VISITOR, 'GET /api/me': ben, 'GET /api/recipes': [], 'GET /api/invitations': [] })
  open('/recipes')
  expect(await screen.findByRole('heading', { name: 'Or start with one of these' })).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Stew' })).toHaveAttribute('href', '/recipes/public/stew-k3v9x2')
})

test('with nothing public, the page says so and the landing page leaves it out', async () => {
  serve({ 'GET /api/me': 401, 'GET /api/public': [] })
  open('/recipes?public')
  expect(await screen.findByRole('heading', { name: 'No public recipes yet' })).toBeInTheDocument()
  cleanup()
  open('/')
  expect(await screen.findByRole('link', { name: 'Sign in with Google' })).toBeInTheDocument()
  expect(screen.queryByRole('heading', { name: 'Start with a good one' })).not.toBeInTheDocument()
})

test('a recipe that is not public, and a refused sign-in, say so', async () => {
  serve({ 'GET /api/me': 401 })
  open('/recipes/public/gone-k3v9x2?auth_error=not_invited')
  expect(await screen.findByRole('heading', { name: 'Recipe not found' })).toBeInTheDocument()
  expect(screen.getByRole('alert')).toHaveTextContent('CEPI is by invitation')
})

test('the Recipes page shows your own first and the public ones on request, and Back finds them again', async () => {
  serve({ ...VISITOR, 'GET /api/me': ben, 'GET /api/recipes': [COPY], 'GET /api/invitations': [] })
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

test('a visitor who opens /recipes sees what CEPI is', async () => {
  serve(VISITOR)
  open('/recipes')
  expect(await screen.findByRole('heading', { level: 1, name: 'Cook what you like' })).toBeInTheDocument()
})
