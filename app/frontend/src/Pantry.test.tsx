import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import App from './App'
import type { PantryChanges, PantryItem, User } from './api'

const ben: User = { id: 'ben', email: 'ben@example.com', name: 'Ben', picture_url: null }

const daysAgo = (days: number) => new Date(Date.now() - days * 86_400_000).toISOString()

const item = (name: string, place: PantryItem['place'], more: Partial<PantryItem> = {}): PantryItem => ({
  name,
  place,
  state: 'in stock',
  note: '',
  changed_at: daysAgo(0),
  ...more,
})

const FULL = [
  item('egg', 'fridge', { note: '6 left', changed_at: daysAgo(5) }),
  item('olive oil', 'cupboard', { state: 'low', changed_at: daysAgo(1) }),
  item('pea', 'freezer', { changed_at: daysAgo(21) }),
  item('rice', 'cupboard', { state: 'out' }),
]

/** The backend's pantry, as far as the page can tell. `status` makes every change fail with it. */
function fakeApi(start: PantryItem[]) {
  const api = { items: start, changes: [] as PantryChanges[], status: 200, hold: Promise.resolve() }
  const sorted = () => ({ items: [...api.items].sort((a, b) => a.name.localeCompare(b.name)) })
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    if (url === '/api/me') return Response.json(ben)
    if (url === '/api/pantry/suggestions') return Response.json(['egg', 'leek'])
    if (url === '/api/pantry' && !init) return Response.json(sorted())
    if (!url.startsWith('/api/pantry')) return new Response(null, { status: 404 })
    await api.hold
    if (api.status === 422) return Response.json({ detail: 'A pantry can have at most 300 items.' }, { status: 422 })
    if (api.status !== 200) return new Response(null, { status: api.status })
    const body = JSON.parse(init!.body as string)
    if (url === '/api/pantry/restore') {
      api.items = [...api.items, body]
      return Response.json(sorted())
    }
    api.changes.push(body)
    const { set = [], remove = [] } = body as PantryChanges
    const removed = api.items.filter((each) => remove.includes(each.name))
    const not_found = remove.filter((name) => !api.items.some((each) => each.name === name))
    api.items = api.items.filter((each) => !remove.includes(each.name))
    for (const change of set) {
      const there = api.items.find((each) => each.name === change.name)
      if (there) api.items = api.items.map((each) => (each === there ? { ...each, ...change } : each))
      else if (change.place) api.items = [...api.items, item(change.name, change.place, change)]
      else not_found.push(change.name)
    }
    return Response.json({ ...sorted(), removed, not_found })
  })
  vi.stubGlobal('fetch', fetchMock)
  return api
}

async function open(start: PantryItem[] = FULL) {
  const api = fakeApi(start)
  render(<App />)
  await screen.findByLabelText('Add an item')
  return api
}

const names = (place: string) =>
  within(screen.getByRole('region', { name: place }))
    .getAllByRole('listitem')
    .map((row) => row.querySelector('strong')!.textContent)
const row = (name: string) => within(screen.getByText(name, { selector: 'strong' }).closest('li')!)
const pressed = (name: string) => row(name).getByRole('button', { pressed: true }).textContent
const add = (name: string) => {
  fireEvent.change(screen.getByLabelText('Add an item'), { target: { value: name } })
  fireEvent.click(screen.getByRole('button', { name: 'Add' }))
}

beforeEach(() => window.history.replaceState(null, '', '/pantry'))
afterEach(() => vi.unstubAllGlobals())

test('the header leads to the pantry, which is grouped by place', async () => {
  await open()
  expect(screen.getByRole('link', { name: 'Pantry' })).toHaveAttribute('aria-current', 'page')
  expect(names('Fridge')).toEqual(['egg'])
  expect(names('Freezer')).toEqual(['pea'])
  expect(names('Cupboard')).toEqual(['olive oil', 'rice'])
  expect(row('egg').getByText('· 6 left', { exact: false })).toBeInTheDocument()
  expect(row('egg').getByText('Updated 5 days ago')).toBeInTheDocument()
  expect(row('olive oil').getByText('Updated yesterday')).toBeInTheDocument()
  expect(row('pea').getByText('Updated 3 weeks ago')).toBeInTheDocument()
  expect(row('rice').getByText('Updated today')).toBeInTheDocument()
  expect([pressed('egg'), pressed('olive oil'), pressed('rice')]).toEqual(['In stock', 'Low', 'Out'])
})

