import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation, type InitialEntry } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'
import RecipeDetail from './RecipeDetail'
import type { RecipeDetail as Recipe } from './api'
import { choose, openMenu } from './test-menu'

const line = (item: string, amount?: number, unit?: string) => ({ item, amount, unit, optional: false })

const LINGUINE: Recipe = {
  id: '00000000-0000-4000-8000-000000000001',
  address: 'creamy-garlic-prawn-linguine-k3v9x2',
  mine: true,
  owner_name: 'Ana Kovač',
  title: 'Creamy Garlic Prawn Linguine',
  description: 'Quick pasta with prawns in a garlic cream sauce.',
  servings: 2,
  prep_minutes: 10,
  cook_minutes: 20,
  prep_time: '10 min',
  cook_time: '20 min',
  ingredients: [
    { item: 'linguine', amount: 200, unit: 'g', note: 'or spaghetti', optional: false },
    line('prawns', 300, 'g'),
    line('cooking cream', 200, 'ml'),
  ],
  instructions: ['Boil the pasta.', 'Fry the prawns.', 'Make the sauce and toss.'],
  notes: ['Frozen prawns work too.', 'Pull the prawns out as soon as they turn pink.'],
  image_url: '/api/recipes/00000000-0000-4000-8000-000000000001/image?v=1',
  nutrition: null,
  meals: [],
  photo_generation: null,
}

const POKE: Recipe = {
  id: '00000000-0000-4000-8000-000000000002',
  address: 'salmon-poke-bowl-w7tq4m',
  mine: true,
  owner_name: 'Ana Kovač',
  title: 'Salmon Poke Bowl',
  description: 'Sweet and sour salmon over rice.',
  servings: 4,
  prep_minutes: 15,
  cook_minutes: 65,
  prep_time: '15 min',
  cook_time: '1 hr 5 min',
  ingredients: [
    line('salt'),
    { group: 'For the salmon', items: [line('salmon', 300, 'g'), line('soy sauce', 1, 'tbsp')] },
    { group: 'To serve', items: [line('cooked rice')] },
    line('sesame seeds'),
  ],
  instructions: ['Cook the rice.', 'Glaze the salmon.'],
  image_url: null,
  nutrition: null,
  meals: [],
  photo_generation: null,
}

