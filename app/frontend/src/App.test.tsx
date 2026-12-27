import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import App from './App'
import type { RecipeCard, RecipeDetail, User } from './api'
import { setLanguage } from './language'
import { choose, openMenu } from './test-menu'

const ana: User = {
  id: '6f1c2a51-0000-4000-8000-000000000001',
  email: 'ana@example.com',
  name: 'Ana Kovač',
  picture_url: 'https://lh3.googleusercontent.com/a/ana',
  language: 'en',
}

const LINGUINE: RecipeDetail = {
  id: '00000000-0000-4000-8000-000000000001',
  address: 'creamy-garlic-prawn-linguine-k3v9x2',
  mine: true,
  owner_name: 'Ana Kovač',
  language: 'en',
  title: 'Creamy Garlic Prawn Linguine',
  description: 'Quick pasta with prawns in a garlic cream sauce.',
  servings: 2,
  prep_minutes: 10,
  cook_minutes: 20,
  ingredients: [
    { item: 'linguine', amount: 200, unit: 'g', optional: false },
    { item: 'prawns', amount: 300, unit: 'g', optional: false },
  ],
  instructions: ['Boil the pasta.', 'Fry the prawns.'],
  notes: ['Frozen prawns work too.'],
  image_url: null,
  nutrition: null,
  meals: [],
  photo_generation: null,
}

const LINGUINE_CARD: RecipeCard = {
  id: LINGUINE.id,
  address: LINGUINE.address,
  language: 'en',
  title: LINGUINE.title,
  description: LINGUINE.description,
  servings: LINGUINE.servings,
  prep_minutes: LINGUINE.prep_minutes,
  cook_minutes: LINGUINE.cook_minutes,
  image_url: null,
  mine: true,
  owner_name: LINGUINE.owner_name,
  nutrition: null,
  meals: [],
}

/**
 * Answers /api/me with `me` (null → 401), /api/recipes with `recipes` (none by default) and
 * /api/recipes/{address} from them, and records every request.
 */
