import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { createMemoryRouter, RouterProvider, useLocation, type InitialEntry } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { RecipeDetail } from './api'
import { EditRecipe } from './RecipeForm'
import { TEXTS } from './texts'

const STEW: RecipeDetail = {
  id: '00000000-0000-4000-8000-000000000001',
  address: 'bean-stew-k3v9x2',
  mine: true,
  owner_name: 'Ana',
  language: 'en',
  title: 'Bean Stew',
  description: 'Thick and smoky.',
  servings: 4,
  prep_minutes: 15,
  cook_minutes: 75,
  ingredients: [
    { item: 'bean', amount: 400, amount_max: 500, unit: 'g', optional: false },
    {
      group: 'For the base',
      items: [
        { item: 'onion', amount: 1.5, unit: 'piece', note: 'diced', optional: false },
        { item: 'oil', amount: 0.333, unit: 'cup', optional: false },
      ],
    },
    { item: 'salt', note: 'to taste', optional: true },
  ],
  instructions: ['Fry the base.', 'Simmer.'],
  notes: ['Better the next day.'],
  image_url: '/api/recipes/00000000-0000-4000-8000-000000000001/image?v=1',
  nutrition: null,
  meals: [],
  photo_generation: null,
}

/** STEW as the form sends it back when nothing changed. */
const STEW_CONTENT = {
  language: 'en',
  title: 'Bean Stew',
  description: 'Thick and smoky.',
  servings: 4,
  prep_minutes: 15,
  cook_minutes: 75,
  ingredients: STEW.ingredients,
  instructions: STEW.instructions,
  notes: STEW.notes,
}

/** As little as a recipe can have. */
const TOAST: RecipeDetail = {
  ...STEW,
  address: 'toast-k3v9x2',
  mine: true,
  owner_name: 'Ana',
  language: 'en',
  title: 'Toast',
  description: '',
  servings: 1,
  prep_minutes: 0,
  cook_minutes: 5,
  ingredients: [{ item: 'bread', optional: false }],
  instructions: ['Toast it.'],
  notes: undefined,
  image_url: null,
  nutrition: null,
  meals: [],
  photo_generation: null,
}

type Sent = { method: string; url: string; body: unknown }
type Answer = Response | Error

const ok = (recipe: Partial<RecipeDetail> = {}) => Response.json({ ...STEW, ...recipe })
const done = () => new Response(null, { status: 204 })
const refused = (detail: unknown) => Response.json({ detail }, { status: 422 })
const signedOut = () => Response.json({ detail: 'Not signed in' }, { status: 401 })

/** The recipe the form opens. */
let stored = STEW

/** Serves `stored` and the suggestions; answers each write with the next of `answers`, and records them. */
function serve(...answers: Answer[]): Sent[] {
  const sent: Sent[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      if (!init) return url === '/api/ingredient-items' ? Response.json(['bean', 'onion']) : Response.json(stored)
      const { method = '', body } = init
      sent.push({ method, url, body: typeof body === 'string' ? JSON.parse(body) : body })
      const answer = answers.shift()
      if (!answer) throw new Error(`Unexpected ${method} ${url}`)
      if (answer instanceof Error) throw answer
      return answer
    }),
  )
  return sent
}

function Probe({ name }: { name: string }) {
  return <p data-testid={name}>{useLocation().pathname}</p>
}

function renderForm(entries: InitialEntry[]) {
  const router = createMemoryRouter(
    [
      { path: '/', element: <Probe name="gallery" /> },
      { path: '/recipes/:address', element: <Probe name="recipe" /> },
      { path: '/recipes/:address/edit', element: <EditRecipe onSignedOut={() => {}} /> },
    ],
    { initialEntries: entries },
  )
  render(<RouterProvider router={router} />)
  return router
}

async function renderEdit(recipe = STEW) {
  stored = recipe
  const page = `/recipes/${recipe.address}`
  const router = renderForm(['/', page, { pathname: `${page}/edit`, state: { from: 'recipe' } }])
  await screen.findByRole('heading', { name: 'Edit recipe' })
  return router
}

