import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import App from './App'
import type { Household, Invitation, RecipeCard, RecipeDetail, User } from './api'

const ben: User = { id: 'ben', email: 'ben@example.com', name: 'Ben', picture_url: null, language: 'en' }

const recipe = (id: string, title: string, mine: boolean): RecipeDetail & RecipeCard => ({
  id,
  address: `${title.toLowerCase()}-k3v9x2`,
  language: 'en',
  title,
  description: '',
  servings: 2,
  prep_minutes: 10,
  cook_minutes: 20,
  ingredients: [{ item: 'bean', amount: 200, unit: 'g', optional: false }],
  instructions: ['Cook it.'],
  image_url: null,
  nutrition: null,
  meals: [],
  mine,
  owner_name: mine ? 'Ben' : 'Ana',
  photo_generation: null,
})
const CURRY = recipe('anas-id', 'Curry', false)
const SOUP = recipe('own-id', 'Soup', true)

const ME = { id: 'ben', name: 'Ben', me: true, picture_url: null }
const ANA = { id: 'ana', name: 'Ana', me: false, picture_url: null }
const ALONE: Household = { members: [ME], invitations: [], links: [] }
const TOGETHER: Household = { members: [ME, ANA], invitations: [], links: [] }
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
    'GET /api/invite-links': [],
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

beforeEach(() => {
  sessionStorage.clear()
  localStorage.clear()
})
afterEach(() => vi.unstubAllGlobals())

// --- the list -------------------------------------------------------------------------------------

test("the list has the household's recipes with the others' names, and can show just mine", async () => {
  fakeApi({ 'GET /api/recipes': [CURRY, SOUP], [`GET /api/recipes/${SOUP.address}`]: SOUP })
  open('/recipes')
  expect(await screen.findAllByRole('article')).toHaveLength(2)
  expect(within(screen.getByRole('link', { name: 'Curry' }).closest('article')!).getByText('From Ana')).toBeInTheDocument()
  expect(screen.queryByText('From Ben')).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: "Household" })).toHaveAttribute('aria-pressed', 'true')

  fireEvent.click(screen.getByRole('button', { name: 'Mine' }))
  expect(titles()).toEqual(['Soup'])
  expect(screen.getByText('1 recipe')).toBeInTheDocument()

  // Still so after looking at one.
  fireEvent.click(screen.getByRole('link', { name: 'Soup' }))
  fireEvent.click(await screen.findByRole('link', { name: 'Back' }))
  await waitFor(() => expect(titles()).toEqual(['Soup']))

  fireEvent.click(screen.getByRole('button', { name: "Household" }))
  expect(titles()).toEqual(['Curry', 'Soup'])
})

test('just mine without any own recipe says so', async () => {
  fakeApi({ 'GET /api/recipes': [CURRY] })
  open('/recipes')
  fireEvent.click(await screen.findByRole('button', { name: 'Mine' }))
  expect(screen.getByRole('heading', { name: 'No recipes of your own yet' })).toBeInTheDocument()
  expect(screen.queryByRole('article')).not.toBeInTheDocument()
})