test('an empty pantry says how to fill it, and takes a first item', async () => {
  const api = await open([])
  expect(screen.getByRole('heading', { name: 'Nothing here yet' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Add' })).toBeDisabled()

  fireEvent.change(screen.getByLabelText('Place'), { target: { value: 'freezer' } })
  add('  Green  PEA ')
  await waitFor(() => expect(names('Freezer')).toEqual(['green pea']))
  expect(api.changes).toEqual([{ set: [{ name: 'green pea', place: 'freezer', state: 'in stock' }] }])
  // Ready for the next one, for the same place.
  await waitFor(() => expect(screen.getByLabelText('Add an item')).toHaveValue(''))
  expect(screen.getByLabelText('Place')).toHaveValue('freezer')
})

test('adding something that is there keeps its place and marks it as in stock', async () => {
  const api = await open()
  fireEvent.change(screen.getByLabelText('Add an item'), { target: { value: 'Rice' } })
  expect(screen.getByText(/Already in the pantry \(out, cupboard\)/)).toBeInTheDocument()
  expect(screen.getByLabelText('Place')).toHaveValue('cupboard')
  fireEvent.click(screen.getByRole('button', { name: 'Add' }))
  await waitFor(() => expect(pressed('rice')).toBe('In stock'))
  expect(api.changes).toEqual([{ set: [{ name: 'rice', place: 'cupboard', state: 'in stock' }] }])
})

test('a state changes with one tap, at once, and quick taps all count', async () => {
  const api = await open()
  let answer = () => {}
  api.hold = new Promise((resolve) => (answer = resolve))
  fireEvent.click(row('egg').getByRole('button', { name: 'Low' }))
  fireEvent.click(row('pea').getByRole('button', { name: 'Out' }))
  fireEvent.click(row('egg').getByRole('button', { name: 'Out' }))
  expect([pressed('egg'), pressed('pea')]).toEqual(['Out', 'Out'])
  expect(row('egg').getByText('Updated today')).toBeInTheDocument()

  answer()
  await waitFor(() => expect(api.changes).toHaveLength(3))
  expect(api.changes.map((each) => each.set)).toEqual([
    [{ name: 'egg', state: 'low' }],
    [{ name: 'pea', state: 'out' }],
    [{ name: 'egg', state: 'out' }],
  ])
  await waitFor(() => expect([pressed('egg'), pressed('pea')]).toEqual(['Out', 'Out']))
})

test('finds an item by name and can show only what is low or out', async () => {
  await open()
  fireEvent.click(screen.getByRole('button', { name: 'Low or out (2)' }))
  expect(names('Cupboard')).toEqual(['olive oil', 'rice'])
  expect(screen.queryByRole('region', { name: 'Fridge' })).not.toBeInTheDocument()

  fireEvent.change(screen.getByLabelText('Find an item'), { target: { value: 'OIL' } })
  expect(names('Cupboard')).toEqual(['olive oil'])
  fireEvent.change(screen.getByLabelText('Find an item'), { target: { value: 'egg' } })
  expect(screen.getByText('No item with this name.')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'All (4)' }))
  expect(names('Fridge')).toEqual(['egg'])
})

test('editing sends only what changed', async () => {
  const api = await open()
  fireEvent.click(screen.getByRole('button', { name: 'Edit egg' }))
  fireEvent.change(row('egg').getByLabelText('Note'), { target: { value: ' 2 left ' } })
  fireEvent.click(row('egg').getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(api.changes).toEqual([{ set: [{ name: 'egg', note: '2 left' }] }]))

  fireEvent.click(screen.getByRole('button', { name: 'Edit egg' }))
  fireEvent.change(row('egg').getByLabelText('Place'), { target: { value: 'cupboard' } })
  fireEvent.click(row('egg').getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(names('Cupboard')).toContain('egg'))
  expect(api.changes[1]).toEqual({ set: [{ name: 'egg', place: 'cupboard' }] })

  fireEvent.click(screen.getByRole('button', { name: 'Edit egg' }))
  fireEvent.click(row('egg').getByRole('button', { name: 'Save' }))
  expect(row('egg').queryByLabelText('Note')).not.toBeInTheDocument()
  expect(api.changes).toHaveLength(2)
})

test('removing an item can be undone, with its age', async () => {
  const api = await open()
  fireEvent.click(screen.getByRole('button', { name: 'Edit egg' }))
  fireEvent.click(row('egg').getByRole('button', { name: 'Remove' }))
  expect(screen.queryByText('egg', { selector: 'strong' })).not.toBeInTheDocument()

  fireEvent.click(await screen.findByRole('button', { name: 'Undo' }))
  await waitFor(() => expect(names('Fridge')).toEqual(['egg']))
  expect(api.items).toContainEqual(FULL[0])
  expect(screen.queryByRole('button', { name: 'Undo' })).not.toBeInTheDocument()
})

test('a change that fails is taken back and says why', async () => {
  const api = await open()
  api.status = 500
  fireEvent.click(row('egg').getByRole('button', { name: 'Low' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Something went wrong')
  expect(pressed('egg')).toBe('In stock')

  api.status = 422
  add('leek')
  await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('at most 300 items'))
  expect(screen.getByLabelText('Add an item')).toHaveValue('leek')

  // Someone else removed it in the meantime.
  api.status = 200
  api.items = api.items.filter((each) => each.name !== 'egg')
  fireEvent.click(row('egg').getByRole('button', { name: 'Low' }))
  await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('“egg” is no longer in the pantry.'))
  expect(screen.queryByText('egg', { selector: 'strong' })).not.toBeInTheDocument()
})

test("coming back to the page shows the others' changes", async () => {
  const api = await open()
  api.items = [item('leek', 'fridge')]
  fireEvent(document, new Event('visibilitychange'))
  await waitFor(() => expect(names('Fridge')).toEqual(['leek']))
})

test('when the session has ended, the page asks to sign in', async () => {
  const api = await open()
  api.status = 401
  fireEvent.click(row('egg').getByRole('button', { name: 'Low' }))
  expect(await screen.findByRole('link', { name: /Sign in/ })).toBeInTheDocument()
})