const type = (field: HTMLElement, value: string) => fireEvent.change(field, { target: { value } })
const click = (name: string | RegExp) => fireEvent.click(screen.getByRole('button', { name }))
const save = () => click('Save')
const row = (n: number) => within(screen.getByRole('group', { name: `Ingredient ${n}` }))
const items = () => screen.getAllByRole('combobox', { name: 'Item' }).map((input) => (input as HTMLInputElement).value)

function fillRow(n: number, values: { amount?: string; unit?: string; item?: string; note?: string }) {
  if (values.amount) type(row(n).getByLabelText('Amount'), values.amount)
  if (values.unit) type(row(n).getByLabelText('Unit'), values.unit)
  if (values.item) type(row(n).getByLabelText('Item'), values.item)
  if (values.note) type(row(n).getByLabelText('Extra text'), values.note)
}

const photoFile = (name = 'photo.jpg') => new File(['pixels'], name, { type: 'image/jpeg' })
const choosePhoto = (label: string, file: File) => fireEvent.change(screen.getByLabelText(label), { target: { files: [file] } })

beforeEach(() => {
  stored = STEW
  URL.createObjectURL = vi.fn(() => 'blob:preview')
  URL.revokeObjectURL = vi.fn()
})
afterEach(() => vi.unstubAllGlobals())

// --- saving ---------------------------------------------------------------------------------------

test('everything entered is saved, the photo after the recipe', async () => {
  const sent = serve(ok(), done())
  await renderEdit(TOAST)
  type(screen.getByLabelText(/Description/), 'Crisp.')
  fillRow(1, { amount: '2–3', unit: 'piece', item: 'Bread ', note: 'thick' })
  click('Add ingredient')
  fillRow(2, { amount: '1 1/2', unit: 'tbsp', item: 'butter' })
  click('Add group')
  type(screen.getByLabelText('Group heading'), 'To serve')
  fillRow(3, { item: 'parsley' })
  fireEvent.click(row(3).getByLabelText('Optional'))
  click('Add step')
  type(screen.getByLabelText('Step 2'), 'Butter it.')
  click('Add note')
  type(screen.getByLabelText('Note 1'), 'Stale bread is best.')
  const file = photoFile()
  choosePhoto('Add photo', file)
  save()

  expect(await screen.findByTestId('recipe')).toHaveTextContent('/recipes/toast')
  expect(sent).toEqual([
    {
      method: 'PUT',
      url: `/api/recipes/${STEW.id}`,
      body: {
        language: 'en',
        title: 'Toast',
        description: 'Crisp.',
        servings: 1,
        prep_minutes: 0,
        cook_minutes: 5,
        ingredients: [
          { item: 'bread', amount: 2, amount_max: 3, unit: 'piece', note: 'thick', optional: false },
          { item: 'butter', amount: 1.5, unit: 'tbsp', optional: false },
          { group: 'To serve', items: [{ item: 'parsley', optional: true }] },
        ],
        instructions: ['Toast it.', 'Butter it.'],
        notes: ['Stale bread is best.'],
      },
    },
    { method: 'PUT', url: `/api/recipes/${STEW.id}/image`, body: file },
  ])
})

test('after a direct link to the form, the saved recipe takes its place', async () => {
  serve(ok())
  const router = renderForm(['/', '/recipes/bean-stew/edit'])
  type(await screen.findByLabelText('Title'), 'Smoky Stew')
  save()
  expect(await screen.findByTestId('recipe')).toHaveTextContent('/recipes/bean-stew')
  // Back leads to the page before, not to the form.
  await act(() => router.navigate(-1))
  expect(screen.getByTestId('gallery')).toBeInTheDocument()
})

test('an edited recipe is saved with only that change, and leads back to its page', async () => {
  const sent = serve(ok())
  const router = await renderEdit()
  expect(row(1).getByLabelText('Amount')).toHaveValue('400–500')
  expect(row(3).getByLabelText('Amount')).toHaveValue('⅓')
  type(row(2).getByLabelText('Amount'), '2')
  save()

  expect(await screen.findByTestId('recipe')).toHaveTextContent('/recipes/bean-stew')
  const group = STEW_CONTENT.ingredients[1] as { group: string; items: object[] }
  expect(sent).toEqual([
    {
      method: 'PUT',
      url: `/api/recipes/${STEW.id}`,
      body: {
        ...STEW_CONTENT,
        ingredients: [
          STEW_CONTENT.ingredients[0],
          { ...group, items: [{ ...group.items[0], amount: 2 }, group.items[1]] },
          STEW_CONTENT.ingredients[2],
        ],
      },
    },
  ])
  await act(() => router.navigate(-1))
  expect(screen.getByTestId('gallery')).toBeInTheDocument()
})

