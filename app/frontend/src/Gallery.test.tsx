import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation, useNavigate } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'
import Gallery from './Gallery'
import type { ConnectedApp, MealLabel, RecipeCard } from './api'
import { GroceriesContext, GroceriesStore } from './groceries-store'

let nextId = 1

function recipe(address: string, title: string, image = true): RecipeCard {
  const id = `00000000-0000-4000-8000-${String(nextId++).padStart(12, '0')}`
  return {
    id,
    address,
    language: 'en',
    title,
    description: `About ${title}.`,
    servings: 2,
    prep_minutes: 10,
    cook_minutes: 65,
    image_url: image ? `/api/recipes/${id}/image?v=1` : null,
    mine: true,
    owner_name: 'Ana',
    nutrition: null,
    meals: [],
  }
}

const RECIPES = [
  recipe('creamy-garlic-prawn-linguine', 'Creamy Garlic Prawn Linguine'),
  recipe('pan-seared-hake', 'Pan-Seared Hake with Quinoa'),
  recipe('shakshuka', 'Shakshuka'),
  recipe('hot-sauce-board', 'Volim Ljuto Hot Sauce Tasting Board', false),
]

const MCP_URL = 'https://cepi.example/mcp'

/** Answers with the recipes, or a failure; nobody invites the user. `apps` are the connected ones, or a failure. */
function serve(recipes: RecipeCard[] | number, apps: ConnectedApp[] | number = []) {
  const fetchMock = vi.fn(async (url: string) => {
    if (url === '/api/connected-apps')
      return typeof apps === 'number' ? new Response(null, { status: apps }) : Response.json({ mcp_url: MCP_URL, apps })
    if (typeof recipes === 'number') return new Response(null, { status: recipes })
    return Response.json(url === '/api/invitations' ? [] : recipes)
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

/** Shows the router's current path and query, so tests can see where the gallery navigated. */
function LocationProbe() {
  const location = useLocation()
  return <output data-testid="location">{location.pathname + location.search}</output>
}

function OpenedRecipe() {
  const navigate = useNavigate()
  return (
    <>
      <LocationProbe />
      <button onClick={() => navigate(-1)}>Back</button>
    </>
  )
}

function renderGallery({ onSignedOut = () => {}, url = '/' }: { onSignedOut?: () => void; url?: string } = {}) {
  return render(
    <MemoryRouter initialEntries={[url]}>
      <Routes>
        <Route
          path="/"
          element={
            <>
              <GroceriesContext value={new GroceriesStore('ben')}>
                <Gallery onSignedOut={onSignedOut} />
              </GroceriesContext>
              <LocationProbe />
            </>
          }
        />
        <Route path="/recipes/:address" element={<OpenedRecipe />} />
      </Routes>
    </MemoryRouter>,
  )
}

function currentUrl(): string {
  return screen.getByTestId('location').textContent ?? ''
}

afterEach(() => vi.unstubAllGlobals())

test('shows a card per recipe with photo, title, description and total time', async () => {
  const fetchMock = serve(RECIPES)
  renderGallery()

  expect(await screen.findAllByRole('article')).toHaveLength(4)
  expect(fetchMock).toHaveBeenCalledWith('/api/recipes')
  expect(screen.getByText('4 recipes')).toBeInTheDocument()
  // Someone alone sees nothing of households.
  expect(screen.queryByText(/^From/)).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Household' })).not.toBeInTheDocument()

  const card = screen.getByRole('heading', { name: 'Creamy Garlic Prawn Linguine' }).closest('article')!
  expect(card.querySelector('img')).toHaveAttribute('src', RECIPES[0].image_url)
  expect(within(card).getByText('About Creamy Garlic Prawn Linguine.')).toBeInTheDocument()
  expect(within(card).getByText(/1 hr 15 min/)).toHaveTextContent('Total time: 1 hr 15 min')
})

test('a recipe without a photo gets the placeholder', async () => {
  serve(RECIPES)
  renderGallery()
  const card = (await screen.findByRole('heading', { name: 'Volim Ljuto Hot Sauce Tasting Board' })).closest(
    'article',
  )!
  expect(card.querySelector('img')).toBeNull()
  expect(within(card).getByRole('img', { name: 'No photo' })).toBeInTheDocument()
  expect(screen.getAllByRole('img', { name: 'No photo' })).toHaveLength(1)
})

test('no recipes: says that an AI assistant is the way in, how to connect it and what to ask', async () => {
  serve([])
  renderGallery()
  expect(await screen.findByRole('heading', { name: 'No recipes yet' })).toBeInTheDocument()
  expect(screen.getByText(/by talking to your AI assistant/)).toBeInTheDocument()
  expect(await screen.findByText(MCP_URL)).toBeInTheDocument()
  for (const name of ['ChatGPT', 'Claude']) expect(screen.getByRole('link', { name })).toHaveAttribute('target', '_blank')
  expect(screen.queryByText(/claude mcp add/)).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Copy the message' })).toBeInTheDocument()
})

test('no recipes, but an app is connected: only what to ask is left', async () => {
  const at = '2026-12-01T12:00:00Z'
  serve([], [{ id: 'a', name: 'Claude', connected_at: at, last_used_at: at }])
  renderGallery()
  expect(await screen.findByText('An AI app is connected.')).toBeInTheDocument()
  expect(screen.queryByText(MCP_URL)).not.toBeInTheDocument()
  expect(screen.getByText(/suggest five recipes/)).toBeInTheDocument()
})

test("no recipes, and the address can't be loaded: leads to the settings", async () => {
  serve([], 500)
  renderGallery()
  expect(await screen.findByRole('link', { name: 'Settings' })).toHaveAttribute('href', '/settings')
})

test('a recipe without a description has no empty line', async () => {
  serve([{ ...RECIPES[0], description: '' }])
  renderGallery()
  await screen.findByRole('article')
  expect(document.querySelector('.recipe-description')).toBeNull()
})

test('an API error is shown', async () => {
  serve(500)
  renderGallery()
  expect(await screen.findByRole('alert')).toHaveTextContent('500')
})

test('a 401 means the session ended', async () => {
  serve(401)
  const onSignedOut = vi.fn()
  renderGallery({ onSignedOut })
  await vi.waitFor(() => expect(onSignedOut).toHaveBeenCalledOnce())
})

test("a card's title links to its detail page", async () => {
  serve(RECIPES)
  renderGallery()
  const link = await screen.findByRole('link', { name: 'Creamy Garlic Prawn Linguine' })
  expect(link).toHaveAttribute('href', '/recipes/creamy-garlic-prawn-linguine')
  expect(within(screen.getAllByRole('list')[0]).getAllByRole('link')).toHaveLength(RECIPES.length) // nothing else to go to

  fireEvent.click(screen.getByRole('link', { name: 'Creamy Garlic Prawn Linguine' }))
  expect(currentUrl()).toBe('/recipes/creamy-garlic-prawn-linguine')
})

test('a card shows calories and protein only when the recipe has them', async () => {
  const nutrition = { calories: 1520.4, protein: 43.2, carbs: 60, fat: 12, outdated: false }
  serve([{ ...RECIPES[0], nutrition }, RECIPES[1]])
  renderGallery()
  const [first, second] = await screen.findAllByRole('article')
  expect(first).toHaveTextContent('Estimate per serving: ≈ 1,520 kcal · 43 g protein')
  expect(first).not.toHaveTextContent('carbs')
  expect(second).not.toHaveTextContent('kcal')
})

// --- filters --------------------------------------------------------------------------------------

type Facts = { meals?: MealLabel[]; minutes?: number; kcal?: number; protein?: number; mine?: boolean }

/** `kcal` and `protein` come together; without them the recipe has no nutrition. */
function dish(title: string, { meals = [], minutes = 60, kcal, protein = 0, mine = true }: Facts): RecipeCard {
  const nutrition = kcal === undefined ? null : { calories: kcal, protein, carbs: 1, fat: 1, outdated: false }
  return { ...recipe(title.toLowerCase(), title), meals, prep_minutes: 5, cook_minutes: minutes - 5, nutrition, mine }
}

const DISHES = [
  dish('Curry', { meals: ['lunch', 'dinner'], minutes: 21, kcal: 700, protein: 30 }),
  dish('Oats', { meals: ['breakfast'], minutes: 20, kcal: 450, protein: 29.9 }),
  dish('Omelette', { meals: ['breakfast', 'dinner'], minutes: 10, kcal: 450.1, protein: 31, mine: false }),
  dish('Skyr', { meals: ['breakfast', 'snack'], minutes: 5, kcal: 200, protein: 35 }),
]

const shownTitles = () => screen.queryAllByRole('heading', { level: 2 }).map((each) => each.textContent)
const filter = (name: RegExp | string) => screen.getByRole('button', { name })
const toggle = (...names: (RegExp | string)[]) => names.forEach((name) => fireEvent.click(filter(name)))
const leftOut = () => document.querySelector('.left-out')!.textContent

async function openDishes(dishes = DISHES, url = '/') {
  serve(dishes)
  renderGallery({ url })
  await screen.findAllByRole('article')
}

test.each([
  ['Breakfast', 'meal=breakfast', ['Oats', 'Omelette', 'Skyr']],
  ['Dinner', 'meal=dinner', ['Curry', 'Omelette']],
  ['Quick up to 20 min', 'quick=', ['Oats', 'Omelette', 'Skyr']],
  ['Light up to 450 kcal', 'light=', ['Oats', 'Skyr']],
  ['High protein 30 g or more', 'protein=', ['Curry', 'Omelette', 'Skyr']],
])('%s shows only what fits, and pressing it again everything', async (name, query, expected) => {
  await openDishes()
  expect(filter(name)).toHaveAttribute('aria-pressed', 'false')
  toggle(name)
  expect(shownTitles()).toEqual(expected)
  expect(screen.getByText(`${expected.length} recipes`)).toBeInTheDocument()
  expect(filter(name)).toHaveAttribute('aria-pressed', 'true')
  expect(currentUrl()).toBe(`/?${query}`)
  toggle(name)
  expect(shownTitles()).toHaveLength(4)
  expect(currentUrl()).toBe('/')
})

test('filters combine with each other, the search and Just mine; one meal at a time', async () => {
  await openDishes()
  toggle('Breakfast', /^High protein/)
  expect(shownTitles()).toEqual(['Omelette', 'Skyr'])
  toggle('Mine')
  expect(shownTitles()).toEqual(['Skyr'])
  toggle('Household')
  toggle('Dinner')
  expect(filter('Breakfast')).toHaveAttribute('aria-pressed', 'false')
  expect(shownTitles()).toEqual(['Curry', 'Omelette'])
  fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'omel' } })
  expect(shownTitles()).toEqual(['Omelette'])
  toggle('Breakfast', /^Quick/, /^Light/)
  expect(shownTitles()).toEqual(['No recipe matches'])
  fireEvent.change(screen.getByRole('searchbox'), { target: { value: '' } })
  expect(shownTitles()).toEqual(['Skyr'])
})

