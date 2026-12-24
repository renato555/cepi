import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import App from './App'
import type { Grocery, Need, RecipeDetail, SuggestedItem, Tick, UsualItem, User } from './api'

const ben: User = { id: 'ben', email: 'ben@example.com', name: 'Ben', picture_url: null, language: 'en' }

const item = (name: string, more: Partial<Grocery> = {}): Grocery => ({
  id: `id-${name.replaceAll(' ', '-')}`,
  name,
  amounts: [],
  note: '',
  section: 'other',
  section_known: true,
  to_buy: true,
  bought: null,
  version: 1,
  ...more,
})

const FULL = [
  item('leek', { section: 'produce', amounts: [{ amount: 3, unit: 'piece' }] }),
  item('tomato', {
    section: 'produce',
    amounts: [
      { amount: 200, unit: 'g' },
      { amount: 1, unit: 'piece' },
    ],
    note: 'ripe ones',
  }),
  item('milk', { section: 'dairy and eggs', to_buy: false, bought: [{ amount: 2, unit: 'l' }] }),
  item('dish soap', { section: 'household' }),
]

const need = (name: string, more: Partial<Need> = {}): Need => ({
  name,
  amounts: [{ amount: 100, unit: 'g' }],
  optional: false,
  left_out: false,
  ...more,
})

const NEEDS = [need('leek'), need('rice', { left_out: true }), need('parsley', { optional: true })]

/** The backend's groceries, as far as the page can tell. */
function fakeApi(start: Grocery[]) {
  const api = {
    items: start,
    usual: [] as UsualItem[],
    /** Every request but the plain reads, as [method and path, body]. */
    sent: [] as [string, unknown][],
    offline: false,
    /** What every change and every tick is answered with, when it isn't 200. */
    status: 200,
    recipe: null as RecipeDetail | null,
    known: [{ name: 'leek', unit: 'piece' }, { name: 'oat', unit: 'g' }] as SuggestedItem[],
  }
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      if (api.offline) throw new TypeError('Failed to fetch')
      const [path, query] = url.split('?')
      const method = init?.method ?? 'GET'
      const body = init?.body ? JSON.parse(init.body as string) : undefined
      const list = () => Response.json({ items: api.items, usual: api.usual })
      if (path === '/api/me') return Response.json(ben)
      if (path.startsWith('/api/recipes/') && api.recipe) return Response.json(api.recipe)
      if (!path.startsWith('/api/groceries')) return new Response(null, { status: 404 })
      const rest = path.slice('/api/groceries'.length)
      if (method === 'GET') {
        if (rest === '') return list()
        if (rest === '/suggestions') return Response.json(api.known)
        api.sent.push([`GET ${rest}?${query}`, undefined])
        return Response.json(NEEDS)
      }
      api.sent.push([`${method} ${rest}`, body])
      if (api.status === 422) return Response.json({ detail: { code: 'too_many_items', values: { max: 300 } } }, { status: 422 })
      if (api.status !== 200) return new Response(null, { status: api.status })
      if (rest === '/ticks') {
        for (const tick of body.ticks as Tick[])
          api.items = api.items.map((each) =>
            each.id === tick.id && each.version === tick.version && tick.ticked === each.to_buy
              ? {
                  ...each,
                  to_buy: !tick.ticked,
                  amounts: tick.ticked ? [] : (each.bought ?? []),
                  bought: tick.ticked ? each.amounts : null,
                }
              : each,
          )
        return list()
      }
      if (rest.startsWith('/removed/')) api.items = start
      if (rest !== '') return list()
      const removed = api.items.filter((each) => body.remove?.includes(each.name))
      api.items = api.items.filter((each) => !removed.includes(each))
      const not_found: string[] = []
      const put = (name: string, how: Partial<Grocery>) => {
        const there = api.items.find((each) => each.name === name) ?? item(name, { section_known: name !== 'candle' })
        api.items = [...api.items.filter((each) => each !== there), { ...there, bought: null, ...how }]
      }
      for (const { name, amount, unit } of body.to_buy ?? [])
        put(name, { to_buy: true, amounts: amount ? [{ amount, unit }] : [] })
      for (const { name, seen: _, ...change } of body.change ?? []) {
        if (![...api.items, ...api.usual].some((each) => each.name === name)) not_found.push(name)
        if (change.section) {
          change.section_known = true
          api.usual = api.usual.map((each) =>
            each.name === name ? { name, section: change.section, section_known: true } : each,
          )
        }
        api.items = api.items.map((each) => (each.name === name ? { ...each, ...change } : each))
      }
      const { usual = [], not_usual = [] } = body as { usual?: string[]; not_usual?: string[] }
      api.usual = [
        ...api.usual.filter(({ name }) => !not_usual.includes(name)),
        ...usual.map((name) => ({ name, section: 'other' as const, section_known: name !== 'candle' })),
      ]
      return Response.json({ items: api.items, usual: api.usual, removed: removed.map(({ id, name }) => ({ id, name })), not_found })
    }),
  )
  return api
}