test('each line shows how the cook will read it, and known items are suggested', async () => {
  serve()
  await renderEdit(TOAST)
  fillRow(1, { amount: '2', item: 'onion' })
  expect(screen.queryByText(/2 onions/)).not.toBeInTheDocument() // an amount without a unit says too little
  fillRow(1, { unit: 'piece', note: 'diced' })
  expect(row(1).getByText('2 onions, diced')).toBeInTheDocument()
  fireEvent.click(row(1).getByLabelText('Optional'))
  expect(row(1).getByText('2 onions, diced (optional)')).toBeInTheDocument()
  fillRow(1, { item: 'n' })
  const known = () => within(row(1).getByRole('listbox', { name: 'Suggestions' })).getAllByRole('option')
  await waitFor(() => expect(known().map((each) => each.textContent)).toEqual(['bean', 'onion']))
  fireEvent.click(row(1).getByRole('option', { name: 'bean' }))
  expect(row(1).getByText('2 beans, diced (optional)')).toBeInTheDocument()
})

test('Enter in a one-line field does not save', async () => {
  const sent = serve()
  await renderEdit()
  const title = screen.getByLabelText('Title')
  expect(fireEvent.keyDown(title, { key: 'Enter' })).toBe(false) // the browser's submit is prevented
  expect(fireEvent.keyDown(screen.getByLabelText('Step 1'), { key: 'Enter' })).toBe(true)
  expect(sent).toEqual([])
})

// --- order ----------------------------------------------------------------------------------------

test('rows and groups move, lines also between groups', async () => {
  const sent = serve(ok())
  await renderEdit()
  expect(items()).toEqual(['bean', 'onion', 'oil', 'salt'])
  expect(screen.getByRole('button', { name: 'Move ingredient 1 up' })).toBeDisabled()
  expect(screen.getByRole('button', { name: 'Move ingredient 4 down' })).toBeDisabled()

  click('Move ingredient 1 down') // into the group, as its first line
  click('Move ingredient 3 up')
  expect(items()).toEqual(['bean', 'oil', 'onion', 'salt'])
  expect(screen.getByRole('button', { name: 'Move ingredient 2 up' })).toHaveFocus()
  click('Move group For the base down')
  click('Move step 2 up')
  save()

  await screen.findByTestId('recipe')
  const [bean, base, salt] = STEW_CONTENT.ingredients as [object, { group: string; items: object[] }, object]
  expect(sent[0].body).toEqual({
    ...STEW_CONTENT,
    ingredients: [salt, { group: 'For the base', items: [bean, base.items[1], base.items[0]] }],
    instructions: ['Simmer.', 'Fry the base.'],
  })
})

test('removing a heading keeps its ingredients; rows can be removed; blank rows are not saved', async () => {
  const sent = serve(ok())
  await renderEdit()
  click('Remove heading')
  expect(items()).toEqual(['bean', 'onion', 'oil', 'salt'])
  click('Remove ingredient 3')
  click('Remove note 1')
  click('Add ingredient')
  click('Add step')
  save()

  await screen.findByTestId('recipe')
  const [bean, base, salt] = STEW_CONTENT.ingredients as [object, { items: object[] }, object]
  expect(sent[0].body).toEqual({ ...STEW_CONTENT, ingredients: [bean, base.items[0], salt], notes: [] })
})

// --- problems -------------------------------------------------------------------------------------