test("a member's recipe can be copied and nothing else, and Back goes to the list", async () => {
  fakeApi({ [`GET /api/recipes/${CURRY.address}`]: CURRY })
  open(`/recipes/${CURRY.address}`)
  expect(await screen.findByText('From Ana')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Save a copy' })).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'More for this recipe' })).not.toBeInTheDocument()
  for (const name of ['Edit', 'Share', 'Delete', 'Remove', 'Generate photo']) {
    expect(screen.queryByRole('button', { name })).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name })).not.toBeInTheDocument()
  }
  expect(screen.getByRole('link', { name: 'Back' })).toHaveAttribute('href', '/recipes')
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
  open('/recipes')
  fireEvent.click(await screen.findByRole('button', { name: 'See the invitation' }))
  const dialog = within(screen.getByRole('dialog', { name: 'Join Ana in a household?' }))
  expect(dialog.getByText('Also in it: Cleo and someone without a name.')).toBeInTheDocument()
  expect(dialog.getByText(/sees all recipes of everyone in it/)).toBeInTheDocument()
  expect(dialog.getByText(/AI assistant can read the preferences of everyone/)).toBeInTheDocument()
  const warning = dialog.getByText(/your own groceries are deleted/)
  expect(warning).toHaveTextContent("Your usual items are added to the household's.")
  expect(warning).toHaveTextContent('Your recipes and preferences stay.')

  // Looking at it decides nothing.
  fireEvent.click(dialog.getByRole('button', { name: 'Not now' }))
  expect(fetchMock.mock.calls.every(([, init]) => init === undefined)).toBe(true)

  fireEvent.click(screen.getByRole('button', { name: 'See the invitation' }))
  fireEvent.click(screen.getByRole('button', { name: 'Accept' }))
  expect(await screen.findByText('You are in a household with Ana now.')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'See the groceries' })).toHaveAttribute('href', '/groceries')
  const [, sent] = fetchMock.mock.calls.find(([url]) => url === '/api/invitations/i1/accept')!
  expect(sent).toEqual({ method: 'POST' })
  expect(await screen.findByText('From Ana')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'See the invitation' })).not.toBeInTheDocument()
})

test('declining an invitation takes it away', async () => {
  const fetchMock = fakeApi({ 'GET /api/invitations': [FROM_ANA], 'DELETE /api/invitations/i1': 200 })
  open('/recipes')
  fireEvent.click(await screen.findByRole('button', { name: 'See the invitation' }))
  fireEvent.click(screen.getByRole('button', { name: 'Decline' }))
  await waitFor(() => expect(screen.queryByText(/invites you/)).not.toBeInTheDocument())
  expect(fetchMock).toHaveBeenCalledWith('/api/invitations/i1', { method: 'DELETE' })
})