async function open(start: Grocery[] = FULL, prepare: (api: ReturnType<typeof fakeApi>) => void = () => {}) {
  const api = fakeApi(start)
  prepare(api)
  render(<App />)
  await screen.findByLabelText('Add an item')
  return api
}

const names = (section: string | RegExp) =>
  within(screen.getByRole('region', { name: section }))
    .getAllByRole('listitem')
    .map((row) => row.querySelector('strong')!.textContent)
const box = (name: string) => within(rowOf(name)).getByRole('checkbox')
const rowOf = (name: string) => screen.getByText(name, { selector: 'li strong' }).closest('li')!
const type = (label: string, value: string, where: { getByLabelText: typeof screen.getByLabelText } = screen) =>
  fireEvent.change(where.getByLabelText(label), { target: { value } })
const press = (name: string) => fireEvent.click(screen.getByRole('button', { name }))
const edit = (name: string) => {
  press(`Edit ${name}`)
  return within(screen.getByRole('form', { name: `Edit ${name}` }))
}
const goOnline = () => act(() => void window.dispatchEvent(new Event('online')))

beforeEach(() => {
  localStorage.clear()
  window.history.replaceState(null, '', '/groceries')
})
afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

test('what is to buy is grouped by shop section, and what is ticked off is out of the way', async () => {
  await open()
  expect(screen.getByRole('link', { name: 'Groceries' })).toHaveAttribute('aria-current', 'page')
  expect(names('Fruit and vegetables')).toEqual(['leek', 'tomato'])
  expect(names('Household')).toEqual(['dish soap'])
  expect(names('Done')).toEqual(['milk'])
  expect(screen.queryByRole('region', { name: 'Dairy and eggs' })).not.toBeInTheDocument()
  expect(rowOf('leek')).toHaveTextContent('leek 3 pieces')
  expect(rowOf('tomato')).toHaveTextContent('tomato 200 g + 1 piece')
  expect(within(rowOf('tomato')).getByText('ripe ones')).toBeInTheDocument()
  expect(rowOf('milk')).toHaveTextContent('milk 2 l')
  expect(screen.getByRole('button', { name: 'To buy (3)' })).toHaveAttribute('aria-pressed', 'true')
})

test('what is usual has its own part, says what is to buy already, and puts the rest there', async () => {
  window.history.replaceState(null, '', '/groceries?usual')
  const api = await open(FULL, (api) => {
    api.usual = [
      { name: 'leek', section: 'produce', section_known: true },
      { name: 'coffee', section: 'drinks', section_known: true },
      { name: 'milk', section: 'dairy and eggs', section_known: true },
    ]
  })
  expect(screen.getByRole('button', { name: 'Usual (3)' })).toHaveAttribute('aria-pressed', 'true')
  expect(rowOf('leek')).toHaveTextContent(/^leekto buy$/)
  expect(rowOf('milk')).toHaveTextContent(/^milkAdd$/) // ticked off
  expect(rowOf('coffee')).toHaveTextContent(/^coffeeAdd$/)
  expect(screen.queryByRole('checkbox')).not.toBeInTheDocument()

  press('Add coffee to buy')
  expect(await screen.findByText('“coffee” is to buy now.')).toBeInTheDocument()
  expect(rowOf('coffee')).toHaveTextContent(/^coffeeto buy$/)
  press('Undo')
  await waitFor(() => expect(rowOf('coffee')).toHaveTextContent(/^coffeeAdd$/))
  expect(api.sent.map(([, body]) => body)).toEqual([
    { to_buy: [{ name: 'coffee' }] },
    { remove: ['coffee'] },
  ])
})

