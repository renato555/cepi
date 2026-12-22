import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import App from './App'
import type { Meal, MealChange, NewMeal, PlanChanges, User } from './api'
import { addDays, mondayOf, writeWeek } from './days'
import { choose } from './test-menu'

const ben: User = { id: 'ben', email: 'ben@example.com', name: 'Ben', picture_url: null }
const NUTRITION = { calories: 520, protein: 31.5, carbs: 60, fat: 4.2, outdated: false }

const card = (id: string, title: string, servings: number, mine = true, meals: string[] = []) => ({
  id,
  title,
  servings,
  mine,
  owner_name: mine ? 'Ben' : 'Ana',
  meals,
})
const RECIPES = [card('pie-id', 'Leek Pie', 4, false), card('soup-id', 'Leek Soup', 3), card('stew-id', 'Stew', 2)]

const meal = (id: string, day: string, title: string, more: Partial<Meal> = {}): Meal => ({
  id,
  day,
  title,
  label: null,
  from_recipe: false,
  recipe: null,
  servings: null,
  leftovers: false,
  ...more,
})
const stewRecipe = { id: 'stew-id', address: 'stew-k3v9x2', nutrition: NUTRITION }
const STEW = meal('m1', '2026-12-21', 'Stew', { label: 'dinner', from_recipe: true, recipe: stewRecipe, servings: 4 })
const AGAIN = meal('m2', '2026-12-22', 'Stew', { label: 'lunch', from_recipe: true, recipe: stewRecipe, leftovers: true })
const OUT = meal('m3', '2026-12-22', 'eating out', { label: 'dinner' })
const GONE = meal('m4', '2026-12-24', 'Old Pie', { from_recipe: true, servings: 1 })
const FULL = [STEW, AGAIN, OUT, GONE]

const SUITED = [
  card('oats-id', 'Apple Oats', 1, true, ['breakfast']),
  card('cake-id', 'Leek Cake', 4, false, ['snack']),
  card('eggs-id', 'Leek Eggs', 2, false, ['breakfast', 'dinner']),
  ...Array.from({ length: 6 }, (_, n) => card(`dish-${n}`, `Dish ${n}`, 2, true, ['breakfast'])),
]

/** The backend's plan, as far as the page can tell. `status` makes every change fail with it. */
function fakeApi(start: Meal[], recipes = RECIPES) {
  const api = {
    meals: start,
    removed: [] as Meal[],
    changes: [] as PlanChanges[],
    logged: [] as unknown[],
    status: 200,
    loadStatus: 200,
  }
  const planned = (new_: NewMeal | MealChange, old?: Meal): Meal => {
    const recipe = recipes.find((each) => each.id === new_.recipe_id)
    return {
      ...(old ?? meal(`new-${api.meals.length}`, new_.day!, new_.text ?? '')),
      ...(new_.day && { day: new_.day }),
      ...(new_.label && { label: new_.label === 'none' ? null : new_.label }),
      ...(new_.text && { title: new_.text }),
      ...(recipe && { title: recipe.title, from_recipe: true, recipe: { ...stewRecipe, id: recipe.id } }),
      ...(new_.servings && { servings: new_.servings }),
    }
  }
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      if (url === '/api/me') return Response.json(ben)
      if (url === '/api/recipes') return Response.json(recipes)
      if (url === '/api/log/recent') return Response.json([])
      if (url.startsWith('/api/plan?')) {
        if (api.loadStatus !== 200) return new Response(null, { status: api.loadStatus })
        const query = new URL(url, 'http://x').searchParams
        const [first, last] = [query.get('first')!, query.get('last')!]
        const days = []
        for (let day = first; day <= last; day = addDays(day, 1))
          days.push({ day, meals: api.meals.filter((each) => each.day === day) })
        return Response.json({ days })
      }
      if (!init) return new Response(null, { status: 404 })
      if (api.status === 422) return Response.json({ detail: 'A day can have at most 10 meals.' }, { status: 422 })
      if (api.status !== 200) return new Response(null, { status: api.status })
      if (url === '/api/log') {
        api.logged.push(JSON.parse(String(init.body)))
        return Response.json({}, { status: 201 })
      }
      const restored = /^\/api\/plan\/(.+)\/restore$/.exec(url)?.[1]
      if (restored) {
        api.meals = [...api.meals, ...api.removed.filter((each) => each.id === restored)]
        return new Response(null, { status: 204 })
      }
      const body = JSON.parse(String(init.body)) as PlanChanges
      api.changes.push(body)
      const { add = [], change = [], remove = [] } = body
      const there = (id: string) => api.meals.some((each) => each.id === id)
      const not_found = [...change.map((each) => each.id), ...remove].filter((id) => !there(id))
      const removed = api.meals.filter((each) => remove.includes(each.id))
      api.removed.push(...removed)
      api.meals = [
        ...api.meals
          .filter((each) => !remove.includes(each.id))
          .map((each) => planned(change.find((c) => c.id === each.id) ?? { id: each.id }, each)),
        ...add.map((each) => planned(each)),
      ]
      return Response.json({ added: [], changed: [], removed, not_found })
    }),
  )
  return api
}