function fakeApi(me: User | null, recipes: RecipeDetail[] = []) {
  let current = me
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    if (url === '/api/me') {
      return current ? Response.json(current) : Response.json({ detail: 'Not signed in' }, { status: 401 })
    }
    if (url.startsWith('/api/recipes') && !current) {
      return Response.json({ detail: 'Not signed in' }, { status: 401 })
    }
    if (url === '/api/recipes') {
      return Response.json(recipes.map((r) => (r.address === LINGUINE.address ? LINGUINE_CARD : r)))
    }
    const found = recipes.find((r) => url === `/api/recipes/${r.address}`)
    if (found) return Response.json(found)
    if (url === '/api/auth/logout' && init?.method === 'POST') {
      current = null
      return new Response(null, { status: 204 })
    }
    return new Response(null, { status: 404 })
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

beforeEach(() => window.history.replaceState(null, '', '/'))
afterEach(() => {
  vi.unstubAllGlobals()
  setLanguage('en')
})

test('signed out: shows the landing page with Sign in with Google', async () => {
  fakeApi(null)
  render(<App />)
  const link = await screen.findByRole('link', { name: 'Sign in with Google' })
  expect(link).toHaveAttribute('href', '/api/auth/google/login')
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Sign out' })).not.toBeInTheDocument()
})

test('signed out: the privacy page is open to visitors, from the home page', async () => {
  fakeApi(null)
  render(<App />)
  fireEvent.click(await screen.findByRole('link', { name: 'Privacy' }))
  expect(await screen.findByRole('heading', { level: 1, name: 'Privacy' })).toBeInTheDocument()
  expect(screen.getByText(/ask whoever runs this CEPI/)).toBeInTheDocument()
})

test('signed out after a refused sign-in: explains why and cleans the URL', async () => {
  window.history.replaceState(null, '', '/?auth_error=not_invited')
  fakeApi(null)
  render(<App />)
  expect(await screen.findByRole('alert')).toHaveTextContent('CEPI is by invitation')
  expect(screen.getByRole('link', { name: 'Sign in with Google' })).toBeInTheDocument()
  expect(window.location.search).toBe('')
})

test('signed out on another page: signing in comes back to it', async () => {
  window.history.replaceState(null, '', '/connect?request=abc.def&auth_error=cancelled')
  fakeApi(null)
  render(<App />)
  await screen.findByRole('alert')
  expect(screen.getByRole('link', { name: 'Sign in with Google' })).toHaveAttribute(
    'href',
    '/api/auth/google/login?next=%2Fconnect%3Frequest%3Dabc.def',
  )
})

test.each([
  ['en', 'too many sign-ins'],
  ['hr', 'Previše prijava'],
] as const)('after too many sign-ins, the page says to try again later (%s)', async (language, text) => {
  setLanguage(language)
  window.history.replaceState(null, '', '/?auth_error=too_many_sign_ins')
  fakeApi(null)
  render(<App />)
  expect(await screen.findByRole('alert')).toHaveTextContent(text)
})

test('an unknown sign-in error code still gets a message', async () => {
  window.history.replaceState(null, '', '/?auth_error=something_new')
  fakeApi(null)
  render(<App />)
  expect(await screen.findByRole('alert')).toHaveTextContent('Sign-in failed')
})

test('signed in: header with the account menu above the empty gallery', async () => {
  window.history.replaceState(null, '', '/recipes')
  fakeApi(ana)
  render(<App />)
  expect(await screen.findByText('Ana Kovač')).toBeInTheDocument()
  const avatar = document.querySelector('img.avatar')
  expect(avatar).toHaveAttribute('src', ana.picture_url)
  expect((await openMenu('Ana Kovač')).map((item) => item.textContent)).toEqual(['Settings', 'Sign out'])
  expect(await screen.findByRole('heading', { name: 'No recipes yet' })).toBeInTheDocument()
  expect(screen.queryByRole('link', { name: 'Sign in with Google' })).not.toBeInTheDocument()
})

test("the menu under the person's name leads to the settings", async () => {
  fakeApi(ana)
  render(<App />)
  await choose('Ana Kovač', 'Settings')
  expect(await screen.findByRole('heading', { level: 1, name: 'Settings' })).toBeInTheDocument()
})

test('signed in without a name or picture: falls back to the email and its initial', async () => {
  fakeApi({ ...ana, name: null, picture_url: null, language: 'en' })
  render(<App />)
  expect(await screen.findByText('ana@example.com')).toBeInTheDocument()
  expect(screen.getByText('A')).toHaveClass('avatar-initial')
})

test('Sign out ends the session and returns to the landing page', async () => {
  const fetchMock = fakeApi(ana)
  render(<App />)
  await choose('Ana Kovač', 'Sign out')
  expect(await screen.findByRole('link', { name: 'Sign in with Google' })).toBeInTheDocument()
  expect(fetchMock).toHaveBeenCalledWith('/api/auth/logout', { method: 'POST' })
})

test('says so when the API is unreachable', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => new Response(null, { status: 502 })))
  render(<App />)
  expect(await screen.findByRole('alert')).toHaveTextContent('502')
})

test('waits for the session check before showing anything', async () => {
  let answer: (r: Response) => void = () => {}
  vi.stubGlobal('fetch', vi.fn(() => new Promise<Response>((resolve) => (answer = resolve))))
  const { container } = render(<App />)
  expect(container).toBeEmptyDOMElement()
  answer(new Response(null, { status: 401 }))
  await waitFor(() => expect(screen.getByRole('link', { name: 'Sign in with Google' })).toBeInTheDocument())
})

test('a session that ends while the gallery loads goes back to the landing page', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) =>
      url === '/api/me' ? Response.json(ana) : new Response(null, { status: 401 }),
    ),
  )
  render(<App />)
  expect(await screen.findByRole('link', { name: 'Sign in with Google' })).toBeInTheDocument()
})

test('signed in, the start page is the recipes, and groceries are the only other page', async () => {
  fakeApi(ana, [LINGUINE])
  render(<App />)
  expect(await screen.findByRole('link', { name: LINGUINE.title })).toBeInTheDocument()
  expect(window.location.pathname).toBe('/recipes')
  const pages = within(screen.getByRole('navigation', { name: 'Pages' })).getAllByRole('link')
  expect(pages.map((each) => each.textContent)).toEqual(['Recipes', 'Groceries'])
})

