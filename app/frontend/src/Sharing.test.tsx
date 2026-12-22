import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import App from './App'
import type { RecipeCard, RecipeDetail, RecipeInFull, Sharing, User } from './api'

const ben: User = { id: 'ben', email: 'ben@example.com', name: 'Ben', picture_url: null }

const STEW: RecipeInFull = {
  title: 'Stew',
  description: 'Thick and smoky.',
  servings: 2,
  prep_minutes: 10,
  cook_minutes: 20,
  prep_time: '10 min',
  cook_time: '20 min',
  ingredients: [{ item: 'beans', amount: 200, unit: 'g', optional: false }],
  instructions: ['Cook it.'],
  image_url: null,
  nutrition: null,
  owner_name: 'Ana',
}
const ANAS: RecipeDetail = {
  ...STEW,
  id: 'anas-id',
  address: 'stew-k3v9x2',
  mine: false,
  in_household: false,
  photo_generation: null,
}
const OWN: RecipeDetail = {
  ...STEW,
  id: 'own-id',
  address: 'stew-w7tq4m',
  mine: true,
  in_household: true,
  owner_name: 'Ben',
  photo_generation: null,
}
const CARD: RecipeCard = { ...ANAS, total_time: '30 min' }

const LINK = 'http://localhost:3000/shared/the-token'
const NO_SHARING: Sharing = { people: [], link: null }

type Answer = object | number | ((init?: RequestInit) => object | number)

/** Answers "METHOD url" with an object as JSON, or a number as a failure; anything else is 404. */
function fakeApi(answers: Record<string, Answer>) {
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    const found = answers[`${init?.method ?? 'GET'} ${url}`] ?? 404
    const answer = typeof found === 'function' ? found(init) : found
    if (typeof answer !== 'number') return Response.json(answer)
    return new Response(null, { status: answer })
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

const open = (path: string) => {
  window.history.replaceState(null, '', path)
  render(<App />)
}

beforeEach(() => sessionStorage.clear())
afterEach(() => vi.unstubAllGlobals())

// --- Shared with you ------------------------------------------------------------------------------

test('a shared recipe is found next to the gallery, says whose it is, and Back returns there', async () => {
  fakeApi({
    'GET /api/me': ben,
    'GET /api/recipes': [],
    'GET /api/shared-with-me': [CARD],
    'GET /api/recipes/stew-k3v9x2': ANAS,
  })
  open('/')
  fireEvent.click(await screen.findByRole('link', { name: 'Shared with you' }))
  expect(await screen.findByText('From Ana')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('link', { name: 'Stew' }))

  expect(await screen.findByText('Shared by Ana')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Save a copy' })).toBeInTheDocument()
  for (const name of ['Edit', 'Share', 'Delete']) {
    expect(screen.queryByRole('button', { name })).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name })).not.toBeInTheDocument()
  }

  fireEvent.click(screen.getByRole('link', { name: 'Back' }))
  expect(await screen.findByText('From Ana')).toBeInTheDocument()
  expect(window.location.pathname).toBe('/shared-with-you')
})

test('nothing shared yet says how it gets there', async () => {
  fakeApi({ 'GET /api/me': ben, 'GET /api/shared-with-me': [] })
  open('/shared-with-you')
  expect(await screen.findByRole('heading', { name: 'Nothing shared with you' })).toBeInTheDocument()
})

test('Save a copy opens the copy, which is the reader’s own', async () => {
  fakeApi({
    'GET /api/me': ben,
    'GET /api/recipes/stew-k3v9x2': ANAS,
    'POST /api/recipes/anas-id/copy': OWN,
    'GET /api/recipes/stew-w7tq4m': OWN,
  })
  open('/recipes/stew-k3v9x2')
  fireEvent.click(await screen.findByRole('button', { name: 'Save a copy' }))
  expect(await screen.findByRole('link', { name: 'Edit' })).toHaveAttribute('href', '/recipes/stew-w7tq4m/edit')
  expect(screen.queryByText(/Shared by/)).not.toBeInTheDocument()
})

test('a copy of a recipe that is no longer shared says so', async () => {
  fakeApi({ 'GET /api/me': ben, 'GET /api/recipes/stew-k3v9x2': ANAS })
  open('/recipes/stew-k3v9x2')
  fireEvent.click(await screen.findByRole('button', { name: 'Save a copy' }))
  expect(await screen.findByRole('alert')).toHaveTextContent("Not saved: This recipe isn't shared any more.")
})