test('something usual is added by its name, and taken off with undo', async () => {
  const api = await open()
  press('Usual (0)')
  expect(window.location.search).toBe('?usual=')
  expect(screen.getByRole('heading', { name: 'Nothing usual yet' })).toBeInTheDocument()
  expect(screen.queryByLabelText('Amount')).not.toBeInTheDocument()
  type('Add an item', ' Leek')
  press('Add')
  await waitFor(() => expect(names('Other')).toEqual(['leek']))

  // What is usual already isn't suggested.
  fireEvent.focus(screen.getByLabelText('Add an item'))
  expect(screen.getAllByRole('option').map((option) => option.textContent)).toEqual(['oat'])
  type('Add an item', 'leek')
  expect(screen.getByText('It is usual already.')).toBeInTheDocument()

  press('Take leek off usual')
  expect(await screen.findByText("“leek” isn't usual any more.")).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Usual (0)' })).toBeInTheDocument()
  press('Undo')
  await waitFor(() => expect(names('Other')).toEqual(['leek']))
  expect(api.sent.map(([, body]) => body)).toEqual([{ usual: ['leek'] }, { not_usual: ['leek'] }, { usual: ['leek'] }])
})

test('an item is made usual where it is edited, and stays so when it is bought', async () => {
  const api = await open()
  const box = (form: ReturnType<typeof edit>) => form.getByRole('checkbox', { name: /^Usual/ })
  let form = edit('leek')
  expect(box(form)).not.toBeChecked()
  fireEvent.click(box(form))
  fireEvent.click(form.getByRole('button', { name: 'Save' }))
  await screen.findByRole('button', { name: 'Usual (1)' })

  form = edit('leek')
  expect(box(form)).toBeChecked()
  fireEvent.click(box(form))
  type('Note', 'thin', form)
  fireEvent.click(form.getByRole('button', { name: 'Save' }))
  await screen.findByRole('button', { name: 'Usual (0)' })
  expect(api.sent.map(([, body]) => body)).toEqual([
    { usual: ['leek'] },
    { change: [{ name: 'leek', note: 'thin' }], not_usual: ['leek'] },
  ])

  // Also without a connection.
  api.usual = [{ name: 'leek', section: 'produce', section_known: true }]
  goOnline()
  await screen.findByRole('button', { name: 'Usual (1)' })
  api.offline = true
  fireEvent.click(within(rowOf('leek')).getByRole('checkbox'))
  await screen.findByText(/No connection/)
  press('Usual (1)')
  expect(rowOf('leek')).toHaveTextContent(/^leekAdd$/)
})

test('an empty page says how to fill it, and takes an item with an amount', async () => {
  const api = await open([])
  expect(screen.getByRole('heading', { name: 'Nothing to buy' })).toBeInTheDocument()
  type('Add an item', '  Dish  SOAP ')
  type('Amount', 'two')
  expect(screen.getByRole('button', { name: 'Add' })).toBeDisabled()
  expect(screen.getByText(/Write a number/)).toBeInTheDocument()
  type('Amount', '1 1/2')
  type('Unit', 'can')
  press('Add')
  await waitFor(() => expect(names('Other')).toEqual(['dish soap']))
  expect(api.sent).toEqual([['PATCH ', { to_buy: [{ name: 'dish soap', amount: 1.5, unit: 'can' }] }]])
  await waitFor(() => expect(screen.getByLabelText('Add an item')).toHaveValue(''))
})

test('typing something that is there says so', async () => {
  await open()
  type('Add an item', 'Leek')
  expect(screen.getByText(/It is to buy already \(3 pieces\)/)).toBeInTheDocument()
  type('Add an item', 'milk') // ticked off
  expect(screen.queryByText(/It is to buy/)).not.toBeInTheDocument()
})

