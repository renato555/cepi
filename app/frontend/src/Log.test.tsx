import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { createMemoryRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { LogEntry, LogPage, Meal, RecipeCard, SomeNutrition, Sum } from './api'
import { addDays, isDay, today } from './days'
import Log from './Log'
import { choose } from './test-menu'

const some = (values: Partial<SomeNutrition>): SomeNutrition => ({
  calories: null,
  protein: null,
  carbs: null,
  fat: null,
  ...values,
})

const STEW: LogEntry = {
  id: 'stew-entry',
  day: '2026-12-22',
  name: 'Stew',
  nutrition: { calories: 780, protein: 47.2, carbs: 90, fat: 18 },
  servings: 1.5,
  recipe: { id: 'stew-id', address: 'stew-k3v9x2' },
}
const BUREK: LogEntry = {
  id: 'burek-entry',
  day: '2026-12-22',
  name: 'Burek',
  nutrition: some({ calories: 600 }),
  servings: null,
  recipe: null,
}
const TOTAL: Sum = {
  nutrition: { calories: 1380, protein: 47.2, carbs: 90, fat: 18 },
  incomplete: ['protein', 'carbs', 'fat'],
}
const ZERO: Sum = { nutrition: { calories: 0, protein: 0, carbs: 0, fat: 0 }, incomplete: [] }

function pageOf(day: string, changes: Partial<LogPage> = {}): LogPage {
  const week = [-6, -5, -4, -3, -2, -1, 0].map((n) => ({ day: addDays(day, n), total: null }))
  return { day, entries: [], total: ZERO, targets: some({}), week, average: null, ...changes }
}

const FULL = pageOf('2026-12-22', {
  entries: [STEW, BUREK],
  total: TOTAL,
  targets: some({ calories: 2000, protein: 40 }),
  week: pageOf('2026-12-22').week.map((d, i) => (i === 6 ? { ...d, total: TOTAL } : d)),
  average: TOTAL,
})

type Sent = { method: string; url: string; body?: unknown }

/** Serves FULL for 22 December and empty days otherwise; writes get each of `answers` in turn. */
function serve({
  recent = [] as LogEntry[],
  recipes = [] as RecipeCard[],
  planned = [] as Meal[],
  answers = [] as Response[],
} = {}) {
  const sent: Sent[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      if (init) {
        sent.push({ method: init.method!, url, ...(init.body ? { body: JSON.parse(String(init.body)) } : {}) })
        return answers.shift() ?? Response.json({})
      }
      if (url === '/api/log/recent') return Response.json(recent)
      if (url === '/api/recipes') return Response.json(recipes)
      if (url.startsWith('/api/plan')) {
        const day = new URL(url, 'http://x').searchParams.get('first')!
        return Response.json({ days: [{ day, meals: planned.filter((meal) => meal.day === day) }] })
      }
      const day = new URL(url, 'http://x').searchParams.get('day')!
      return Response.json(day === FULL.day ? FULL : pageOf(day))
    }),
  )
  return sent
}

function open(path = '/log', onSignedOut = () => {}) {
  const router = createMemoryRouter(
    [{ path: '/log/:day?', element: <Log onSignedOut={onSignedOut} notFound={<p>No such page</p>} /> }],
    { initialEntries: [path] },
  )
  render(<RouterProvider router={router} />)
  return router
}

const type = (label: string, value: string) =>
  fireEvent.change(within(screen.getByRole('dialog')).getByLabelText(label), { target: { value } })
const click = (name: string | RegExp) => fireEvent.click(screen.getByRole('button', { name }))
const value = (label: string) => (screen.getByLabelText(label) as HTMLInputElement).value

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'], now: new Date(2026, 11, 22, 23, 30) })
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