test('Remove takes the recipe off the list after a question', async () => {
  const fetchMock = fakeApi({
    'GET /api/me': ben,
    'GET /api/shared-with-me': [],
    'GET /api/recipes/stew-k3v9x2': ANAS,
    'DELETE /api/shared-with-me/anas-id': 200,
  })
  open('/recipes/stew-k3v9x2')
  fireEvent.click(await screen.findByRole('button', { name: 'Remove' }))
  expect(fetchMock).not.toHaveBeenCalledWith('/api/shared-with-me/anas-id', { method: 'DELETE' })
  fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Remove' }))
  expect(await screen.findByRole('heading', { name: 'Nothing shared with you' })).toBeInTheDocument()
  expect(fetchMock).toHaveBeenCalledWith('/api/shared-with-me/anas-id', { method: 'DELETE' })
})

test("someone else's recipe has no form", async () => {
  fakeApi({ 'GET /api/me': ben, 'GET /api/recipes/stew-k3v9x2': ANAS })
  open('/recipes/stew-k3v9x2/edit')
  expect(await screen.findByRole('heading', { name: 'Recipe not found' })).toBeInTheDocument()
})

// --- the Share dialog -----------------------------------------------------------------------------

async function openDialog(answers: Record<string, Answer>) {
  const fetchMock = fakeApi({ 'GET /api/me': ben, 'GET /api/recipes/stew-w7tq4m': OWN, ...answers })
  open('/recipes/stew-w7tq4m')
  fireEvent.click(await screen.findByRole('button', { name: 'Share' }))
  return { fetchMock, dialog: within(await screen.findByRole('dialog', { name: 'Share “Stew”' })) }
}

test('Share adds a person and removes them', async () => {
  const cleo = { people: [{ id: 's1', email: 'cleo@example.com' }], link: null }
  const { fetchMock, dialog } = await openDialog({
    'GET /api/recipes/own-id/sharing': NO_SHARING,
    'POST /api/recipes/own-id/sharing/people': cleo,
    'DELETE /api/recipes/own-id/sharing/people/s1': NO_SHARING,
  })
  const email = await dialog.findByLabelText('Email address')
  expect(dialog.getByRole('button', { name: 'Share' })).toBeDisabled()
  fireEvent.change(email, { target: { value: 'cleo@example.com' } })
  fireEvent.click(dialog.getByRole('button', { name: 'Share' }))

  expect(await dialog.findByText('cleo@example.com')).toBeInTheDocument()
  expect(email).toHaveValue('')
  const [, init] = fetchMock.mock.calls.find(([, i]) => i?.method === 'POST')!
  expect(init?.body).toBe('{"email":"cleo@example.com"}')

  fireEvent.click(dialog.getByRole('button', { name: 'Stop sharing with cleo@example.com' }))
  await waitFor(() => expect(dialog.queryByText('cleo@example.com')).not.toBeInTheDocument())
})

test('a refused address shows why and stays in the field', async () => {
  const { dialog } = await openDialog({ 'GET /api/recipes/own-id/sharing': NO_SHARING })
  const email = await dialog.findByLabelText('Email address')
  vi.stubGlobal('fetch', async () => Response.json({ detail: "This isn't an email address." }, { status: 422 }))
  fireEvent.change(email, { target: { value: 'cleo' } })
  fireEvent.click(dialog.getByRole('button', { name: 'Share' }))
  expect(await dialog.findByRole('alert')).toHaveTextContent("This isn't an email address.")
  expect(email).toHaveValue('cleo')
})

test('a link is created and turned off', async () => {
  const { dialog } = await openDialog({
    'GET /api/recipes/own-id/sharing': NO_SHARING,
    'POST /api/recipes/own-id/sharing/link': { people: [], link: LINK },
    'DELETE /api/recipes/own-id/sharing/link': NO_SHARING,
  })
  fireEvent.click(await dialog.findByRole('button', { name: 'Create a link' }))
  expect(await dialog.findByText(LINK)).toBeInTheDocument()
  expect(dialog.getByRole('button', { name: 'Copy the link' })).toBeInTheDocument()
  fireEvent.click(dialog.getByRole('button', { name: 'Turn off the link' }))
  expect(await dialog.findByRole('button', { name: 'Create a link' })).toBeInTheDocument()
  expect(dialog.queryByText(LINK)).not.toBeInTheDocument()

  fireEvent.click(dialog.getByRole('button', { name: 'Done' }))
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
})

// --- the public page ------------------------------------------------------------------------------