async function open(start: Meal[] = FULL, path = '/plan', recipes = RECIPES) {
  window.history.replaceState(null, '', path)
  const api = fakeApi(start, recipes)
  render(<App />)
  await screen.findByRole('heading', { name: 'Meal plan' })
  await waitFor(() => expect(screen.queryByText('Loading the plan…')).toBeNull())
  return api
}

const day = (name: RegExp) => within(screen.getByRole('region', { name }))
const rows = (name: RegExp) =>
  day(name)
    .queryAllByRole('listitem')
    .map((row) => row.querySelector('div')!.textContent)
const dialog = () => within(screen.getByRole('dialog'))
const type = (label: string, value: string) => fireEvent.change(dialog().getByLabelText(label), { target: { value } })
const press = (name: string | RegExp) => fireEvent.click(screen.getByRole('button', { name }))
const closed = () => waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'], now: new Date(2026, 11, 22, 23, 30) })
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

test('weeks go from Monday to Sunday', () => {
  expect(['2026-12-21', '2026-12-22', '2026-12-27', '2027-01-01'].map(mondayOf)).toEqual([
    '2026-12-21',
    '2026-12-21',
    '2026-12-21',
    '2026-12-28',
  ])
  expect(writeWeek('2026-12-21')).toMatch(/^21\s?–\s?27 December$/)
  expect(writeWeek('2026-12-28')).toMatch(/^28 December 2026\s–\s3 January 2027$/)
})

test('the header leads to this week, with each day and its meals', async () => {
  await open()
  expect(screen.getByRole('link', { name: 'Meal plan' })).toHaveAttribute('aria-current', 'page')
  expect(screen.getByRole('heading', { name: /^This week, 21/ })).toBeInTheDocument()
  const days = screen
    .getAllByRole('region')
    .map((region) => region.querySelector('h2 .visually-hidden')?.textContent)
  expect(days).toEqual([
    'Yesterday, Monday 21 December',
    'Today, Tuesday 22 December',
    'Tomorrow, Wednesday 23 December',
    'Thursday 24 December',
    'Friday 25 December',
    'Saturday 26 December',
    'Sunday 27 December',
  ])
  expect(rows(/Monday/)).toEqual(['DinnerStew4 servings520 kcal · 32 g protein per serving'])
  expect(day(/Monday/).getByRole('link', { name: 'Stew' })).toHaveAttribute('href', '/recipes/stew-k3v9x2')
  expect(rows(/Today/)).toEqual([expect.stringContaining('LunchStewLeftovers'), 'Dinnereating out'])
  expect(rows(/Thursday/)).toEqual(["Old Pie1 servingThe recipe isn't available any more."])
  expect(day(/Thursday/).queryByRole('link')).toBeNull()
  expect(rows(/Friday/)).toEqual([])
})

test('any other week, by the links or its address', async () => {
  await open([meal('n', '2026-12-28', 'later')])
  expect(screen.getByText(/Nothing planned in this week yet/)).toBeInTheDocument()
  fireEvent.click(screen.getByRole('link', { name: 'Next week' }))
  expect(await screen.findByText('later')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('link', { name: 'Go to this week' }))
  await waitFor(() => expect(screen.queryByText('later')).toBeNull())
  fireEvent.click(screen.getByRole('link', { name: 'Previous week' }))
  expect(await screen.findByRole('region', { name: /Monday 14 December/ })).toBeInTheDocument()
})