/** Answers GET /api/recipes/{address} with `answer` (a recipe or a status code). */
function serve(answer: Recipe | number) {
  const fetchMock = vi.fn(async () =>
    typeof answer === 'number' ? new Response(null, { status: answer }) : Response.json(answer),
  )
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

function GalleryProbe() {
  const location = useLocation()
  return <p data-testid="gallery">{location.pathname + location.search}</p>
}

function renderDetail({
  entries = ['/recipes/x'] as InitialEntry[],
  onSignedOut = () => {},
}: { entries?: InitialEntry[]; onSignedOut?: () => void } = {}) {
  return render(
    <MemoryRouter initialEntries={entries} initialIndex={entries.length - 1}>
      <Routes>
        <Route path="/recipes" element={<GalleryProbe />} />
        <Route path="/recipes/:address" element={<RecipeDetail onSignedOut={onSignedOut} />} />
      </Routes>
    </MemoryRouter>,
  )
}

function section(name: string) {
  return screen.getByRole('region', { name })
}

afterEach(() => {
  vi.unstubAllGlobals()
  document.title = 'CEPI'
})

test('shows the photo, servings, times, ingredients, numbered steps and notes', async () => {
  const fetchMock = serve(LINGUINE)
  renderDetail({ entries: ['/recipes/creamy-garlic-prawn-linguine'] })

  expect(await screen.findByRole('heading', { level: 1, name: LINGUINE.title })).toBeInTheDocument()
  expect(fetchMock).toHaveBeenCalledWith('/api/recipes/creamy-garlic-prawn-linguine')
  // The page sets the title in an effect, which may run after the heading appears.
  await waitFor(() => expect(document.title).toBe('Creamy Garlic Prawn Linguine · CEPI'))
  expect(screen.getByText(LINGUINE.description)).toBeInTheDocument()
  expect(document.querySelector('img.recipe-photo')).toHaveAttribute('src', LINGUINE.image_url)

  const facts = Object.fromEntries(
    [...document.querySelectorAll('.detail-facts div')].map((div) => [
      div.querySelector('dt')?.textContent,
      div.querySelector('dd')?.textContent,
    ]),
  )
  expect(facts).toEqual({ Servings: '2', Prep: '10 min', Cook: '20 min' })

  // Flat ingredients: one list, no group headings.
  const ingredients = section('Ingredients')
  expect(within(ingredients).getAllByRole('list')).toHaveLength(1)
  expect(within(ingredients).queryByRole('heading', { level: 3 })).not.toBeInTheDocument()
  expect(within(ingredients).getAllByRole('listitem').map((li) => li.textContent)).toEqual([
    '200 g linguine, or spaghetti',
    '300 g prawns',
    '200 ml cooking cream',
  ])

  const steps = within(section('Steps')).getByRole('list')
  expect(steps.tagName).toBe('OL')
  expect(within(steps).getAllByRole('listitem').map((li) => li.textContent)).toEqual(LINGUINE.instructions)

  expect(within(section('Notes')).getAllByRole('listitem').map((li) => li.textContent)).toEqual(LINGUINE.notes)
})

test('grouped ingredients keep their headings, in order, next to plain lines', async () => {
  serve(POKE)
  renderDetail()
  await screen.findByRole('heading', { level: 1, name: POKE.title })

  const ingredients = section('Ingredients')
  const blocks = [...ingredients.querySelectorAll('.ingredient-block')].map((block) => ({
    heading: block.querySelector('h3')?.textContent ?? null,
    items: [...block.querySelectorAll('li')].map((li) => li.textContent),
  }))
  expect(blocks).toEqual([
    { heading: null, items: ['Salt'] },
    { heading: 'For the salmon', items: ['300 g salmon', '1 tbsp soy sauce'] },
    { heading: 'To serve', items: ['Cooked rice'] },
    { heading: null, items: ['Sesame seeds'] },
  ])
  expect(within(ingredients).getAllByRole('heading', { level: 3 }).map((h) => h.textContent)).toEqual([
    'For the salmon',
    'To serve',
  ])
})

test('the servings picker scales the amounts, down to 1, and Reset puts them back', async () => {
  serve({
    ...LINGUINE,
    ingredients: [
      { item: 'linguine', amount: 200, amount_max: 250, unit: 'g', optional: false },
      line('prawns', 300, 'g'),
      {
        group: 'For the sauce',
        items: [
          { item: 'chilli', amount: 0.5, unit: 'tsp', optional: false },
          { item: 'salt', amount: 1, unit: 'pinch', optional: false },
        ],
      },
    ],
  })
  renderDetail()
  const picker = within(await screen.findByRole('group', { name: 'Servings' }))
  const lines = () => within(section('Ingredients')).getAllByRole('listitem').map((li) => li.textContent)
  const asWritten = ['200–250 g linguine', '300 g prawns', '½ tsp chilli', '1 pinch salt']
  const more = picker.getByRole('button', { name: 'More servings' })
  const fewer = picker.getByRole('button', { name: 'Fewer servings' })

  expect(picker.getByRole('status')).toHaveTextContent('2 servings')
  expect(lines()).toEqual(asWritten)
  expect(picker.queryByRole('button', { name: /Reset/ })).not.toBeInTheDocument()

  fireEvent.click(more)
  fireEvent.click(more)
  expect(picker.getByRole('status')).toHaveTextContent('4 servings')
  expect(lines()).toEqual(['400–500 g linguine', '600 g prawns', '1 tsp chilli', '2 pinches salt'])

  fireEvent.click(picker.getByRole('button', { name: 'Reset to 2' }))
  expect(lines()).toEqual(asWritten)

  fireEvent.click(fewer)
  expect(picker.getByRole('status')).toHaveTextContent('1 serving')
  expect(lines()).toEqual(['100–125 g linguine', '150 g prawns', '¼ tsp chilli', '½ pinch salt'])
  expect(fewer).toBeDisabled()
})

test('a recipe without notes has no Notes section, and no photo shows the placeholder', async () => {
  serve(POKE)
  renderDetail()
  await screen.findByRole('heading', { level: 1, name: POKE.title })
  expect(screen.queryByRole('heading', { name: 'Notes' })).not.toBeInTheDocument()
  expect(screen.queryByRole('region', { name: 'Notes' })).not.toBeInTheDocument()
  expect(screen.getByRole('img', { name: 'No photo' })).toBeInTheDocument()
  expect(document.querySelector('img')).toBeNull()
})

test("a missing (or someone else's) recipe says it wasn't found, with Back", async () => {
  serve(404)
  renderDetail()
  expect(await screen.findByRole('heading', { name: 'Recipe not found' })).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Back' })).toHaveAttribute('href', '/recipes')
})

test('an API error is shown', async () => {
  serve(500)
  renderDetail()
  expect(await screen.findByRole('alert')).toHaveTextContent('500')
})

test('a 401 means the session ended', async () => {
  serve(401)
  const onSignedOut = vi.fn()
  renderDetail({ onSignedOut })
  await vi.waitFor(() => expect(onSignedOut).toHaveBeenCalledOnce())
})

test('Back after opening it from the gallery returns to the gallery as it was', async () => {
  serve(LINGUINE)
  // The marker is only on the earlier history entry, so seeing it means Back went back in history.
  renderDetail({
    entries: ['/recipes?marker', { pathname: '/recipes/creamy-garlic-prawn-linguine', state: { from: 'gallery' } }],
  })
  fireEvent.click(await screen.findByRole('link', { name: 'Back' }))
  expect(screen.getByTestId('gallery')).toHaveTextContent('/recipes?marker')
})

test('Back after a direct link or reload goes to the gallery', async () => {
  serve(LINGUINE)
  renderDetail({ entries: ['/recipes/creamy-garlic-prawn-linguine'] })
  const back = await screen.findByRole('link', { name: 'Back' })
  expect(back).toHaveAttribute('href', '/recipes')
  // Wait for the recipe's title first, so the check below sees it being put back.
  await waitFor(() => expect(document.title).toBe('Creamy Garlic Prawn Linguine · CEPI'))
  fireEvent.click(back)
  expect(screen.getByTestId('gallery').textContent).toBe('/recipes')
  await waitFor(() => expect(document.title).toBe('CEPI'))
})

test('a recipe without a description shows no empty line', async () => {
  serve({ ...POKE, description: '' })
  renderDetail()
  await screen.findByRole('heading', { level: 1, name: POKE.title })
  expect(document.querySelector('.detail-description')).toBeNull()
})

test('Edit goes to the form', async () => {
  serve(LINGUINE)
  renderDetail()
  await openMenu('More for this recipe')
  expect(screen.getByRole('menuitem', { name: 'Edit' })).toHaveAttribute(
    'href',
    '/recipes/creamy-garlic-prawn-linguine-k3v9x2/edit',
  )
})

/** Answers GET with the recipe and DELETE with each of `answers` in turn. */
function serveDelete(...answers: number[]) {
  const fetchMock = vi.fn(async (_url: string, init?: RequestInit) =>
    init?.method === 'DELETE' ? new Response(null, { status: answers.shift() }) : Response.json(LINGUINE),
  )
  vi.stubGlobal('fetch', fetchMock)
  return () => fetchMock.mock.calls.filter(([, init]) => init?.method === 'DELETE').map(([url]) => url)
}

test('Delete asks first, naming the recipe; Cancel keeps it', async () => {
  const deleted = serveDelete(204)
  renderDetail()
  await choose('More for this recipe', 'Delete')
  const dialog = screen.getByRole('dialog', { name: `Delete “${LINGUINE.title}”?` })
  fireEvent.click(within(dialog).getByRole('button', { name: 'Cancel' }))
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  expect(deleted()).toEqual([])
})

test('confirming Delete deletes the recipe and goes to the gallery', async () => {
  const deleted = serveDelete(204)
  renderDetail({ entries: ['/recipes?marker', { pathname: '/recipes/x', state: { from: 'gallery' } }] })
  await choose('More for this recipe', 'Delete')
  fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Delete' }))
  expect(await screen.findByTestId('gallery')).toHaveTextContent('/recipes?marker')
  expect(deleted()).toEqual([`/api/recipes/${LINGUINE.id}`])
})

test('a failed Delete says so and can be tried again; already gone counts as deleted', async () => {
  const deleted = serveDelete(500, 404)
  renderDetail()
  await choose('More for this recipe', 'Delete')
  const confirm = within(screen.getByRole('dialog')).getByRole('button', { name: 'Delete' })
  fireEvent.click(confirm)
  expect(await screen.findByRole('alert')).toHaveTextContent('500')
  fireEvent.click(confirm)
  expect(await screen.findByTestId('gallery')).toHaveTextContent('/recipes')
  expect(deleted()).toHaveLength(2)
})

// --- nutrition and Ate this -----------------------------------------------------------------------

const NUTRITION = { calories: 520, protein: 31.5, carbs: 60, fat: 4.25, outdated: false }

test('shows the estimate per serving, which scaling leaves alone', async () => {
  serve({ ...LINGUINE, nutrition: NUTRITION })
  renderDetail()
  const nutrition = await screen.findByRole('region', { name: 'Per serving (estimate)' })
  const values = () => within(nutrition).getAllByRole('definition').map((dd) => dd.textContent)
  expect(values()).toEqual(['520 kcal', '32 g', '60 g', '4.3 g'])
  expect(nutrition).not.toHaveTextContent('no longer match')
  fireEvent.click(screen.getByRole('button', { name: 'More servings' }))
  expect(values()).toEqual(['520 kcal', '32 g', '60 g', '4.3 g'])
})

test('outdated nutrition says so and what to do', async () => {
  serve({ ...LINGUINE, nutrition: { ...NUTRITION, outdated: true } })
  renderDetail()
  expect(await screen.findByText(/it may no longer match/)).toHaveTextContent('Correct or confirm it under Edit')
})

test('without nutrition there is nothing to log, and the owner reads how to get it', async () => {
  serve(LINGUINE)
  renderDetail()
  expect(await screen.findByText(/No nutrition yet/)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Ate this' })).toBeNull()
})

/** Answers GET with a recipe with nutrition and POST with each of `answers`; returns what was sent. */
function serveLogging(...answers: Response[]) {
  const sent: unknown[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      if (init?.method !== 'POST') return Response.json({ ...LINGUINE, nutrition: NUTRITION })
      sent.push([url, JSON.parse(String(init.body))])
      return answers.shift()!
    }),
  )
  return sent
}