test('days are calendar dates where the browser is', () => {
  expect(today(new Date(2026, 0, 1, 0, 5))).toBe('2026-01-01')
  expect(today(new Date(2026, 0, 1, 23, 55))).toBe('2026-01-01')
  expect(addDays('2026-12-31', 1)).toBe('2027-01-01')
  expect(addDays('2026-03-29', 1)).toBe('2026-03-30') // summer time starts
  expect(['2026-02-28', '2026-02-29', '1999-12-31', '2101-01-01', 'today'].map(isDay)).toEqual([true, false, false, false, false])
})

test("shows today's entries and total against the targets, and says what is incomplete", async () => {
  serve()
  open()
  expect(await screen.findByRole('heading', { name: 'Today, Tuesday 22 December' })).toBeInTheDocument()
  const total = await screen.findByRole('region', { name: 'Total' })
  expect(within(total).getAllByRole('definition').map((dd) => dd.textContent)).toEqual([
    '1,380 of 2,000 kcal',
    'at least 47 of 40 g',
    'at least 90 g',
    'at least 18 g',
  ])
  expect([...total.querySelectorAll<HTMLElement>('.bar span')].map((bar) => bar.style.width)).toEqual(['69%', '100%'])
  expect(total).toHaveTextContent("some entries don't say protein, carbs or fat")

  const [stew, burek] = within(screen.getByRole('region', { name: 'Eaten' })).getAllByRole('listitem')
  expect(stew).toHaveTextContent('Stew · 1½ servings')
  expect(within(stew).getByRole('link', { name: 'Stew' })).toHaveAttribute('href', '/recipes/stew-k3v9x2')
  expect(burek).toHaveTextContent('600 kcal')
  expect(burek).not.toHaveTextContent('serving')
  expect(within(burek).queryByRole('link')).toBeNull()
})

test('the last 7 days with their average; days without entries are empty', async () => {
  serve()
  open()
  const rows = within(await screen.findByRole('table')).getAllByRole('row').map((row) => row.textContent)
  expect(rows).toHaveLength(9)
  expect(rows[1]).toBe('Wed 16 Dec––––')
  expect(rows[7]).toBe('Tue 22 Dec1,380≥ 47≥ 90≥ 18')
  expect(rows[8]).toBe('Average1,380≥ 47≥ 90≥ 18')
  expect(screen.getByText(/over the one day that has entries/)).toBeInTheDocument()
})

test('previous and next go to any other day, which says when it is empty', async () => {
  serve()
  open()
  fireEvent.click(await screen.findByRole('link', { name: 'Previous day' }))
  expect(await screen.findByRole('heading', { name: 'Yesterday, Monday 21 December' })).toBeInTheDocument()
  expect(await screen.findByText('Nothing logged on this day.')).toBeInTheDocument()
  expect(screen.getByText(/You have no daily targets/)).toBeInTheDocument()
  expect(screen.queryByText('Stew')).toBeNull()
  fireEvent.click(screen.getByRole('link', { name: 'Go to today' }))
  expect(await screen.findByText('Stew')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('link', { name: 'Next day' }))
  expect(await screen.findByRole('heading', { name: /Tomorrow/ })).toBeInTheDocument()
})

test('an address that is not a day is no page', () => {
  serve()
  open('/log/nonsense')
  expect(screen.getByText('No such page')).toBeInTheDocument()
})

test('an entry typed in by hand', async () => {
  const sent = serve()
  open('/log/2026-12-20')
  fireEvent.click(await screen.findByRole('button', { name: 'Add entry' }))
  type('What', ' Burek ')
  type('Calories (kcal)', '600')
  type('Fat (g)', '30,5')
  click('Save')
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(sent).toEqual([
    {
      method: 'POST',
      url: '/api/log',
      body: { day: '2026-12-20', name: 'Burek', nutrition: { calories: 600, fat: 30.5 } },
    },
  ])
})