test('an address that is not a day is no page', async () => {
  window.history.replaceState(null, '', '/plan/nonsense')
  fakeApi([])
  render(<App />)
  expect(await screen.findByRole('heading', { name: 'Page not found' })).toBeInTheDocument()
})

test('a recipe is found by its title and planned with the servings to cook', async () => {
  const api = await open([])
  press('Add a meal on Wednesday 23 December')
  expect(dialog().getByRole('button', { name: 'Add' })).toBeDisabled()
  type('What', 'leek')
  const found = within(await screen.findByRole('group', { name: 'Recipes' }))
  expect(found.getAllByRole('button').map((each) => each.textContent)).toEqual(['Leek Pie From Ana', 'Leek Soup'])
  fireEvent.click(found.getByRole('button', { name: 'Leek Soup' }))
  expect(dialog().getByLabelText('What')).toHaveValue('Leek Soup')
  expect(dialog().getByLabelText('Servings to cook')).toHaveValue('3')
  for (const wrong of ['', '0', '1.5', '101', 'two']) {
    type('Servings to cook', wrong)
    expect(dialog().getByLabelText('Servings to cook')).toHaveAccessibleDescription(/whole number/)
    expect(dialog().getByRole('button', { name: 'Add' })).toBeDisabled()
  }
  type('Servings to cook', '6')
  press('Add')
  await closed()
  await waitFor(() => expect(rows(/Wednesday/)).toHaveLength(1))
  expect(api.changes).toEqual([
    { add: [{ day: '2026-12-23', label: 'dinner', recipe_id: 'soup-id', leftovers: false, servings: 6 }] },
  ])
})

test('before anything is typed, the dialog shows what suits the chosen meal', async () => {
  const api = await open([], '/plan', SUITED)
  press('Add a meal on Wednesday 23 December')
  const listed = (name: string) =>
    within(dialog().getByRole('group', { name }))
      .getAllByRole('button')
      .map((each) => each.textContent)
  await dialog().findByRole('group', { name: 'Recipes for dinner' })
  expect(dialog().getByLabelText('What')).toHaveFocus()
  expect(listed('Recipes for dinner')).toEqual(['Leek Eggs From Ana'])
  // All of them, not only the first few.
  type('Meal', 'breakfast')
  expect(listed('Recipes for breakfast')).toHaveLength(8)
  expect(dialog().queryByRole('group', { name: 'Recipes for dinner' })).toBeNull()
  // No recipe suits, or any time: all of the household's.
  for (const other of ['lunch', '']) {
    type('Meal', other)
    expect(listed('Recipes')).toHaveLength(9)
  }

  // Typing finds every recipe, those that suit the meal first.
  type('What', 'leek')
  expect(listed('Recipes')).toEqual(['Leek Cake From Ana', 'Leek Eggs From Ana'])
  type('Meal', 'breakfast')
  expect(listed('Recipes')).toEqual(['Leek Eggs From Ana', 'Leek Cake From Ana'])
  type('What', 'dish')
  expect(listed('Recipes')).toHaveLength(5)

  type('What', '')
  fireEvent.click(dialog().getByRole('button', { name: 'Apple Oats' }))
  expect(dialog().queryByRole('group', { name: /^Recipes/ })).toBeNull()
  // It can be planned for any other meal.
  type('Meal', 'snack')
  press('Add')
  await closed()
  expect(api.changes).toEqual([
    { add: [{ day: '2026-12-23', label: 'snack', recipe_id: 'oats-id', leftovers: false, servings: 1 }] },
  ])
})

test('anything else is planned as a text, also after a recipe was chosen', async () => {
  const api = await open([])
  press('Add a meal on Wednesday 23 December')
  type('What', 'stew')
  fireEvent.click(await screen.findByRole('button', { name: 'Stew' }))
  type('What', ' eating out ')
  expect(dialog().queryByLabelText('Servings to cook')).toBeNull()
  type('Meal', '')
  press('Add')
  await closed()
  expect(api.changes).toEqual([{ add: [{ day: '2026-12-23', label: null, text: 'eating out' }] }])
})