test("the API's problems show next to their fields, and nothing typed is lost", async () => {
  // As the API answers what is typed below: blank rows are not sent, so its positions skip them.
  const problem = (loc: (string | number)[], kind: string, ctx = {}) => ({ loc: ['body', ...loc], type: kind, msg: kind, ctx })
  const sent = serve(
    refused([
      problem(['title'], 'string_too_short'),
      problem(['servings'], 'int_type'),
      problem(['prep_minutes'], 'int_type'),
      problem(['cook_minutes'], 'less_than_equal', { le: 10080 }),
      problem(['ingredients', 0, 'line', 'amount'], 'float_type'),
      problem(['ingredients', 1, 'group', 'group'], 'string_too_short'),
      problem(['ingredients', 1, 'group', 'items', 0, 'unit'], 'unit_missing'),
      problem(['instructions'], 'too_short', { min_length: 1 }),
    ]),
  )
  await renderEdit(TOAST)
  type(screen.getByLabelText('Title'), '')
  type(screen.getByLabelText('Servings'), 'two')
  type(screen.getByLabelText('Prep time (minutes)'), '')
  type(screen.getByLabelText('Cook time (minutes)'), '99999')
  type(screen.getByLabelText('Step 1'), '')
  type(row(1).getByLabelText('Item'), '')
  click('Add ingredient')
  fillRow(2, { amount: 'a few', unit: 'g', item: 'rice' })
  click('Add group')
  fillRow(3, { amount: '2', item: 'egg' })
  save()

  expect(await screen.findByRole('alert')).toHaveTextContent('Not saved yet')
  expect(sent[0].body).toMatchObject({ servings: 'two', ingredients: [{ amount: 'a few' }, { group: '' }] })
  expect(screen.getByLabelText('Title')).toHaveAccessibleDescription('Fill this in.')
  // An effect moves the focus, which may run after the alert appears.
  await waitFor(() => expect(screen.getByLabelText('Title')).toHaveFocus())
  expect(screen.getByLabelText('Servings')).toHaveAccessibleDescription('Write a whole number.')
  expect(screen.getByLabelText('Prep time (minutes)')).toHaveAccessibleDescription('Write a whole number.')
  expect(screen.getByLabelText('Cook time (minutes)')).toHaveAccessibleDescription('At most 10080.')
  expect(row(2).getByLabelText('Amount')).toHaveAccessibleDescription(/Write a number like/)
  expect(screen.getByLabelText('Group heading')).toHaveAccessibleDescription('Fill this in.')
  expect(row(3).getByLabelText('Unit')).toHaveAccessibleDescription(/Choose a unit/)
  expect(screen.getByLabelText('Step 1')).toHaveAccessibleDescription('Add at least one step.')
  expect(document.querySelectorAll('[aria-invalid="true"]')).toHaveLength(8)

  expect(screen.getByLabelText('Servings')).toHaveValue('two')
  expect(row(2).getByLabelText('Amount')).toHaveValue('a few')
  type(screen.getByLabelText('Title'), 'Rice')
  expect(screen.getByLabelText('Title')).not.toHaveAttribute('aria-invalid')
})

test('an ended session keeps the form open; saving again after signing in works', async () => {
  const sent = serve(signedOut(), ok())
  await renderEdit()
  type(screen.getByLabelText('Title'), 'Smoky Stew')
  save()

  const alert = await screen.findByRole('alert')
  expect(alert).toHaveTextContent('you have been signed out')
  const link = within(alert).getByRole('link', { name: /Sign in again/ })
  expect(link).toHaveAttribute('href', '/api/auth/google/login')
  expect(link).toHaveAttribute('target', '_blank')
  expect(screen.getByLabelText('Title')).toHaveValue('Smoky Stew')

  save()
  expect(await screen.findByTestId('recipe')).toBeInTheDocument()
  expect(sent.map((s) => s.method)).toEqual(['PUT', 'PUT'])
})

test.each([
  ['no connection', new TypeError('Failed to fetch'), "can't be reached"],
  ['a server error', new Response(null, { status: 500 }), '500'],
  ['a deleted recipe', new Response(null, { status: 404 }), 'no longer exists'],
])('%s keeps the form and says so', async (_name, answer, message) => {
  serve(answer)
  await renderEdit()
  type(screen.getByLabelText('Title'), 'Smoky Stew')
  save()
  expect(await screen.findByRole('alert')).toHaveTextContent(message)
  expect(screen.getByLabelText('Title')).toHaveValue('Smoky Stew')
  expect(screen.getByRole('button', { name: 'Save' })).toBeEnabled()
})