test('an invitation that was withdrawn, or that has to wait, says so', async () => {
  fakeApi({ 'GET /api/invitations': [FROM_ANA] })
  open('/recipes')
  fireEvent.click(await screen.findByRole('button', { name: 'See the invitation' }))
  fireEvent.click(screen.getByRole('button', { name: 'Accept' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('This invitation is no longer there.')

  const detail = { code: 'in_household_with_others', values: {} }
  vi.stubGlobal('fetch', async () => Response.json({ detail }, { status: 422 }))
  fireEvent.click(screen.getByRole('button', { name: 'Accept' }))
  await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('Leave it first, on the Groceries page'))
})

// --- Settings -------------------------------------------------------------------------------------

test('Settings only says that the household reads the preferences', async () => {
  fakeApi({ 'GET /api/household': TOGETHER, 'GET /api/invitations': [FROM_ANA] })
  open('/settings')
  expect(await screen.findByText(/AI assistant of everyone in your household reads it too/)).toBeInTheDocument()
  expect(screen.queryByRole('heading', { name: 'Household' })).not.toBeInTheDocument()
  expect(screen.queryByText(/invites you/)).not.toBeInTheDocument()
  cleanup()

  fakeApi({})
  open('/settings')
  expect(await screen.findByRole('textbox', { name: 'Preferences' })).toBeInTheDocument()
  expect(screen.queryByText(/AI assistant of everyone in your household/)).not.toBeInTheDocument()
})

// --- on the groceries -----------------------------------------------------------------------------

const LINK = { id: 'l1', made_by: 'Ben', created_at: '2026-12-24T10:00:00Z', expires_at: '2026-12-31T10:00:00Z' }
const LINKED: Household = { members: [ME], invitations: [], links: [LINK] }
const WAITING: Household = {
  members: [ME],
  invitations: [{ id: 'i2', email: 'cleo@example.com', invited_by: 'Ben' }],
  links: [],
}
const grocery = (name: string) => ({
  id: `id-${name}`,
  name,
  amounts: [],
  note: '',
  section: 'other',
  section_known: true,
  to_buy: true,
  bought: null,
  version: 1,
})
const list = (...names: string[]) => ({ items: names.map(grocery), usual: [] })

/** The groceries page with these answers; returns what was requested and the panel. */
async function openGroceries(answers: Record<string, Answer>) {
  const fetchMock = fakeApi({
    'GET /api/groceries': list('milk'),
    'GET /api/groceries/suggestions': [],
    ...answers,
  })
  open('/groceries')
  await screen.findByText('milk', { selector: 'li strong' })
  return fetchMock
}
const panel = async () => within(await screen.findByRole('region', { name: 'Who shares this list' }))
const circles = () =>
  [...screen.getByRole('button', { name: 'Your household' }).children].map((each) =>
    each instanceof HTMLImageElement ? each.src : each.textContent,
  )

test('the panel says who shares the list', async () => {
  let now: Household = ALONE
  await openGroceries({ 'GET /api/household': () => now })
  const shown = await panel()
  expect(shown.getByText('Only you see this list')).toBeInTheDocument()
  expect(shown.getByText('Shop with someone? Add them and tick it off together.')).toBeInTheDocument()
  expect(circles()).toEqual(['B'])

  // What changed elsewhere shows without a reload.
  const changesTo = async (next: Household, title: string) => {
    now = next
    fireEvent(document, new Event('visibilitychange'))
    expect(await shown.findByText(title)).toBeInTheDocument()
  }
  await changesTo(LINKED, "Your invite link isn't used yet")
  expect(shown.getByText('You share the list as soon as they join.')).toBeInTheDocument()
  expect(circles()).toEqual(['B', ''])
  await changesTo({ ...LINKED, links: [LINK, { ...LINK, id: 'l2' }] }, "2 invite links aren't used yet")

  await changesTo(WAITING, 'Waiting for cleo@example.com')
  expect(shown.getByText('You share the list as soon as they accept.')).toBeInTheDocument()
  expect(circles()).toEqual(['B', 'C'])

  const second = { id: 'i3', email: 'dora@example.com', invited_by: 'Ben' }
  await changesTo({ ...WAITING, invitations: [...WAITING.invitations, second] }, 'Waiting for cleo@example.com and 1 more')

  const picture_url = 'https://pictures.example/ana'
  await changesTo({ ...WAITING, members: [ME, { ...ANA, picture_url }] }, 'You and Ana share this list')
  expect(shown.getByText('What one of you changes, the other sees.')).toBeInTheDocument()
  expect(circles()).toEqual(['B', picture_url, 'C'])

  const more = ['Cleo', 'Dora', 'Eva'].map((name) => ({ id: name, name, me: false, picture_url: null, language: 'en' }))
  await changesTo({ ...TOGETHER, members: [ME, ANA, ...more] }, 'You, Ana, Cleo, Dora and Eva share this list')
  expect(shown.getByText('What one of you changes, the others see.')).toBeInTheDocument()
  expect(circles()).toEqual(['B', 'A', 'C', '+2'])
})

test('the list works when the household fails to load', async () => {
  const fetchMock = await openGroceries({ 'GET /api/household': 500, 'POST /api/groceries/ticks': list() })
  await waitFor(() => expect(fetchMock.mock.calls.some(([url]) => url === '/api/household')).toBe(true))
  expect(screen.queryByRole('region', { name: 'Who shares this list' })).not.toBeInTheDocument()
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  fireEvent.click(screen.getByRole('checkbox', { name: 'milk' }))
  await waitFor(() => expect(screen.queryByText('milk')).not.toBeInTheDocument())
})

test('adding a member makes a link to send to one person', async () => {
  const share = vi.fn(async () => {})
  const writeText = vi.fn(async () => {})
  vi.stubGlobal('navigator', Object.assign(Object.create(navigator), { share, clipboard: { writeText } }))
  let answer: object | number = 500
  const fetchMock = await openGroceries({ 'POST /api/household/links': () => answer })
  fireEvent.click((await panel()).getByRole('button', { name: 'Add member' }))
  const dialog = within(screen.getByRole('dialog', { name: 'Add someone to your household' }))
  expect(dialog.getByText('Send them a link. It lets them into CEPI and into your household.')).toBeInTheDocument()
  expect(dialog.getByRole('heading', { name: 'What you will share' })).toBeInTheDocument()
  expect(dialog.getAllByRole('listitem')).toHaveLength(3)
  expect(dialog.getByText('When they join, your list replaces their own.')).toBeInTheDocument()
  expect(dialog.queryByRole('textbox')).not.toBeInTheDocument()
  // Nothing is made before they ask.
  expect(fetchMock.mock.calls.some(([, init]) => init?.method === 'POST')).toBe(false)

  fireEvent.click(dialog.getByRole('button', { name: 'Create invite link' }))
  expect(await dialog.findByRole('alert')).toBeInTheDocument()

  answer = { link: 'https://cepi.example/invite#one', household: LINKED }
  fireEvent.click(dialog.getByRole('button', { name: 'Create invite link' }))
  expect(await dialog.findByRole('heading', { name: 'Send this link' })).toHaveFocus()
  expect(dialog.queryByRole('alert')).not.toBeInTheDocument()
  expect(dialog.getByText('It works for one person. Create another link for each person you add.')).toBeInTheDocument()
  expect(dialog.getByText(/CEPI can't show it again/)).toBeInTheDocument()
  fireEvent.click(dialog.getByRole('button', { name: 'Copy the link' }))
  expect(writeText).toHaveBeenCalledWith('https://cepi.example/invite#one')
  fireEvent.click(dialog.getByRole('button', { name: 'Send link' }))
  expect(share).toHaveBeenCalledWith(expect.objectContaining({ url: 'https://cepi.example/invite#one' }))

  answer = { link: 'https://cepi.example/invite#two', household: { ...LINKED, links: [LINK, { ...LINK, id: 'l2' }] } }
  fireEvent.click(dialog.getByRole('button', { name: 'Create another link' }))
  expect(await dialog.findByText('https://cepi.example/invite#two')).toBeInTheDocument()
  expect(dialog.queryByText('https://cepi.example/invite#one')).not.toBeInTheDocument()

  fireEvent.click(dialog.getByRole('button', { name: 'Done' }))
  expect((await panel()).getByText("2 invite links aren't used yet")).toBeInTheDocument()
})

test('without a way to send it from the browser, the link can only be copied', async () => {
  await openGroceries({ 'POST /api/household/links': { link: 'https://cepi.example/invite#one', household: LINKED } })
  fireEvent.click((await panel()).getByRole('button', { name: 'Add member' }))
  fireEvent.click(screen.getByRole('button', { name: 'Create invite link' }))
  expect(await screen.findByRole('button', { name: 'Copy the link' })).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Send link' })).not.toBeInTheDocument()
})

test('an unused link into the household can be cancelled', async () => {
  const fetchMock = await openGroceries({
    'GET /api/household': LINKED,
    'DELETE /api/household/links/l1': ALONE,
  })
  await panel()
  fireEvent.click(screen.getByRole('button', { name: 'Your household' }))
  const links = screen.getByRole('list', { name: 'Unused invite links' })
  expect(links).toHaveTextContent('Made by Ben on 24 Dec 2026, works until 31 Dec 2026')
  fireEvent.click(within(links).getByRole('button', { name: 'Cancel the invite link made on 24 Dec 2026' }))
  await waitFor(() => expect(links).not.toBeInTheDocument())
  expect(fetchMock).toHaveBeenCalledWith('/api/household/links/l1', { method: 'DELETE' })
  expect((await panel()).getByText('Only you see this list')).toBeInTheDocument()
})

test('whoever comes from an invite link has the invitation open, until they close it', async () => {
  fakeApi({ 'GET /api/invitations': [FROM_ANA], 'GET /api/groceries': list('milk'), 'GET /api/groceries/suggestions': [] })
  open('/groceries?invitation=i1')
  const dialog = await screen.findByRole('dialog', { name: 'Join Ana in a household?' })
  expect(dialog).toHaveTextContent('your own groceries are deleted')
  fireEvent.click(within(dialog).getByRole('button', { name: 'Not now' }))
  expect(dialog).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'See the invitation' })).toBeInTheDocument()
})

test('the household dialog withdraws, removes and leaves, and leads to adding someone', async () => {
  let left = false
  const fetchMock = await openGroceries({
    'GET /api/household': { ...TOGETHER, invitations: WAITING.invitations },
    'GET /api/groceries': () => (left ? list() : list('milk')),
    'DELETE /api/household/invitations/i2': TOGETHER,
    'DELETE /api/household/members/ben': () => {
      left = true
      return ALONE
    },
  })
  await panel()
  fireEvent.click(screen.getByRole('button', { name: 'Your household' }))
  const household = screen.getByRole('dialog', { name: 'Your household' })
  const dialog = within(household)
  expect(dialog.getByRole('button', { name: 'Remove Ana' })).toBeInTheDocument()
  fireEvent.click(dialog.getByRole('button', { name: 'Withdraw the invitation for cleo@example.com' }))
  await waitFor(() => expect(dialog.queryByText('cleo@example.com')).not.toBeInTheDocument())

  // Escape closes only the question.
  fireEvent.click(dialog.getByRole('button', { name: 'Leave the household' }))
  fireEvent(screen.getByRole('dialog', { name: 'Leave the household?' }), new Event('cancel', { cancelable: true }))
  expect(screen.queryByRole('dialog', { name: 'Leave the household?' })).not.toBeInTheDocument()
  expect(household).toBeInTheDocument()
  expect(fetchMock.mock.calls.some(([url]) => url === '/api/household/members/ben')).toBe(false)

  fireEvent.click(dialog.getByRole('button', { name: 'Leave the household' }))
  const question = within(screen.getByRole('dialog', { name: 'Leave the household?' }))
  fireEvent.click(question.getByRole('button', { name: 'Leave' }))
  expect(await screen.findByText('Nothing to buy')).toBeInTheDocument()
  expect(dialog.queryByRole('button', { name: 'Leave the household' })).not.toBeInTheDocument()

  fireEvent.click(dialog.getByRole('button', { name: 'Add member' }))
  expect(screen.getByRole('dialog', { name: 'Add someone to your household' })).toBeInTheDocument()
  expect(household).not.toBeInTheDocument()
})

test('accepting an invitation on the groceries brings the household and its groceries, without old ticks', async () => {
  localStorage.setItem('cepi-ticks-ben', '{"id-milk":{"version":1,"ticked":true}}')
  let joined = false
  const fetchMock = fakeApi({
    'GET /api/invitations': [FROM_ANA],
    'GET /api/household': () => (joined ? TOGETHER : ALONE),
    'GET /api/groceries': () => (joined ? list('rice') : list('milk')),
    'GET /api/groceries/suggestions': [],
    // Not reachable for ticks at first, so that one still waits.
    'POST /api/groceries/ticks': () => {
      throw new TypeError('Failed to fetch')
    },
    'POST /api/invitations/i1/accept': () => {
      joined = true
      return TOGETHER
    },
  })
  open('/groceries')
  fireEvent.click(await screen.findByRole('button', { name: 'See the invitation' }))
  expect(localStorage.getItem('cepi-ticks-ben')).not.toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Accept' }))

  expect(await screen.findByText('You are in a household with Ana now.')).toBeInTheDocument()
  expect(screen.queryByRole('link', { name: 'See the groceries' })).not.toBeInTheDocument()
  expect((await panel()).getByText('You and Ana share this list')).toBeInTheDocument()
  expect(await screen.findByText('rice', { selector: 'li strong' })).toBeInTheDocument()
  expect(screen.queryByText('milk')).not.toBeInTheDocument()
  expect(localStorage.getItem('cepi-ticks-ben')).toBeNull()
  const after = fetchMock.mock.calls.map(([url]) => url)
  expect(after.slice(after.indexOf('/api/invitations/i1/accept'))).not.toContain('/api/groceries/ticks')
})

test('someone alone reads what a household shares, and has nothing to leave', async () => {
  await openGroceries({})
  await panel()
  fireEvent.click(screen.getByRole('button', { name: 'Your household' }))
  const dialog = within(screen.getByRole('dialog', { name: 'Your household' }))
  expect(dialog.getByRole('list', { name: 'Members' })).toHaveTextContent('Ben (you)')
  expect(dialog.queryByRole('button', { name: /Leave/ })).not.toBeInTheDocument()
  expect(dialog.getByText('What a household shares')).toBeInTheDocument()
  expect(dialog.getByText(/sees all recipes of everyone in it/)).toBeInTheDocument()
  expect(dialog.getByText(/AI assistant can read the preferences of everyone/)).toBeInTheDocument()
  expect(dialog.getByText(/shares the groceries/)).toBeInTheDocument()
})

test('removing a member asks first and says what it means, and so does leaving', async () => {
  const cleo = { id: 'cleo', name: 'Cleo', me: false, picture_url: null, language: 'en' }
  const fetchMock = await openGroceries({
    'GET /api/household': { ...TOGETHER, members: [ME, ANA, cleo] },
    'DELETE /api/household/members/cleo': TOGETHER,
  })
  await panel()
  fireEvent.click(screen.getByRole('button', { name: 'Your household' }))
  const dialog = within(screen.getByRole('dialog', { name: 'Your household' }))
  fireEvent.click(dialog.getByRole('button', { name: 'Remove Cleo' }))
  expect(fetchMock.mock.calls.some(([, i]) => i?.method === 'DELETE')).toBe(false)
  const question = screen.getByRole('dialog', { name: 'Remove Cleo from the household?' })
  expect(question).toHaveTextContent('The groceries stay with you: Cleo starts with empty ones.')
  fireEvent.click(within(question).getByRole('button', { name: 'Remove' }))
  await waitFor(() => expect(dialog.queryByText('Cleo')).not.toBeInTheDocument())
  // The list is still the same.
  expect(screen.getByText('milk', { selector: 'li strong' })).toBeInTheDocument()

  fireEvent.click(dialog.getByRole('button', { name: 'Leave the household' }))
  expect(screen.getByRole('dialog', { name: 'Leave the household?' })).toHaveTextContent(
    'The groceries stay with the others',
  )
})

test('making a link after the session ended leads to signing in', async () => {
  await openGroceries({ 'POST /api/household/links': 401 })
  fireEvent.click((await panel()).getByRole('button', { name: 'Add member' }))
  fireEvent.click(screen.getByRole('button', { name: 'Create invite link' }))
  expect((await screen.findAllByRole('link', { name: /Sign in/ })).length).toBeGreaterThan(0)
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
})

test('a household and an invitation that failed to load come back by themselves', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true })
  try {
    let down = true
    await openGroceries({
      'GET /api/household': () => (down ? 500 : ALONE),
      'GET /api/invitations': () => (down ? 500 : [FROM_ANA]),
    })
    const missing = () => screen.queryByRole('region', { name: 'Who shares this list' })
    expect(missing()).not.toBeInTheDocument()

    down = false
    await act(() => vi.advanceTimersByTimeAsync(10_000))
    expect(await panel()).toBeTruthy()

    fireEvent(window, new Event('online'))
    expect(await screen.findByRole('button', { name: 'See the invitation' })).toBeInTheDocument()
  } finally {
    vi.useRealTimers()
  }
})