test('changing sends only what changed, and a moved meal is followed to its week', async () => {
  const api = await open()
  const change = async (name: RegExp, fill: () => void) => {
    fireEvent.click(day(name).getAllByRole('button', { name: /^More for/ })[0])
    fireEvent.click(screen.getByRole('menuitem', { name: /^Change/ }))
    fill()
    press('Save')
    await closed()
    return api.changes.at(-1)!.change![0]
  }
  expect(await change(/Monday/, () => type('Day', '2026-12-25'))).toEqual({ id: 'm1', day: '2026-12-25' })
  await waitFor(() => expect(rows(/Friday/)).toHaveLength(1))
  expect(await change(/Friday/, () => type('Meal', ''))).toEqual({ id: 'm1', label: 'none' })
  expect(await change(/Friday/, () => type('Servings to cook', '2'))).toEqual({
    id: 'm1',
    recipe_id: 'stew-id',
    leftovers: false,
    servings: 2,
  })
  expect(await change(/Friday/, () => fireEvent.click(dialog().getByRole('checkbox')))).toEqual({
    id: 'm1',
    recipe_id: 'stew-id',
    leftovers: true,
  })
  expect(await change(/Friday/, () => type('What', 'pizza'))).toEqual({ id: 'm1', text: 'pizza' })
  // The recipe is gone; the rest can still change.
  expect(await change(/Thursday/, () => type('Servings to cook', '3'))).toEqual({
    id: 'm4',
    leftovers: false,
    servings: 3,
  })
  const count = api.changes.length
  await change(/Thursday/, () => {})
  expect(api.changes).toHaveLength(count)

  await change(/Thursday/, () => type('Day', '2026-12-30'))
  expect(await screen.findByRole('region', { name: /Wednesday 30 December/ })).toBeInTheDocument()
  expect(await screen.findByText('Old Pie')).toBeInTheDocument()
})

test('removing a meal can be undone', async () => {
  const api = await open()
  await choose('More for eating out', 'Remove eating out')
  await waitFor(() => expect(rows(/Today/)).toHaveLength(1))
  expect(api.changes).toEqual([{ remove: ['m3'] }])
  expect(screen.getByRole('status')).toHaveTextContent('Removed “eating out”.')
  press('Undo')
  await waitFor(() => expect(rows(/Today/)).toHaveLength(2))
  expect(screen.queryByRole('button', { name: 'Undo' })).toBeNull()
})

test('Ate this logs the own portion on the day of the meal, leftovers too', async () => {
  const api = await open()
  fireEvent.click(day(/Today/).getByRole('button', { name: 'Ate this: Stew' }))
  expect(screen.getByRole('dialog', { name: 'Log “Stew”' })).toBeInTheDocument()
  expect(dialog().getByLabelText('Servings')).toHaveValue('1')
  expect(dialog().getByLabelText('Day')).toHaveValue('2026-12-22')
  type('Servings', '1,5')
  press('Log it')
  await closed()
  expect(api.logged).toEqual([{ day: '2026-12-22', recipe_id: 'stew-id', servings: 1.5 }])
  expect(screen.getByRole('status')).toHaveTextContent('Logged for today. See the log')
  expect(api.changes).toEqual([])
})

test('a meal without nutrition opens the entry form with its name and day', async () => {
  const api = await open()
  fireEvent.click(day(/Thursday/).getByRole('button', { name: 'Ate this: Old Pie' }))
  expect(screen.getByRole('dialog', { name: 'Add to the log' })).toBeInTheDocument()
  expect(dialog().getByLabelText('What')).toHaveValue('Old Pie')
  expect(dialog().getByLabelText('Day')).toHaveValue('2026-12-24')
  type('Calories (kcal)', '400')
  press('Save')
  await closed()
  expect(api.logged).toEqual([{ day: '2026-12-24', name: 'Old Pie', nutrition: { calories: 400 } }])
  expect(screen.getByRole('link', { name: 'See the log' })).toHaveAttribute('href', '/log/2026-12-24')
})