// --- nutrition ------------------------------------------------------------------------------------

const PER_SERVING = { calories: 520, protein: 31.5, carbs: 60, fat: 12 }
const WITH_NUTRITION: RecipeDetail = { ...STEW, nutrition: { ...PER_SERVING, outdated: false } }
const stillRight = () => screen.queryByRole('checkbox', { name: 'These values are still right' })
const nutritionIn = ({ body }: Sent) =>
  Object.fromEntries(Object.entries(body as object).filter(([key]) => key.includes('nutrition')))

test('nutrition can be corrected, and is not sent when nothing was done about it', async () => {
  const sent = serve(ok(), ok())
  await renderEdit(WITH_NUTRITION)
  expect(screen.getByLabelText('Protein (g)')).toHaveValue('31.5')
  type(screen.getByLabelText('Title'), 'Smoky Stew')
  save()
  await screen.findByTestId('recipe')
  expect(nutritionIn(sent[0])).toEqual({})
  cleanup()

  await renderEdit(WITH_NUTRITION)
  type(screen.getByLabelText('Protein (g)'), '28,5')
  expect(stillRight()).toBeNull()
  save()
  await screen.findByTestId('recipe')
  expect(nutritionIn(sent[1])).toEqual({ nutrition: { ...PER_SERVING, protein: 28.5 } })
})

test('the meals are ticked, sent in the order of a day, and only when they were changed', async () => {
  const sent = serve(ok(), ok(), ok())
  const meals = () => within(screen.getByRole('group', { name: /^Good for/ }))
  const mealsIn = ({ body }: Sent) => (body as { meals?: string[] }).meals
  await renderEdit({ ...STEW, meals: ['lunch'] })
  expect(meals().getAllByRole('checkbox').map((box) => (box as HTMLInputElement).checked)).toEqual([
    false, true, false, false,
  ])
  type(screen.getByLabelText('Title'), 'Smoky Stew')
  save()
  await screen.findByTestId('recipe')
  // The AI assistant may have changed them in the meantime.
  expect(sent[0].body).not.toHaveProperty('meals')
  cleanup()

  await renderEdit({ ...STEW, meals: ['lunch'] })
  fireEvent.click(meals().getByRole('checkbox', { name: 'Dinner' }))
  fireEvent.click(meals().getByRole('checkbox', { name: 'Breakfast' }))
  expect(closingAsks()).toBe(true)
  save()
  await screen.findByTestId('recipe')
  expect(mealsIn(sent[1])).toEqual(['breakfast', 'lunch', 'dinner'])
  cleanup()

  await renderEdit({ ...STEW, meals: ['lunch'] })
  fireEvent.click(meals().getByRole('checkbox', { name: 'Lunch' }))
  save()
  await screen.findByTestId('recipe')
  expect(mealsIn(sent[2])).toEqual([])
})

test('changed ingredients or servings ask whether the values are still right', async () => {
  const sent = serve(ok())
  await renderEdit(WITH_NUTRITION)
  expect(stillRight()).toBeNull()
  click('Move ingredient 1 down') // the order doesn't matter for the values
  click('Remove heading')
  expect(stillRight()).toBeNull()
  type(screen.getByLabelText('Servings'), '5')
  expect(stillRight()).not.toBeChecked()
  type(screen.getByLabelText('Servings'), '4')
  expect(stillRight()).toBeNull()
  type(row(1).getByLabelText('Amount'), '3')
  fireEvent.click(stillRight()!)
  save()
  await screen.findByTestId('recipe')
  expect(nutritionIn(sent[0])).toEqual({ nutrition: PER_SERVING, nutrition_confirmed: true })
})

test('outdated values can be confirmed without another change', async () => {
  const sent = serve(ok())
  await renderEdit({ ...STEW, nutrition: { ...PER_SERVING, outdated: true } })
  expect(closingAsks()).toBe(false)
  fireEvent.click(stillRight()!)
  expect(closingAsks()).toBe(true)
  save()
  await screen.findByTestId('recipe')
  expect(sent[0].body).toEqual({ ...STEW_CONTENT, nutrition: PER_SERVING, nutrition_confirmed: true })
})

