import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import App from './App'
import type { Meal, RecipeCard, User } from './api'
import { addDays } from './days'

const TODAY = '2026-12-22'
const maja: User = { id: 'maja', email: 'maja@example.com', name: 'Maja Perić', picture_url: null }
const NUTRITION = { calories: 520, protein: 32, carbs: 60, fat: 12, outdated: false }
const NONE = { calories: null, protein: null, carbs: null, fat: null }

const STEW = {
  id: 'stew-id',
  address: 'stew-k3v9x2',
  title: 'Stew',
  description: '',
  servings: 2,
  prep_minutes: 10,
  cook_minutes: 20,
  prep_time: '10 min',
  cook_time: '20 min',
  total_time: '30 min',
  image_url: '/api/photos/stew.webp',
  nutrition: NUTRITION,
  mine: true,
  owner_name: 'Maja Perić',
} as RecipeCard

const meal = (id: string, label: Meal['label'], title: string, recipe = false) => ({
  id,
  label,
  title,
  recipe: recipe ? STEW : null,
  leftovers: false,
  servings: recipe ? 2 : null,
})

type Data = { recipes?: RecipeCard[]; today?: object[]; items?: object[]; targets?: object; total?: object }

function serve({ recipes = [STEW], today = [], items = [], targets = NONE, total = NONE }: Data = {}) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => {
      if (url === '/api/me') return Response.json(maja)
      if (url === '/api/recipes') return Response.json(recipes)
      if (url === '/api/invitations') return Response.json([])
      if (url.startsWith('/api/plan')) {
        const days = Array.from({ length: 7 }, (_, n) => ({ day: addDays(TODAY, n), meals: n === 0 ? today : [] }))
        return Response.json({ days })
      }
      if (url.startsWith('/api/groceries')) return Response.json({ items })
      if (url.startsWith('/api/log'))
        return Response.json({ day: TODAY, entries: [], total: { nutrition: total, incomplete: [] }, targets, week: [] })
      return new Response(null, { status: 404 })
    }),
  )
}

const at = (hour: number) => vi.setSystemTime(new Date(2026, 11, 22, hour, 0))
const todays = async () => within(await screen.findByRole('region', { name: 'Today' }))

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] })
  at(13)
  localStorage.clear()
  window.history.replaceState(null, '', '/')
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

test('shows the meal that comes next and leads to its recipe', async () => {
  serve({ today: [meal('a', 'breakfast', 'porridge'), meal('b', 'dinner', 'Stew', true)] })
  render(<App />)
  const today = await todays()
  expect(today.getByRole('heading', { level: 1, name: 'Stew' })).toBeInTheDocument()
  expect(today.getByText('Dinner today, Tuesday 22 December')).toBeInTheDocument()
  expect(today.getByText('32 g protein per serving')).toBeInTheDocument()
  expect(within(today.getByRole('list', { name: 'Also today' })).getByText('porridge')).toBeInTheDocument()
  expect(today.getByRole('link', { name: 'Open the recipe' })).toHaveAttribute('href', '/recipes/stew-k3v9x2')
})

test('in the morning, breakfast comes first', async () => {
  at(8)
  serve({ today: [meal('a', 'breakfast', 'porridge'), meal('b', 'dinner', 'Stew', true)] })
  render(<App />)
  expect((await todays()).getByRole('heading', { level: 1, name: 'porridge' })).toBeInTheDocument()
})

test('an empty day can be planned right there', async () => {
  serve()
  render(<App />)
  fireEvent.click((await todays()).getByRole('button', { name: 'Plan a meal' }))
  expect(within(screen.getByRole('dialog', { name: 'Add a meal' })).getByLabelText('Day')).toHaveValue(TODAY)
})

test('shows what is to buy, and what was eaten only against targets that are set', async () => {
  const item = (name: string, to_buy: boolean) => ({
    id: name,
    name,
    to_buy,
    amounts: to_buy ? [{ amount: 2, unit: 'piece' }] : [],
    note: null,
    section: 'other',
    version: 1,
    bought: null,
    updated_on: TODAY,
  })
  serve({
    items: [item('leek', true), item('rice', false)],
    targets: { ...NONE, protein: 150 },
    total: { ...NONE, protein: 55 },
  })
  render(<App />)
  const list = within(await screen.findByRole('region', { name: '1 thing to buy' }))
  expect(list.getByText('leek')).toBeInTheDocument()
  expect(list.queryByText('rice')).not.toBeInTheDocument()
  const eaten = await screen.findByRole('region', { name: 'Eaten today' })
  expect(eaten).toHaveTextContent('Protein55 of 150 g')
  expect(eaten).not.toHaveTextContent('Calories')
})

test('the next meal can be changed right there', async () => {
  serve({ today: [meal('b', 'dinner', 'Stew', true)] })
  render(<App />)
  fireEvent.click((await todays()).getByRole('button', { name: 'Change' }))
  expect(within(screen.getByRole('dialog', { name: 'Change meal' })).getByLabelText('What')).toHaveValue('Stew')
})

test('someone without recipes reads how to begin', async () => {
  serve({ recipes: [] })
  render(<App />)
  expect(await screen.findByRole('heading', { name: 'Connect Claude' })).toBeInTheDocument()
  await waitFor(() => expect(screen.queryByRole('region', { name: 'Eaten today' })).not.toBeInTheDocument())
})
