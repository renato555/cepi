import { act, fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import RecipeDetail from './RecipeDetail'
import type { PhotoGeneration, RecipeDetail as Recipe } from './api'
import { TEXTS } from './texts'

const OFFER: PhotoGeneration = { state: 'none', problem: null, left: 12, per_month: 30, new_on: '2027-01-01' }
const PHOTO = '/api/recipes/00000000-0000-4000-8000-000000000001/image?v=1'

function soup(changes: Partial<PhotoGeneration> | null, image_url: string | null = null): Recipe {
  return {
    id: '00000000-0000-4000-8000-000000000001',
    address: 'soup-k3v9x2',
    mine: true,
    owner_name: 'Ana',
    language: 'en',
    title: 'Soup',
    description: '',
    servings: 2,
    prep_minutes: 10,
    cook_minutes: 20,
    ingredients: [{ item: 'lentil', amount: 200, unit: 'g', optional: false }],
    instructions: ['Simmer.'],
    image_url,
    nutrition: null,
    meals: [],
    photo_generation: changes && { ...OFFER, ...changes },
  }
}

const refused = (status: number, code: string, values = {}) => () =>
  Response.json({ detail: { code, values } }, { status })

/** Answers the requests in turn; the last answer stays. Returns what was posted. */
function serve(...answers: (Recipe | (() => Response | Promise<Response>))[]) {
  const posted: { url: string; body: unknown }[] = []
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    if (init?.method === 'POST') posted.push({ url, body: JSON.parse(String(init.body)) })
    const answer = answers.length > 1 ? answers.shift()! : answers[0]
    return typeof answer === 'function' ? answer() : Response.json(answer)
  })
  vi.stubGlobal('fetch', fetchMock)
  return { posted, fetchMock }
}

async function open(onSignedOut = () => {}) {
  const page = render(
    <MemoryRouter initialEntries={['/recipes/soup-k3v9x2']}>
      <Routes>
        <Route path="/recipes/:address" element={<RecipeDetail onSignedOut={onSignedOut} />} />
      </Routes>
    </MemoryRouter>,
  )
  await pass(0)
  return page
}

/** Lets time pass, and what is due then happen. */
const pass = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms))

const generate = () => screen.queryByRole('button', { name: 'Generate photo' })
const making = () => screen.queryByText(/Making the photo/)
const circle = () => screen.queryByRole('img', { name: 'Photo being made' })
const photo = () => document.querySelector('img.recipe-photo')

beforeEach(() => {
  vi.useFakeTimers()
})

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

test('a photo is generated with a wish: the page says so, checks, and shows it', async () => {
  const running = soup({ state: 'running', left: 11 })
  const { posted, fetchMock } = serve(soup({}), running, running, soup({}, PHOTO))
  await open()
  expect(screen.getByText('12 of 30 left this month')).toBeInTheDocument()
  expect(making()).toBeNull()

  fireEvent.change(screen.getByRole('textbox', { name: /wish/ }), { target: { value: 'in a blue bowl' } })
  fireEvent.click(generate()!)
  await pass(0)
  expect(posted).toEqual([
    { url: '/api/recipes/00000000-0000-4000-8000-000000000001/image/generate', body: { wish: 'in a blue bowl' } },
  ])
  expect(making()).toBeInTheDocument()
  expect(circle()).toBeInTheDocument()
  expect(generate()).toBeNull()

  await pass(2500)
  expect(making()).toBeInTheDocument()
  await pass(2500)
  expect(photo()).toHaveAttribute('src', PHOTO)
  expect(making()).toBeNull()
  expect(circle()).toBeNull()
  expect(generate()).toBeNull()

  const requests = fetchMock.mock.calls.length
  await pass(20_000)
  expect(fetchMock).toHaveBeenCalledTimes(requests) // done checking
})

test('a page opened while the photo is being made waits for it too, through a hiccup', async () => {
  serve(soup({ state: 'running' }), () => new Response(null, { status: 502 }), soup({}, PHOTO))
  await open()
  expect(making()).toBeInTheDocument()
  await pass(2500)
  expect(making()).toBeInTheDocument()
  await pass(2500)
  expect(photo()).toBeInTheDocument()
})

test('leaving the page ends the checking', async () => {
  const { fetchMock } = serve(soup({ state: 'running' }))
  const { unmount } = await open()
  unmount()
  await pass(20_000)
  expect(fetchMock).toHaveBeenCalledTimes(1)
})

test('a failure is shown and can be tried again', async () => {
  const { posted } = serve(soup({ state: 'running' }), soup({ state: 'failed', problem: 'refused' }), soup({ state: 'running' }))
  await open()
  await pass(2500)
  expect(screen.getByRole('alert')).toHaveTextContent(TEXTS.en.photoProblems.refused)
  expect(circle()).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
  await pass(0)
  expect(posted).toHaveLength(1)
  expect(making()).toBeInTheDocument()
  expect(screen.queryByRole('alert')).toBeNull()
})

test('a used-up quota says when there are new ones, instead of the button', async () => {
  serve(soup({ left: 0 }))
  await open()
  expect(screen.getByText(/30 generated photos are used up.*from 1 January/)).toBeInTheDocument()
  expect(generate()).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'More for this recipe' }))
  expect(screen.getByRole('menuitem', { name: 'Edit' })).toBeInTheDocument()
})

test('a refused start says why, and the page catches up with the recipe', async () => {
  serve(soup({ left: 1 }), refused(429, 'photos_used_up', { per_month: 30, new_on: '2027-01-01' }), soup({ left: 0 }))
  await open()
  fireEvent.click(generate()!)
  await pass(0)
  expect(screen.getByText(/are used up/)).toBeInTheDocument()
  expect(generate()).toBeNull()
})

test('a photo added in another tab appears when the start is refused', async () => {
  serve(soup({}), refused(409, 'has_photo'), soup({}, PHOTO))
  await open()
  fireEvent.click(generate()!)
  await pass(0)
  expect(photo()).toHaveAttribute('src', PHOTO)
})

test('without a connection it says so and keeps the wish', async () => {
  serve(soup({}), () => Promise.reject(new TypeError('offline')))
  await open()
  const wish = screen.getByRole('textbox', { name: /wish/ })
  fireEvent.change(wish, { target: { value: 'from above' } })
  fireEvent.click(generate()!)
  await pass(0)
  expect(screen.getByRole('alert')).toHaveTextContent("CEPI can't be reached")
  expect(wish).toHaveValue('from above')
  expect(generate()).toBeEnabled()
})

test('nothing is offered with a photo, or when CEPI has no image model', async () => {
  for (const recipe of [soup({}, PHOTO), soup({ state: 'running' }, PHOTO), soup(null)]) {
    serve(recipe)
    const { unmount } = await open()
    expect(screen.getByRole('heading', { name: 'Soup' })).toBeInTheDocument()
    expect(generate()).toBeNull()
    expect(screen.queryByRole('textbox')).toBeNull()
    expect(making()).toBeNull()
    unmount()
  }
})

test('a session that ended while waiting signs out', async () => {
  serve(soup({ state: 'running' }), () => new Response(null, { status: 401 }))
  const onSignedOut = vi.fn()
  await open(onSignedOut)
  await pass(2500)
  expect(onSignedOut).toHaveBeenCalledOnce()
})