test('the filters are still on after opening a recipe and going back', async () => {
  await openDishes()
  toggle('Breakfast', /^Light/, 'Mine')
  fireEvent.click(screen.getByRole('link', { name: 'Skyr' }))
  expect(currentUrl()).toBe('/recipes/skyr')
  fireEvent.click(screen.getByRole('button', { name: 'Back' }))
  expect(await screen.findAllByRole('article')).toHaveLength(2)
  for (const name of ['Breakfast', /^Light/, 'Mine']) expect(filter(name)).toHaveAttribute('aria-pressed', 'true')
})

test('an address can carry the filters; a meal it makes up is none', async () => {
  await openDishes(DISHES, '/?meal=snack&protein')
  expect(shownTitles()).toEqual(['Skyr'])
  cleanup()
  await openDishes(DISHES, '/?meal=brunch')
  expect(shownTitles()).toHaveLength(4)
})

test('a line counts what is left out for lack of meals or nutrition, and only that', async () => {
  const bare = dish('Bare', { minutes: 10 })
  await openDishes([...DISHES, bare, dish('Slow', { minutes: 90 }), dish('Fed', { kcal: 300, minutes: 10 })])
  expect(leftOut()).toBe('')
  toggle(/^Quick/) // every recipe has a time
  expect(leftOut()).toBe('')
  toggle('Breakfast') // not Slow, which isn't quick anyway
  expect(leftOut()).toBe('2 recipes are left out because they have no meals yet. Ask your AI assistant to fill that in.')
  toggle(/^High protein/) // Fed has too little
  expect(leftOut()).toBe('1 recipe is left out because it has no meals or nutrition yet. Ask your AI assistant to fill that in.')
  toggle('Breakfast')
  expect(leftOut()).toMatch(/^1 recipe is left out because it has no nutrition yet/)
  fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'skyr' } })
  expect(leftOut()).toBe('')
})

test("the line says who can fill in another member's recipe", async () => {
  await openDishes([...DISHES, dish('Theirs', { mine: false })])
  toggle('Lunch')
  expect(leftOut()).toMatch(/Each recipe's owner can ask their AI assistant to fill that in\.$/)
})

test('outdated nutrition counts with the values it has', async () => {
  const skyr = DISHES[3]
  await openDishes([{ ...skyr, nutrition: { ...skyr.nutrition!, outdated: true } }])
  toggle(/^Light/, /^High protein/)
  expect(shownTitles()).toEqual(['Skyr'])
})

test('when nothing matches, the page says so and clears the filters, but not Just mine', async () => {
  await openDishes()
  toggle('Mine', 'Lunch', /^Quick/)
  expect(screen.getByRole('heading', { name: 'No recipe matches' })).toBeInTheDocument()
  expect(screen.getByText('0 recipes')).toBeInTheDocument()
  toggle('Clear filters')
  expect(shownTitles()).toEqual(['Curry', 'Oats', 'Skyr'])
  expect(currentUrl()).toBe('/?mine=')
  expect(screen.getByRole('group', { name: 'Filters' })).toHaveFocus()
})
