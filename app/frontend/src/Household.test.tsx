import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import App from './App'
import { today } from './days'
import type { Household, Invitation, RecipeCard, RecipeDetail, User } from './api'

const ben: User = { id: 'ben', email: 'ben@example.com', name: 'Ben', picture_url: null }

const recipe = (id: string, title: string, mine: boolean): RecipeDetail & RecipeCard => ({
  id,
  address: `${title.toLowerCase()}-k3v9x2`,
  title,
  description: '',
  servings: 2,
  prep_minutes: 10,
  cook_minutes: 20,
  prep_time: '10 min',
  cook_time: '20 min',
  total_time: '30 min',
  ingredients: [{ item: 'bean', amount: 200, unit: 'g', optional: false }],
  instructions: ['Cook it.'],
  image_url: null,
  nutrition: null,
  mine,
  in_household: true,
  owner_name: mine ? 'Ben' : 'Ana',
  photo_generation: null,
})
const CURRY = recipe('anas-id', 'Curry', false)
const SOUP = recipe('own-id', 'Soup', true)

const ME = { id: 'ben', name: 'Ben', me: true }
const ANA = { id: 'ana', name: 'Ana', me: false }
const ALONE: Household = { members: [ME], invitations: [] }
const TOGETHER: Household = { members: [ME, ANA], invitations: [] }
const FROM_ANA: Invitation = { id: 'i1', invited_by: 'Ana', others: ['Cleo', null] }

type Answer = object | number | (() => object | number)

/** Answers "METHOD url" with an object as JSON, or a number as a status; anything else is 404. */
function fakeApi(answers: Record<string, Answer>) {
  const all: Record<string, Answer> = {
    'GET /api/me': ben,
    'GET /api/recipes': [],
    'GET /api/invitations': [],
    'GET /api/household': ALONE,
    'GET /api/preferences': { text: '' },
    'GET /api/targets': { calories: null, protein: null, carbs: null, fat: null },
    'GET /api/connected-apps': { mcp_url: 'https://cepi.example/mcp', apps: [] },
    ...answers,
  }
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    const found = all[`${init?.method ?? 'GET'} ${url}`] ?? 404
    const answer = typeof found === 'function' ? found() : found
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

const titles = () => screen.getAllByRole('article').map((card) => within(card).getByRole('heading').textContent)

beforeEach(() => sessionStorage.clear())
afterEach(() => vi.unstubAllGlobals())

// --- the list -------------------------------------------------------------------------------------

test("the list has the household's recipes with the others' names, and can show just mine", async () => {
  fakeApi({ 'GET /api/recipes': [CURRY, SOUP], [`GET /api/recipes/${SOUP.address}`]: SOUP })
  open('/')
  expect(await screen.findAllByRole('article')).toHaveLength(2)
  expect(within(screen.getByRole('link', { name: 'Curry' }).closest('article')!).getByText('From Ana')).toBeInTheDocument()
  expect(screen.queryByText('From Ben')).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: "Everyone's" })).toHaveAttribute('aria-pressed', 'true')

  fireEvent.click(screen.getByRole('button', { name: 'Just mine' }))
  expect(titles()).toEqual(['Soup'])
  expect(screen.getByText('1 recipe')).toBeInTheDocument()

  // Still so after looking at one.
  fireEvent.click(screen.getByRole('link', { name: 'Soup' }))
  fireEvent.click(await screen.findByRole('link', { name: 'Back' }))
  await waitFor(() => expect(titles()).toEqual(['Soup']))

  fireEvent.click(screen.getByRole('button', { name: "Everyone's" }))
  expect(titles()).toEqual(['Curry', 'Soup'])
})

test('just mine without any own recipe says so', async () => {
  fakeApi({ 'GET /api/recipes': [CURRY] })
  open('/')
  fireEvent.click(await screen.findByRole('button', { name: 'Just mine' }))
  expect(screen.getByRole('heading', { name: 'No recipes of your own yet' })).toBeInTheDocument()
  expect(screen.queryByRole('article')).not.toBeInTheDocument()
})