test('a change that fails says why and keeps what was typed', async () => {
  const api = await open()
  api.status = 422
  type('Add an item', 'oat')
  press('Add')
  expect(await screen.findByRole('alert')).toHaveTextContent('The groceries can have at most 300 items.')
  expect(screen.getByLabelText('Add an item')).toHaveValue('oat')
})

test('for an item CEPI does not know it asks where the shop has it', async () => {
  const api = await open()
  const question = () => screen.queryByRole('group', { name: 'Where is “candle” in the shop?' })
  type('Add an item', 'oat')
  press('Add')
  await waitFor(() => expect(names('Other')).toEqual(['oat']))
  expect(screen.queryByText(/in the shop\?/)).not.toBeInTheDocument()

  type('Add an item', 'candle')
  press('Add')
  await waitFor(() => expect(question()).toBeInTheDocument())
  press('Not now')
  expect(question()).not.toBeInTheDocument()

  press('Usual (0)')
  type('Add an item', 'candle')
  press('Add')
  await waitFor(() => expect(question()).toBeInTheDocument())
  press('Household')
  await waitFor(() => expect(names('Household')).toEqual(['candle']))
  expect(question()).not.toBeInTheDocument()
  expect(api.sent.at(-1)).toEqual(['PATCH ', { change: [{ name: 'candle', section: 'household' }] }])
})

test('something usual moves to another section with a tap', async () => {
  window.history.replaceState(null, '', '/groceries?usual')
  const api = await open(FULL, (api) => {
    api.usual = [{ name: 'coffee', section: 'drinks', section_known: true }]
  })
  press('Edit coffee')
  expect(screen.getByRole('button', { name: 'Drinks' })).toHaveAttribute('aria-pressed', 'true')
  press('Snacks')
  await waitFor(() => expect(names('Snacks and sweets')).toEqual(['coffee']))
  expect(screen.queryByRole('group', { name: 'Shop section' })).not.toBeInTheDocument()
  expect(api.sent).toEqual([['PATCH ', { change: [{ name: 'coffee', section: 'snacks and sweets' }] }]])
})

test('editing sends only what was changed, with the amounts the form started with', async () => {
  const api = await open()
  let form = edit('tomato')
  type('Note', 'the small ones', form)
  expect(form.getByRole('button', { name: 'Fruit & veg' })).toHaveAttribute('aria-pressed', 'true')
  fireEvent.click(form.getByRole('button', { name: 'Tins & jars' }))
  fireEvent.click(form.getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(names('Tins and jars')).toEqual(['tomato']))
  expect(api.sent).toEqual([
    ['PATCH ', { change: [{ name: 'tomato', note: 'the small ones', section: 'tins and jars' }] }],
  ])

  form = edit('leek')
  type('Amount', '4', form)
  fireEvent.click(form.getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(rowOf('leek')).toHaveTextContent('4 pieces'))
  expect(api.sent[1][1]).toEqual({
    change: [{ name: 'leek', amounts: [{ amount: 4, unit: 'piece' }], seen: [{ amount: 3, unit: 'piece' }] }],
  })
})

test('a form that changes nothing sends nothing', async () => {
  const api = await open()
  fireEvent.click(edit('tomato').getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(screen.queryByRole('form', { name: 'Edit tomato' })).not.toBeInTheDocument())
  expect(api.sent).toEqual([])
})

test('changing what someone else removed says that it is gone', async () => {
  const api = await open()
  const form = edit('leek')
  type('Note', 'big', form)
  api.items = api.items.filter(({ name }) => name !== 'leek')
  fireEvent.click(form.getByRole('button', { name: 'Save' }))
  expect(await screen.findByRole('alert')).toHaveTextContent("“leek” isn't there any more.")
})

test('a removed item can be brought back', async () => {
  const api = await open()
  fireEvent.click(edit('leek').getByRole('button', { name: 'Remove' }))
  expect(await screen.findByText('Removed “leek”.')).toBeInTheDocument()
  expect(names('Fruit and vegetables')).toEqual(['tomato'])
  press('Undo')
  await waitFor(() => expect(names('Fruit and vegetables')).toEqual(['leek', 'tomato']))
  expect(api.sent.map(([what]) => what)).toEqual(['PATCH ', 'POST /removed/id-leek/restore'])
})