test('a change that fails says why, and nothing typed is lost', async () => {
  const api = await open()
  api.status = 422
  press('Add a meal on Wednesday 23 December')
  type('What', 'soup')
  press('Add')
  expect(await dialog().findByRole('alert')).toHaveTextContent('at most 10 meals')
  expect(dialog().getByLabelText('What')).toHaveValue('soup')
  press('Cancel')

  api.status = 500
  await choose('More for eating out', 'Remove eating out')
  expect(await screen.findByRole('alert')).toHaveTextContent('Something went wrong')
  expect(rows(/Today/)).toHaveLength(2)

  // Someone else removed it in the meantime.
  api.status = 200
  api.meals = api.meals.filter((each) => each.id !== 'm3')
  await choose('More for eating out', 'Change eating out')
  type('What', 'pizza')
  press('Save')
  expect(await dialog().findByRole('alert')).toHaveTextContent('Someone removed this meal')
  press('Cancel')
  await waitFor(() => expect(rows(/Today/)).toHaveLength(1))
})

test("coming back to the page shows the others' changes; when that fails, what is there stays", async () => {
  const api = await open()
  api.meals = [meal('x', '2026-12-22', 'pancakes')]
  fireEvent(document, new Event('visibilitychange'))
  await waitFor(() => expect(rows(/Today/)).toEqual(['pancakes']))
  api.loadStatus = 500
  fireEvent(document, new Event('visibilitychange'))
  expect(await screen.findByRole('alert')).toHaveTextContent('500')
  expect(rows(/Today/)).toEqual(['pancakes'])
})

test('when the session has ended, the page asks to sign in', async () => {
  const api = await open()
  api.status = 401
  await choose('More for eating out', 'Remove eating out')
  expect(await screen.findByRole('link', { name: 'Sign in with Google' })).toBeInTheDocument()
})

test('next to the week is what is to buy, with what the chosen day needs marked', async () => {
  const api = fetchWithGroceries()
  window.history.replaceState(null, '', '/plan')
  render(<App />)
  const dock = within(await screen.findByRole('complementary', { name: '2 to buy' }))
  // Today has only leftovers and a text.
  expect(dock.getByRole('status')).toHaveTextContent('Today needs nothing that CEPI knows of.')
  fireEvent.click(screen.getByRole('button', { name: 'Show Monday 21 December' }))
  await waitFor(() =>
    expect(dock.getByRole('status')).toHaveTextContent('Yesterday needs 3 things: 1 on this list, 1 at home, 1 not added yet.'),
  )
  expect(dock.getByText('leek').closest('li')).toHaveClass('needed')
  expect(dock.getByText('milk').closest('li')).not.toHaveClass('needed')
  expect(day(/Monday/).getByText('To buy: leek')).toBeInTheDocument()
  fireEvent.click(dock.getByRole('checkbox', { name: /leek/ }))
  await waitFor(() => expect(api.ticks).toEqual([{ id: 'leek', version: 1, ticked: true }]))
})

/** The plan of `fakeApi`, the recipe of the stew, and groceries. */
function fetchWithGroceries() {
  fakeApi(FULL)
  const plan = globalThis.fetch
  const seen = { ticks: [] as unknown[] }
  const item = (name: string, to_buy: boolean) => ({
    id: name, name, to_buy, amounts: [], bought: null, note: '', section: 'other', version: 1, changed_at: '2026-12-20T10:00:00Z',
  })
  const items = [item('leek', true), item('milk', true), item('rice', false)]
  vi.stubGlobal('fetch', async (url: string, init?: RequestInit) => {
    if (url === '/api/groceries') return Response.json({ items })
    if (url === '/api/groceries/ticks') {
      seen.ticks.push(...(JSON.parse(String(init!.body)) as { ticks: unknown[] }).ticks)
      return Response.json({ items })
    }
    if (url === '/api/recipes/stew-k3v9x2') {
      const line = (name: string, optional = false) => ({ item: name, optional })
      const ingredients = [line('Leek'), { group: 'Sides', items: [line('rice'), line('stock')] }, line('dill', true)]
      return Response.json({ ingredients })
    }
    return plan(url, init)
  })
  return seen
}