test("a member's recipe can be copied and nothing else, and Back goes to the list", async () => {
  fakeApi({ [`GET /api/recipes/${CURRY.address}`]: CURRY })
  open(`/recipes/${CURRY.address}`)
  expect(await screen.findByText('From Ana')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Save a copy' })).toBeInTheDocument()
  for (const name of ['Edit', 'Share', 'Delete', 'Remove', 'Generate photo']) {
    expect(screen.queryByRole('button', { name })).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name })).not.toBeInTheDocument()
  }
  expect(screen.getByRole('link', { name: 'Back' })).toHaveAttribute('href', '/')
})

// --- being invited --------------------------------------------------------------------------------

test('an invitation shows above the recipes, says what it means, and accepting brings the recipes', async () => {
  let joined = false
  const fetchMock = fakeApi({
    'GET /api/invitations': [FROM_ANA],
    'GET /api/recipes': () => (joined ? [CURRY, SOUP] : [SOUP]),
    'POST /api/invitations/i1/accept': () => {
      joined = true
      return TOGETHER
    },
  })
  open('/')
  fireEvent.click(await screen.findByRole('button', { name: 'See the invitation' }))
  const dialog = within(screen.getByRole('dialog', { name: 'Join Ana in a household?' }))
  expect(dialog.getByText('Also in it: Cleo and someone without a name.')).toBeInTheDocument()
  expect(dialog.getByText(/sees all recipes of everyone in it/)).toBeInTheDocument()
  expect(dialog.getByText(/Claude can read the food preferences of everyone/)).toBeInTheDocument()
  expect(dialog.getByText(/Whoever joins brings along what is in their own/)).toBeInTheDocument()
  expect(dialog.getByText(/brings along the meals they planned from that day on/)).toBeInTheDocument()
  expect(dialog.getByText(/brings along what is on theirs, and the same items add up/)).toBeInTheDocument()

  // Looking at it decides nothing.
  fireEvent.click(dialog.getByRole('button', { name: 'Not now' }))
  expect(fetchMock.mock.calls.every(([, init]) => init === undefined)).toBe(true)

  fireEvent.click(screen.getByRole('button', { name: 'See the invitation' }))
  fireEvent.click(screen.getByRole('button', { name: 'Accept' }))
  expect(await screen.findByText('You are in a household with Ana now.')).toBeInTheDocument()
  const [, sent] = fetchMock.mock.calls.find(([url]) => url === '/api/invitations/i1/accept')!
  expect(sent?.body).toBe(JSON.stringify({ today: today() }))
  expect(await screen.findByText('From Ana')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'See the invitation' })).not.toBeInTheDocument()
})

test('declining an invitation takes it away', async () => {
  const fetchMock = fakeApi({ 'GET /api/invitations': [FROM_ANA], 'DELETE /api/invitations/i1': 200 })
  open('/')
  fireEvent.click(await screen.findByRole('button', { name: 'See the invitation' }))
  fireEvent.click(screen.getByRole('button', { name: 'Decline' }))
  await waitFor(() => expect(screen.queryByText(/invites you/)).not.toBeInTheDocument())
  expect(fetchMock).toHaveBeenCalledWith('/api/invitations/i1', { method: 'DELETE' })
})