test('a link shows the recipe without signing in, and offers signing in to keep it', async () => {
  fakeApi({ 'GET /api/me': 401, 'GET /api/shared/the-token': STEW })
  open('/shared/the-token')
  expect(await screen.findByRole('heading', { level: 1, name: 'Stew' })).toBeInTheDocument()
  expect(screen.getByText('Shared by Ana')).toBeInTheDocument()
  expect(document.querySelector('meta[name="robots"]')).toHaveAttribute('content', 'noindex')

  fireEvent.click(screen.getByRole('button', { name: 'More servings' }))
  expect(screen.getByText('300 g beans')).toBeInTheDocument()

  expect(screen.getByRole('link', { name: 'Sign in to save a copy' })).toHaveAttribute(
    'href',
    '/api/auth/google/login?next=%2Fshared%2Fthe-token',
  )
  expect(screen.queryByRole('button', { name: 'Save a copy' })).not.toBeInTheDocument()
})

test('back from a refused sign-in, the page says why and keeps the recipe', async () => {
  fakeApi({ 'GET /api/me': 401, 'GET /api/shared/the-token': STEW })
  open('/shared/the-token?auth_error=not_invited')
  expect(await screen.findByRole('alert')).toHaveTextContent('CEPI is invite-only')
  expect(await screen.findByRole('heading', { level: 1, name: 'Stew' })).toBeInTheDocument()
})

test("a link that is off says so", async () => {
  fakeApi({ 'GET /api/me': 401 })
  open('/shared/the-token')
  expect(await screen.findByText("This link doesn't work, or it has been turned off.")).toBeInTheDocument()
})

test('signed in, a copy is saved straight from the link', async () => {
  fakeApi({
    'GET /api/me': ben,
    'GET /api/shared/the-token': STEW,
    'POST /api/shared/the-token/copy': OWN,
    'GET /api/recipes/stew-w7tq4m': OWN,
  })
  open('/shared/the-token')
  fireEvent.click(await screen.findByRole('button', { name: 'Save a copy' }))
  expect(await screen.findByRole('link', { name: 'Edit' })).toBeInTheDocument()
  expect(window.location.pathname).toBe('/recipes/stew-w7tq4m')
})

// --- generated photos -----------------------------------------------------------------------------

test('only the owner is offered to generate a photo, not a reader and not on the public page', async () => {
  const offer = { state: 'none', problem: null, left: 30, per_month: 30, new_on: '2027-01-01' } as const
  fakeApi({
    'GET /api/me': ben,
    'GET /api/recipes/stew-w7tq4m': { ...OWN, photo_generation: offer },
    // Even if the API sent it by mistake.
    'GET /api/recipes/stew-k3v9x2': { ...ANAS, photo_generation: offer },
    'GET /api/shared/the-token': { ...STEW, photo_generation: offer },
  })
  open('/recipes/stew-w7tq4m')
  expect(await screen.findByRole('button', { name: 'Generate photo' })).toBeInTheDocument()
  cleanup()

  for (const path of ['/recipes/stew-k3v9x2', '/shared/the-token']) {
    open(path)
    expect(await screen.findByRole('heading', { level: 1, name: 'Stew' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Generate photo' })).not.toBeInTheDocument()
    cleanup()
  }
})

// --- nutrition ------------------------------------------------------------------------------------

const NUTRITION = { calories: 520, protein: 31.5, carbs: 60, fat: 12, outdated: true }

test('a reader sees the nutrition with its mark and can log the recipe', async () => {
  fakeApi({ 'GET /api/me': ben, 'GET /api/recipes/stew-k3v9x2': { ...ANAS, nutrition: NUTRITION } })
  open('/recipes/stew-k3v9x2')
  const nutrition = await screen.findByRole('region', { name: /Per serving/ })
  expect(nutrition).toHaveTextContent('520 kcal')
  expect(nutrition).toHaveTextContent('it may no longer match.')
  expect(nutrition).not.toHaveTextContent('under Edit')
  expect(screen.getByRole('button', { name: 'Ate this' })).toBeInTheDocument()
})

test.each([ben, 401])('the public link shows the nutrition but has no log', async (me) => {
  fakeApi({ 'GET /api/me': me, 'GET /api/shared/the-token': { ...STEW, nutrition: NUTRITION } })
  open('/shared/the-token')
  expect(await screen.findByRole('region', { name: /Per serving/ })).toHaveTextContent('520 kcal')
  expect(screen.queryByRole('button', { name: 'Ate this' })).toBeNull()
})