test('a tick moves an item at once and is sent with the version it was made for', async () => {
  const api = await open()
  fireEvent.click(box('leek'))
  expect(names('Done')).toEqual(['leek', 'milk'])
  await waitFor(() => expect(api.items[0].to_buy).toBe(false))
  expect(api.sent).toEqual([['POST /ticks', { ticks: [{ id: 'id-leek', version: 1, ticked: true }] }]])
  await waitFor(() => expect(localStorage).toHaveLength(0))
  expect(screen.getByRole('button', { name: 'To buy (2)' })).toBeInTheDocument()

  // Unticked, it is to buy as it was.
  fireEvent.click(box('leek'))
  expect(names('Fruit and vegetables')).toEqual(['leek', 'tomato'])
  expect(rowOf('leek')).toHaveTextContent('leek 3 pieces')
  await waitFor(() => expect(api.items[0]).toMatchObject({ to_buy: true, amounts: [{ amount: 3, unit: 'piece' }] }))
  expect(rowOf('leek')).toHaveTextContent('leek 3 pieces')
})

test('without a connection ticks show, survive closing the page, and are sent later from any page', async () => {
  const api = await open()
  api.offline = true
  fireEvent.click(box('leek'))
  fireEvent.click(box('tomato'))
  fireEvent.click(box('tomato'))
  expect(await screen.findByText(/You can go on ticking/)).toBeInTheDocument()
  expect(names('Done')).toEqual(['leek', 'milk'])
  expect(api.items[0].to_buy).toBe(true)

  // Leaving the page and coming back keeps it.
  fireEvent.click(screen.getByRole('link', { name: 'Recipes' }))
  await waitFor(() => expect(window.location.pathname).toBe('/recipes'))
  fireEvent.click(screen.getByRole('link', { name: 'Groceries' }))
  expect(await screen.findByText('leek', { selector: 'li strong' })).toBeInTheDocument()
  expect(names('Done')).toEqual(['leek', 'milk'])

  cleanup()
  api.offline = false
  window.history.replaceState(null, '', '/recipes')
  render(<App />)
  await waitFor(() => expect(api.items[0].to_buy).toBe(false))
  expect(api.items[1].to_buy).toBe(true)
  await waitFor(() => expect(localStorage).toHaveLength(0))
})

test('ticks are sent when the connection comes back', async () => {
  const api = await open()
  api.offline = true
  fireEvent.click(box('leek'))
  await screen.findByText(/You can go on ticking/)
  api.offline = false
  goOnline()
  await waitFor(() => expect(api.items[0].to_buy).toBe(false))
  await waitFor(() => expect(screen.queryByText(/You can go on ticking/)).not.toBeInTheDocument())
})

test('a server that is down keeps the ticks, one that refuses them drops them', async () => {
  const api = await open()
  api.status = 502
  fireEvent.click(box('leek'))
  await screen.findByText(/You can go on ticking/)
  expect(localStorage).toHaveLength(1)
  api.status = 422
  goOnline()
  expect(await screen.findByRole('alert')).toHaveTextContent('at most 300 items')
  expect(localStorage).toHaveLength(0)
  expect(names('Fruit and vegetables')).toEqual(['leek', 'tomato'])
})

test('a waiting tick does not hide that more is needed since', async () => {
  const api = await open()
  api.offline = true
  fireEvent.click(box('leek'))
  await screen.findByText(/You can go on ticking/)
  api.items = api.items.map((each) => (each.name === 'leek' ? { ...each, version: 2 } : each))
  api.offline = false
  goOnline()
  await waitFor(() => expect(names('Fruit and vegetables')).toEqual(['leek', 'tomato']))
  expect(localStorage).toHaveLength(0)
})

test("someone else's waiting ticks are not sent", async () => {
  localStorage.setItem('cepi-ticks-ana', JSON.stringify({ 'id-leek': { version: 1, ticked: true } }))
  const api = await open()
  goOnline()
  await waitFor(() => expect(names('Fruit and vegetables')).toEqual(['leek', 'tomato']))
  expect(api.sent).toEqual([])
})