test('an invitation that was withdrawn, or that has to wait, says so', async () => {
  fakeApi({ 'GET /api/invitations': [FROM_ANA] })
  open('/')
  fireEvent.click(await screen.findByRole('button', { name: 'See the invitation' }))
  fireEvent.click(screen.getByRole('button', { name: 'Accept' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('This invitation is no longer there.')

  const detail = 'You are in a household with others. Leave it first, in Settings, to accept this.'
  vi.stubGlobal('fetch', async () => Response.json({ detail }, { status: 422 }))
  fireEvent.click(screen.getByRole('button', { name: 'Accept' }))
  await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent(detail))
})

// --- Settings -------------------------------------------------------------------------------------

const section = async () => within(await screen.findByRole('region', { name: 'Household' }))

test('someone alone can only invite, and reads what it means before', async () => {
  const invited = { ...ALONE, invitations: [{ id: 'i2', email: 'cleo@example.com', invited_by: 'Ben' }] }
  const fetchMock = fakeApi({
    'POST /api/household/invitations': invited,
    'DELETE /api/household/invitations/i2': ALONE,
  })
  open('/settings')
  const household = await section()
  expect(household.queryByRole('list', { name: 'Members' })).not.toBeInTheDocument()
  expect(household.queryByRole('button', { name: /Leave/ })).not.toBeInTheDocument()
  expect(household.getByText(/sees all recipes of everyone in it/)).toBeInTheDocument()
  expect(household.getByText(/Claude can read the food preferences of everyone/)).toBeInTheDocument()
  expect(household.getByText(/shares one pantry/)).toBeInTheDocument()
  expect(household.getByText(/shares one meal plan/)).toBeInTheDocument()
  expect(household.getByText(/shares one shopping list/)).toBeInTheDocument()

  expect(household.getByRole('button', { name: 'Invite' })).toBeDisabled()
  fireEvent.change(household.getByLabelText('Email address'), { target: { value: 'cleo@example.com' } })
  fireEvent.click(household.getByRole('button', { name: 'Invite' }))
  expect(await household.findByText('cleo@example.com')).toBeInTheDocument()
  expect(household.getByText(/tell them yourself/)).toBeInTheDocument()
  expect(household.getByLabelText('Email address')).toHaveValue('')
  const [, init] = fetchMock.mock.calls.find(([, i]) => i?.method === 'POST')!
  expect(init?.body).toBe('{"email":"cleo@example.com"}')

  fireEvent.click(household.getByRole('button', { name: 'Withdraw the invitation for cleo@example.com' }))
  await waitFor(() => expect(household.queryByText('cleo@example.com')).not.toBeInTheDocument())
})

test('members are listed; removing one and leaving ask first', async () => {
  const fetchMock = fakeApi({
    'GET /api/household': { ...TOGETHER, members: [ME, ANA, { id: 'cleo', name: 'Cleo', me: false }] },
    'DELETE /api/household/members/cleo': TOGETHER,
    'DELETE /api/household/members/ben': ALONE,
  })
  open('/settings')
  const household = await section()
  expect(household.getByText('Ben').closest('li')).toHaveTextContent('Ben (you)')
  expect(screen.getByText(/Claude of everyone in your household reads it too/)).toBeInTheDocument()

  fireEvent.click(household.getByRole('button', { name: 'Remove Cleo' }))
  expect(fetchMock.mock.calls.some(([, i]) => i?.method === 'DELETE')).toBe(false)
  expect(screen.getByRole('dialog')).toHaveTextContent('The pantry, the meal plan and the shopping list stay with you: Cleo starts with empty ones.')
  fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Remove' }))
  await waitFor(() => expect(household.queryByText('Cleo')).not.toBeInTheDocument())

  fireEvent.click(household.getByRole('button', { name: 'Leave the household' }))
  expect(screen.getByRole('dialog')).toHaveTextContent('The pantry, the meal plan and the shopping list stay with the others')
  fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Leave' }))
  await waitFor(() => expect(household.queryByRole('list', { name: 'Members' })).not.toBeInTheDocument())
  expect(screen.queryByText(/Claude of everyone in your household/)).not.toBeInTheDocument()
})

test('an invitation can be accepted in Settings too', async () => {
  fakeApi({ 'GET /api/invitations': [FROM_ANA], 'POST /api/invitations/i1/accept': TOGETHER })
  open('/settings')
  const household = await section()
  fireEvent.click(household.getByRole('button', { name: 'See the invitation' }))
  fireEvent.click(screen.getByRole('button', { name: 'Accept' }))
  expect(await household.findByRole('button', { name: 'Remove Ana' })).toBeInTheDocument()
  expect(household.queryByText(/invites you/)).not.toBeInTheDocument()
})

test('a change that fails says so and keeps what was typed', async () => {
  fakeApi({ 'POST /api/household/invitations': 401 })
  open('/settings')
  const household = await section()
  fireEvent.change(household.getByLabelText('Email address'), { target: { value: 'cleo@example.com' } })
  fireEvent.click(household.getByRole('button', { name: 'Invite' }))
  expect(await household.findByRole('alert')).toHaveTextContent('You have been signed out')
  expect(household.getByLabelText('Email address')).toHaveValue('cleo@example.com')
})