test('signed in, the logo opens the home page, whose buttons lead to the recipes', async () => {
  fakeApi(ana, [LINGUINE])
  render(<App />)
  await screen.findByRole('link', { name: LINGUINE.title })
  fireEvent.click(screen.getByRole('link', { name: 'CEPI' }))
  expect(await screen.findByRole('heading', { level: 1, name: 'Cook what you like' })).toBeInTheDocument()
  expect(window.location.pathname).toBe('/home')
  expect(screen.getByText('Ana Kovač')).toBeInTheDocument()
  expect(screen.queryByRole('link', { name: 'Sign in with Google' })).not.toBeInTheDocument()
  expect(screen.queryByText(/invitation/)).not.toBeInTheDocument()

  const buttons = screen.getAllByRole('link', { name: 'Go to your recipes' })
  expect(buttons).toHaveLength(2)
  fireEvent.click(buttons[0])
  expect(await screen.findByRole('link', { name: LINGUINE.title })).toBeInTheDocument()
})

test("signed out at the home page's own address: signing in leads to the recipes", async () => {
  window.history.replaceState(null, '', '/home')
  fakeApi(null)
  render(<App />)
  expect(await screen.findByRole('link', { name: 'Sign in with Google' })).toHaveAttribute(
    'href',
    '/api/auth/google/login',
  )
})

test('a card opens the recipe, and Back returns to the gallery', async () => {
  window.history.replaceState(null, '', '/recipes')
  fakeApi(ana, [LINGUINE])
  render(<App />)
  fireEvent.click(await screen.findByRole('link', { name: LINGUINE.title }))
  expect(await screen.findByRole('heading', { level: 1, name: LINGUINE.title })).toBeInTheDocument()
  expect(window.location.pathname).toBe('/recipes/creamy-garlic-prawn-linguine-k3v9x2')
  expect(screen.getByRole('heading', { name: 'Notes' })).toBeInTheDocument()

  fireEvent.click(screen.getByRole('link', { name: 'Back' }))
  expect(await screen.findByRole('link', { name: LINGUINE.title })).toBeInTheDocument()
  expect(window.location.pathname).toBe('/recipes')
})

test('a direct link to a recipe opens it once signed in', async () => {
  window.history.replaceState(null, '', '/recipes/creamy-garlic-prawn-linguine-k3v9x2')
  fakeApi(ana, [LINGUINE])
  render(<App />)
  expect(await screen.findByRole('heading', { level: 1, name: LINGUINE.title })).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Back' })).toHaveAttribute('href', '/recipes')
  expect(screen.getByRole('link', { name: 'CEPI' })).toHaveAttribute('href', '/home')
})

test('an unknown address says the page was not found', async () => {
  window.history.replaceState(null, '', '/nowhere')
  fakeApi(ana)
  render(<App />)
  expect(await screen.findByRole('heading', { name: 'Page not found' })).toBeInTheDocument()
  fireEvent.click(screen.getByRole('link', { name: 'Go to your recipes' }))
  expect(await screen.findByRole('heading', { name: 'No recipes yet' })).toBeInTheDocument()
})

test('there is no form for a new recipe', async () => {
  window.history.replaceState(null, '', '/recipes/new')
  fakeApi(ana, [LINGUINE])
  render(<App />)
  expect(await screen.findByRole('heading', { name: 'Recipe not found' })).toBeInTheDocument()
  expect(screen.queryByRole('textbox')).not.toBeInTheDocument()
})

test('Sign out from a form with unsaved changes asks first', async () => {
  window.history.replaceState(null, '', `/recipes/${LINGUINE.address}/edit`)
  const fetchMock = fakeApi(ana, [LINGUINE])
  render(<App />)
  fireEvent.change(await screen.findByLabelText('Title'), { target: { value: 'Toast' } })

  await choose('Ana Kovač', 'Sign out')
  fireEvent.click(screen.getByRole('button', { name: 'Keep editing' }))
  expect(screen.getByLabelText('Title')).toHaveValue('Toast')
  expect(fetchMock).not.toHaveBeenCalledWith('/api/auth/logout', { method: 'POST' })

  await choose('Ana Kovač', 'Sign out')
  fireEvent.click(screen.getByRole('button', { name: 'Leave' }))
  expect(await screen.findByRole('link', { name: 'Sign in with Google' })).toBeInTheDocument()
})