test('a recent entry is logged again without typing its numbers', async () => {
  const sent = serve({ recent: [BUREK, STEW] })
  open('/log/2026-12-20')
  await screen.findByText('Nothing logged on this day.')
  click('Add entry')
  expect(await screen.findAllByRole('option')).toHaveLength(2)
  type('What', 'st')
  expect(screen.getAllByRole('option')).toHaveLength(1)
  fireEvent.click(screen.getByRole('option', { name: /^Stew/ }))
  expect(screen.queryByRole('listbox')).toBeNull()
  expect([value('What'), value('Servings'), value('Protein (g)')]).toEqual(['Stew', '1½', '47.2'])

  click('Half a serving more') // other servings, other numbers
  expect(value('Calories (kcal)')).toBe('1040')
  click('Save')
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(sent[0].body).toEqual({
    day: '2026-12-20',
    name: 'Stew',
    recipe_id: 'stew-id',
    servings: 2,
    nutrition: { calories: 1040, protein: 62.9, carbs: 120, fat: 24 },
  })
})

const card = (id: string, title: string, more: Partial<RecipeCard> = {}) =>
  ({ id, title, image_url: null, nutrition: null, mine: true, owner_name: 'Ana', ...more }) as RecipeCard
const meal = (title: string, more: Partial<Meal> = {}): Meal => ({
  id: title,
  day: '2026-12-20',
  label: 'dinner',
  title,
  from_recipe: false,
  recipe: null,
  servings: null,
  leftovers: false,
  ...more,
})
const options = () =>
  screen.getAllByRole('option').map((each) => {
    const image = each.querySelector('img')
    const picture = image ? image.getAttribute('src') : each.querySelector('.plate') && 'plate'
    return [each.textContent, picture]
  })

test('the field suggests at once what is planned, what was logged before and recipes, with photos', async () => {
  const nutrition = { calories: 520, protein: 31.5, carbs: 60, fat: 12, outdated: false }
  const curry = { id: 'curry-id', address: 'curry-k3v9x2', nutrition }
  const sent = serve({
    // The curry says the same as the plan.
    recent: [{ ...STEW, id: 'curry-entry', name: 'Curry', servings: 1, recipe: curry }, STEW, BUREK],
    recipes: [
      card('curry-id', 'Curry', { image_url: '/curry.jpg', nutrition }),
      card('pie-id', 'Pie', { mine: false, owner_name: 'Ben' }),
      card('stew-id', 'Stew', { image_url: '/stew.jpg' }),
    ],
    planned: [
      meal('Curry', { from_recipe: true, recipe: curry, servings: 4 }),
      meal('Eating out', { label: null }),
      meal('Soup', { day: '2026-12-21' }),
    ],
  })
  open('/log/2026-12-20')
  await screen.findByText('Nothing logged on this day.')
  click('Add entry')
  await waitFor(() =>
    expect(options()).toEqual([
      ['Curry Planned for dinner · 520 kcal · 32 g protein', '/curry.jpg'],
      ['Eating out Planned', 'plate'],
      ['Stew Logged before · 780 kcal · 47 g protein', '/stew.jpg'],
      ['Burek Logged before · 600 kcal', 'plate'],
      ['Pie Recipe from Ben', 'plate'],
    ]),
  )
  const field = screen.getByRole('combobox', { name: 'What' })
  expect(field).toHaveFocus()
  // Another day has other plans.
  type('Day', '2026-12-21')
  await waitFor(() => expect(options()[0]).toEqual(['Soup Planned for dinner', 'plate']))
  type('Day', '2026-12-20')
  await waitFor(() => expect(options()[0][0]).toMatch(/^Curry/))

  fireEvent.keyDown(field, { key: 'ArrowDown' })
  expect(field).toHaveAttribute('aria-activedescendant', screen.getAllByRole('option')[0].id)
  fireEvent.keyDown(field, { key: 'Enter' })
  expect([value('What'), value('Servings'), value('Calories (kcal)')]).toEqual(['Curry', '1', '520'])
  click('Save')
  await waitFor(() => expect(sent).toHaveLength(1))
  expect(sent[0].body).toEqual({
    day: '2026-12-20',
    name: 'Curry',
    recipe_id: 'curry-id',
    servings: 1,
    nutrition: { calories: 520, protein: 31.5, carbs: 60, fat: 12 },
  })
})

