import { fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'
import Gallery from './Gallery'
import type { RecipeCard } from './api'

let nextId = 1

function recipe(address: string, title: string, image = true): RecipeCard {
  const id = `00000000-0000-4000-8000-${String(nextId++).padStart(12, '0')}`
  return {
    id,
    address,
    title,
    description: `About ${title}.`,
    servings: 2,
    prep_minutes: 10,
    cook_minutes: 65,
    prep_time: '10 min',
    cook_time: '1 hr 5 min',
    total_time: '1 hr 15 min',
    image_url: image ? `/api/recipes/${id}/image?v=1` : null,
    mine: true,
    owner_name: 'Ana',
    nutrition: null,
  }
}

const RECIPES = [
  recipe('creamy-garlic-prawn-linguine', 'Creamy Garlic Prawn Linguine'),
  recipe('pan-seared-hake', 'Pan-Seared Hake with Quinoa'),
  recipe('shakshuka', 'Shakshuka'),
  recipe('hot-sauce-board', 'Volim Ljuto Hot Sauce Tasting Board', false),
]

/** Answers with the recipes, or a failure; nobody invites the user. */
function serve(recipes: RecipeCard[] | number) {
  const fetchMock = vi.fn(async (url: string) => {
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

function renderGallery({ onSignedOut = () => {}, url = '/' }: { onSignedOut?: () => void; url?: string } = {}) {
  return render(
    <MemoryRouter initialEntries={[url]}>
      <Routes>
        <Route
          path="/"
          element={
            <>
              <Gallery onSignedOut={onSignedOut} />
              <LocationProbe />
            </>
          }
        />
        <Route path="/recipes/:address" element={<LocationProbe />} />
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
  expect(screen.queryByRole('button')).not.toBeInTheDocument()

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

test('no recipes: says so, and how to connect Claude, where they come from', async () => {
  serve([])
  renderGallery()
  expect(await screen.findByRole('heading', { name: 'No recipes yet' })).toBeInTheDocument()
  expect(screen.getByText(/through Claude/)).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Connect Claude' })).toHaveAttribute('href', '/settings')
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