test('Ate this logs the servings for today, and links to the log', async () => {
  vi.useFakeTimers({ toFake: ['Date'], now: new Date(2026, 11, 22, 0, 30) })
  try {
    const sent = serveLogging(Response.json({}, { status: 201 }))
    renderDetail()
    fireEvent.click(await screen.findByRole('button', { name: 'Ate this' }))
    const dialog = within(screen.getByRole('dialog', { name: `Log “${LINGUINE.title}”` }))
    expect(dialog.getByLabelText('Servings')).toHaveValue('1')
    fireEvent.click(dialog.getByRole('button', { name: 'Half a serving more' }))
    expect(dialog.getByLabelText('Servings')).toHaveValue('1½')
    expect(dialog.getByText('About 780 kcal · 47 g protein · 90 g carbs · 6.4 g fat')).toBeInTheDocument()
    fireEvent.click(dialog.getByRole('button', { name: 'Log it' }))

    expect(await screen.findByText(/Logged for today/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'See the log' })).toHaveAttribute('href', '/log/2026-12-22')
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(sent).toEqual([['/api/log', { day: '2026-12-22', recipe_id: LINGUINE.id, servings: 1.5 }]])
  } finally {
    vi.useRealTimers()
  }
})

test('Ate this refuses unreadable servings and says when logging fails', async () => {
  const sent = serveLogging(new Response(null, { status: 500 }), new Response(null, { status: 404 }))
  renderDetail()
  fireEvent.click(await screen.findByRole('button', { name: 'Ate this' }))
  const dialog = within(screen.getByRole('dialog'))
  const servings = dialog.getByLabelText('Servings')
  for (const wrong of ['', 'two', '0', '21', '1-2']) {
    fireEvent.change(servings, { target: { value: wrong } })
    expect(servings).toHaveAccessibleDescription(/Write a number up to 20/)
    expect(dialog.getByRole('button', { name: 'Log it' })).toBeDisabled()
  }
  fireEvent.change(servings, { target: { value: '0,5' } })
  fireEvent.click(dialog.getByRole('button', { name: 'Log it' }))
  expect(await dialog.findByRole('alert')).toHaveTextContent('500')
  fireEvent.click(dialog.getByRole('button', { name: 'Log it' }))
  await waitFor(() => expect(dialog.getByRole('alert')).toHaveTextContent('This recipe is gone'))
  expect(sent).toHaveLength(2)
})