test('emptying all four fields removes the nutrition; a half-filled one is a problem', async () => {
  const missing = { loc: ['body', 'nutrition', 'fat'], type: 'missing', msg: 'Field required' }
  const sent = serve(refused([missing]), ok())
  await renderEdit(WITH_NUTRITION)
  type(screen.getByLabelText('Fat (g)'), '')
  save()
  await waitFor(() => expect(screen.getByLabelText('Fat (g)')).toHaveAccessibleDescription('Fill this in.'))
  for (const name of ['Calories (kcal)', 'Protein (g)', 'Carbs (g)']) type(screen.getByLabelText(name), '')
  save()
  await screen.findByTestId('recipe')
  expect(nutritionIn(sent[1])).toEqual({ remove_nutrition: true })
})

// --- photos ---------------------------------------------------------------------------------------

test('when only the photo fails, the form says so and a retry sends it again', async () => {
  const sent = serve(ok({ image_url: null }), refused({ code: 'photo_wrong_type', values: {} }), ok(), done())
  await renderEdit(TOAST)
  choosePhoto('Add photo', photoFile('broken.jpg'))
  save()

  expect(await screen.findByRole('alert')).toHaveTextContent("The recipe is saved, but the change to its photo isn't.")
  expect(screen.getByLabelText('Replace photo')).toHaveAccessibleDescription(/isn't a JPEG/)
  choosePhoto('Replace photo', photoFile('good.jpg'))
  save()

  expect(await screen.findByTestId('recipe')).toBeInTheDocument()
  expect(sent.map(({ method, url }) => `${method} ${url}`)).toEqual([
    `PUT /api/recipes/${STEW.id}`,
    `PUT /api/recipes/${STEW.id}/image`,
    `PUT /api/recipes/${STEW.id}`,
    `PUT /api/recipes/${STEW.id}/image`,
  ])
  expect((sent[3].body as File).name).toBe('good.jpg')
})

test('after too many uploads, the form keeps the photo and what was typed', async () => {
  const detail = { code: 'too_many_uploads', values: {} }
  const sent = serve(ok({ image_url: null }), Response.json({ detail }, { status: 429 }), ok(), done())
  await renderEdit(TOAST)
  fireEvent.change(screen.getByLabelText('Title'), { target: { value: 'Better toast' } })
  choosePhoto('Add photo', photoFile('toast.jpg'))
  save()

  expect(await screen.findByRole('alert')).toHaveTextContent("The recipe is saved, but the change to its photo isn't.")
  expect(screen.getByLabelText('Replace photo')).toHaveAccessibleDescription(TEXTS.en.refusals.too_many_uploads())
  expect(screen.getByLabelText('Title')).toHaveValue('Better toast')
  save()

  expect(await screen.findByTestId('recipe')).toBeInTheDocument()
  expect((sent[3].body as File).name).toBe('toast.jpg')
})

test('removing the photo removes it on save', async () => {
  const sent = serve(ok(), done())
  await renderEdit()
  click('Remove photo')
  expect(screen.getByRole('img', { name: 'No photo' })).toBeInTheDocument()
  save()
  await screen.findByTestId('recipe')
  expect(sent.map(({ method, url }) => `${method} ${url}`)).toEqual([
    `PUT /api/recipes/${STEW.id}`,
    `DELETE /api/recipes/${STEW.id}/image`,
  ])
})

const OFFER = { state: 'none', problem: null, left: 12, per_month: 30, new_on: '2027-01-01' } as const
const offered = () => screen.queryByRole('button', { name: 'Save and generate photo' })

test('after removing the photo, a new one can be generated from the form', async () => {
  const sent = serve(ok(), done(), Response.json({ ...STEW, image_url: null }, { status: 202 }))
  await renderEdit({ ...STEW, photo_generation: OFFER })
  expect(offered()).toBeNull() // the photo is still there
  click('Remove photo')
  type(screen.getByRole('textbox', { name: /wish/ }), 'from above')
  type(screen.getByRole('textbox', { name: 'Title' }), 'Bean Stew II')
  click('Save and generate photo')
  await screen.findByTestId('recipe')
  expect(sent.map(({ method, url }) => `${method} ${url}`)).toEqual([
    `PUT /api/recipes/${STEW.id}`,
    `DELETE /api/recipes/${STEW.id}/image`,
    `POST /api/recipes/${STEW.id}/image/generate`,
  ])
  expect(sent[0].body).toMatchObject({ title: 'Bean Stew II' })
  expect(sent[2].body).toEqual({ wish: 'from above' })
})

test('when the photo cannot be started, the form says the recipe is saved, and it can be tried again', async () => {
  const busy = Response.json({ detail: { code: 'photos_off', values: {} } }, { status: 429 })
  const sent = serve(ok(), busy, ok(), Response.json(TOAST, { status: 202 }))
  await renderEdit({ ...TOAST, photo_generation: OFFER })
  click('Save and generate photo')
  expect(await screen.findByRole('alert')).toHaveTextContent(
    `The recipe is saved, but making a photo hasn't started. ${TEXTS.en.refusals.photos_off()}`,
  )
  click('Save and generate photo')
  await screen.findByTestId('recipe')
  expect(sent).toHaveLength(4)
})

test('the form offers no photo with a chosen one, none left, one being made, or no image model', async () => {
  serve()
  await renderEdit({ ...TOAST, photo_generation: OFFER })
  expect(offered()).toBeInTheDocument()
  choosePhoto('Add photo', photoFile())
  expect(offered()).toBeNull()
  cleanup()

  await renderEdit({ ...TOAST, photo_generation: { ...OFFER, left: 0 } })
  expect(screen.getByText(/are used up.*from 1 January/)).toBeInTheDocument()
  expect(offered()).toBeNull()
  cleanup()

  await renderEdit({ ...TOAST, photo_generation: { ...OFFER, state: 'running' } })
  expect(screen.getByText(/A photo is being made/)).toBeInTheDocument()
  expect(offered()).toBeNull()
  cleanup()

  await renderEdit(TOAST)
  expect(offered()).toBeNull()
})

test('a photo over 20 MB is refused right away', async () => {
  serve()
  await renderEdit(TOAST)
  const huge = photoFile()
  Object.defineProperty(huge, 'size', { value: 20 * 1024 * 1024 + 1 })
  choosePhoto('Add photo', huge)
  expect(screen.getByLabelText('Add photo')).toHaveAccessibleDescription('The photo is larger than 20 MB.')
  expect(screen.getByRole('img', { name: 'No photo' })).toBeInTheDocument()
})

// --- leaving --------------------------------------------------------------------------------------

/** Whether closing the tab now would make the browser ask. */
const closingAsks = () => !window.dispatchEvent(new Event('beforeunload', { cancelable: true }))

test('leaving without changes does not ask', async () => {
  serve()
  await renderEdit()
  click('Add step') // a blank row is no change
  expect(closingAsks()).toBe(false)
  fireEvent.click(screen.getByRole('link', { name: 'Cancel' }))
  expect(await screen.findByTestId('recipe')).toBeInTheDocument()
})

test('leaving with changes asks, for links, Back and closing the tab', async () => {
  serve()
  const router = await renderEdit()
  type(screen.getByLabelText('Title'), 'Smoky Stew')
  expect(closingAsks()).toBe(true)

  fireEvent.click(screen.getByRole('link', { name: 'Cancel' }))
  const dialog = await screen.findByRole('dialog', { name: 'Leave without saving?' })
  fireEvent.click(within(dialog).getByRole('button', { name: 'Keep editing' }))
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  expect(screen.getByLabelText('Title')).toHaveValue('Smoky Stew')

  await act(() => router.navigate(-1))
  fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Leave' }))
  expect(await screen.findByTestId('recipe')).toBeInTheDocument()
  expect(closingAsks()).toBe(false)
})

test('changing it back leaves nothing to ask about; a new photo is a change', async () => {
  serve()
  await renderEdit()
  const title = screen.getByLabelText('Title')
  type(title, 'Smoky Stew')
  type(title, 'Bean Stew')
  expect(closingAsks()).toBe(false)
  choosePhoto('Replace photo', photoFile())
  expect(closingAsks()).toBe(true)
})