test('an entry that is changed gets no suggestions', async () => {
  serve({ recent: [STEW, BUREK] })
  open()
  await choose('More for Stew', 'Change Stew')
  type('What', 'Bu')
  expect(screen.queryByRole('option')).toBeNull()
})

test('a picked entry that gets another name is no longer the recipe', async () => {
  const sent = serve({ recent: [STEW] })
  open('/log/2026-12-20')
  await screen.findByText('Nothing logged on this day.')
  click('Add entry')
  fireEvent.click(await screen.findByRole('option', { name: /^Stew/ }))
  type('What', 'Soup')
  expect(screen.queryByLabelText('Servings')).toBeNull()
  click('Save')
  await waitFor(() => expect(sent).toHaveLength(1))
  expect(sent[0].body).toEqual({ day: '2026-12-20', name: 'Soup', nutrition: STEW.nutrition })
})

test('an entry can be corrected, also to another day', async () => {
  const sent = serve()
  const router = open()
  await choose('More for Stew', 'Change Stew')
  type('Servings', '1')
  expect([value('Calories (kcal)'), value('Protein (g)')]).toEqual(['520', '31.5'])
  type('Carbs (g)', '')
  type('Day', '2026-12-21')
  click('Save')
  await waitFor(() => expect(router.state.location.pathname).toBe('/log/2026-12-21'))
  expect(sent).toEqual([
    {
      method: 'PATCH',
      url: '/api/log/stew-entry',
      body: { day: '2026-12-21', name: 'Stew', servings: 1, nutrition: { calories: 520, protein: 31.5, fat: 12 } },
    },
  ])
})

test('problems show in the dialog, and nothing typed is lost', async () => {
  const problem = (loc: string[], kind: string) => ({ loc: ['body', ...loc], type: kind, msg: 'At least one is needed' })
  const refused = Response.json(
    { detail: [problem(['name'], 'string_too_short'), problem(['nutrition'], 'nothing_known')] },
    { status: 422 },
  )
  serve({ answers: [refused, new Response(null, { status: 500 })] })
  open()
  await screen.findByText('Stew')
  click('Add entry')
  click('Save')
  await waitFor(() => expect(screen.getByLabelText('What')).toHaveAccessibleDescription('Fill this in.'))
  expect(screen.getByRole('alert')).toHaveTextContent('At least one is needed.')
  type('What', 'Burek')
  click('Save')
  await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('500'))
  expect(value('What')).toBe('Burek')
})

test('Delete asks first', async () => {
  const sent = serve({ answers: [new Response(null, { status: 500 }), new Response(null, { status: 204 })] })
  open()
  await choose('More for Burek', 'Delete Burek')
  const dialog = within(screen.getByRole('dialog', { name: 'Delete “Burek” from the log?' }))
  expect(sent).toEqual([])
  fireEvent.click(dialog.getByRole('button', { name: 'Delete' }))
  expect(await dialog.findByRole('alert')).toHaveTextContent('500')
  fireEvent.click(dialog.getByRole('button', { name: 'Delete' }))
  await waitFor(() => expect(sent).toHaveLength(2))
  expect(sent[1]).toEqual({ method: 'DELETE', url: '/api/log/burek-entry' })
})

test('a session that has ended goes back to signing in; another error is shown', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => new Response(null, { status: 401 })))
  const onSignedOut = vi.fn()
  open('/log', onSignedOut)
  await waitFor(() => expect(onSignedOut).toHaveBeenCalled())

  vi.stubGlobal('fetch', vi.fn(async () => new Response(null, { status: 500 })))
  open('/log/2026-12-01')
  expect(await screen.findByRole('alert')).toHaveTextContent('500')
})