// --- Add to plan ----------------------------------------------------------------------------------

test('Add to plan puts the recipe on a day, with the servings to cook or as leftovers', async () => {
  vi.useFakeTimers({ toFake: ['Date'], now: new Date(2026, 11, 22, 0, 30) })
  try {
    const sent = [] as unknown[]
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string, init?: RequestInit) => {
        if (init?.method !== 'PATCH') return Response.json(LINGUINE)
        sent.push([url, JSON.parse(String(init.body))])
        return Response.json({ added: [], changed: [], removed: [], not_found: [] })
      }),
    )
    renderDetail()
    fireEvent.click(await screen.findByRole('button', { name: 'Add to plan' }))
    const dialog = within(screen.getByRole('dialog', { name: `Plan “${LINGUINE.title}”` }))
    expect(dialog.queryByLabelText('What')).toBeNull()
    expect(dialog.getByLabelText('Day')).toHaveValue('2026-12-22')
    expect(dialog.getByLabelText('Servings to cook')).toHaveValue('2')
    fireEvent.change(dialog.getByLabelText('Day'), { target: { value: '2026-12-23' } })
    fireEvent.change(dialog.getByLabelText('Servings to cook'), { target: { value: '4' } })
    fireEvent.click(dialog.getByRole('button', { name: 'Add' }))
    expect(await screen.findByText(/Planned for tomorrow/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'See the plan' })).toHaveAttribute('href', '/plan/2026-12-23')

    fireEvent.click(screen.getByRole('button', { name: 'Add to plan' }))
    fireEvent.click(screen.getByRole('checkbox', { name: /Leftovers/ }))
    expect(screen.queryByLabelText('Servings to cook')).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Add' }))
    await waitFor(() => expect(sent).toHaveLength(2))
    const recipe = { recipe_id: LINGUINE.id, label: 'dinner' }
    expect(sent).toEqual([
      ['/api/plan', { add: [{ ...recipe, day: '2026-12-23', leftovers: false, servings: 4 }] }],
      ['/api/plan', { add: [{ ...recipe, day: '2026-12-22', leftovers: true }] }],
    ])
  } finally {
    vi.useRealTimers()
  }
})

test('opened from the plan, Back goes there', async () => {
  serve(LINGUINE)
  renderDetail({ entries: [{ pathname: '/recipes/x', state: { from: 'plan' } }] })
  await screen.findByRole('heading', { level: 1 })
  expect(screen.getByRole('link', { name: 'Back' })).toHaveAttribute('href', '/plan')
})

test('the page says which meals the recipe suits, when someone said', async () => {
  serve({ ...POKE, meals: ['lunch', 'dinner'] })
  const { unmount } = renderDetail()
  expect((await screen.findByText('Good for')).nextElementSibling).toHaveTextContent('Lunch, Dinner')
  unmount()
  serve(POKE)
  renderDetail()
  await screen.findByRole('heading', { level: 1 })
  expect(screen.queryByText('Good for')).not.toBeInTheDocument()
})