test('the page picks up what the others changed', async () => {
  const api = await open()
  api.items = [...api.items, item('oat')]
  act(() => void document.dispatchEvent(new Event('visibilitychange')))
  await waitFor(() => expect(names('Other')).toEqual(['oat']))
})

test("a recipe's page adds its ingredients for the chosen servings", async () => {
  window.history.replaceState(null, '', '/recipes/leek-soup-abc')
  const api = fakeApi([])
  api.recipe = {
    id: 'r1',
    address: 'leek-soup-abc',
    mine: true,
    photo_generation: null,
    title: 'Leek soup',
    description: '',
    servings: 2,
    ingredients: [],
    instructions: ['Cook.'],
    notes: [],
    tags: [],
    nutrition: null,
  } as unknown as RecipeDetail
  render(<App />)
  fireEvent.click(await screen.findByRole('button', { name: 'Add to groceries' }))
  const dialog = within(await screen.findByRole('dialog'))
  expect(await dialog.findByRole('checkbox', { name: /leek/ })).toBeChecked()
  const last = within(dialog.getByRole('group', { name: 'You had these last time' }))
  expect(last.getByRole('checkbox', { name: /rice/ })).not.toBeChecked()
  fireEvent.click(dialog.getByRole('button', { name: 'One serving more' }))
  const add = dialog.getByRole('button', { name: 'Add to groceries' })
  expect(add).toBeDisabled()
  await waitFor(() => expect(add).toBeEnabled())
  fireEvent.click(dialog.getByRole('checkbox', { name: /parsley/ }))
  fireEvent.click(add)
  expect(await screen.findByRole('link', { name: 'See the groceries' })).toHaveAttribute('href', '/groceries')
  expect(api.sent.at(-1)).toEqual([
    'POST /recipes/r1',
    {
      servings: 3,
      take: [
        { name: 'leek', optional: false },
        { name: 'parsley', optional: true },
      ],
      leave: [{ name: 'rice', optional: false }],
    },
  ])
})

const suggested = () => {
  const list = screen.queryByRole('listbox', { name: 'Suggestions' })
  return list ? within(list).getAllByRole('option').map((each) => each.textContent) : []
}

test('the field suggests at once what is missing, what is used most first', async () => {
  await open(FULL, (api) => {
    api.known = ['salt', 'milk', 'leek', 'oat', 'thyme'].map((name) => ({ name, unit: null }))
  })
  const field = screen.getByLabelText('Add an item')
  expect(suggested()).toEqual([])
  fireEvent.focus(field)
  await waitFor(() => expect(suggested()).toEqual(['salt', 'milk', 'oat', 'thyme']))
  // More of what is there can be needed.
  type('Add an item', 'e')
  expect(suggested()).toEqual(['leek', 'thyme'])
  type('Add an item', '')
  fireEvent.keyDown(field, { key: 'Escape' })
  expect(suggested()).toEqual([])
  fireEvent.click(field)
  fireEvent.click(screen.getByRole('option', { name: 'salt' }))
  expect(field).toHaveValue('salt')
})

test('the unit is the one the item usually has, until someone chooses another', async () => {
  const api = await open()
  const unit = () => (screen.getByLabelText('Unit') as HTMLSelectElement).value
  await waitFor(() => {
    type('Add an item', 'oat')
    expect(unit()).toBe('g')
  })
  type('Add an item', 'tomato') // on the list in grams
  expect(unit()).toBe('g')
  type('Add an item', 'candle')
  expect(unit()).toBe('piece')
  type('Unit', 'bunch')
  type('Add an item', 'Oat')
  type('Amount', '2')
  expect(unit()).toBe('bunch')
  press('Add')
  await waitFor(() => expect(api.sent).toEqual([['PATCH ', { to_buy: [{ name: 'oat', amount: 2, unit: 'bunch' }] }]]))
  await waitFor(() => expect(screen.getByLabelText('Add an item')).toHaveValue(''))
  expect(unit()).toBe('piece')
})
