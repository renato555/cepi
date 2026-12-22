// Calls to the CEPI API. Same origin: in development Vite proxies /api to the backend, and the
// session cookie (HttpOnly) rides along on its own.

export type User = {
  id: string
  email: string
  name: string | null
  picture_url: string | null
}

export const SIGN_IN_URL = '/api/auth/google/login'

/** The sign-in that comes back to the page that is open now. */
export function signInUrl(): string {
  const page = window.location.pathname + window.location.search
  return page === '/' ? SIGN_IN_URL : `${SIGN_IN_URL}?${new URLSearchParams({ next: page })}`
}

/** The signed-in user, or null when nobody is signed in. Throws if the API can't be reached. */
export async function fetchMe(): Promise<User | null> {
  const response = await fetch('/api/me')
  if (response.status === 401) return null
  if (!response.ok) throw new Error(`API answered ${response.status}`)
  return (await response.json()) as User
}

/** The four values: calories in kcal, the rest in grams. */
export type Nutrient = 'calories' | 'protein' | 'carbs' | 'fat'
export type Nutrition = Record<Nutrient, number>
/** Null is a value that isn't known, or a target that isn't set. */
export type SomeNutrition = Record<Nutrient, number | null>

/** What one serving of a recipe contains, estimated. */
export type RecipeNutrition = Nutrition & {
  /** The ingredients or servings changed since: it may no longer match. */
  outdated: boolean
}

/** One recipe as the gallery shows it. Times read like "1 hr 15 min". */
export type RecipeCard = {
  id: string
  /** The last part of its page's address (`recipePage`). */
  address: string
  title: string
  /** Empty when the recipe has none. */
  description: string
  servings: number
  prep_minutes: number
  cook_minutes: number
  prep_time: string
  cook_time: string
  total_time: string
  /** The meals it suits, in the order of a day; empty when nobody said. */
  meals: MealLabel[]
  /** Same-origin URL of the photo, or null when the recipe has none. */
  image_url: string | null
  /** Null when the recipe has none. */
  nutrition: RecipeNutrition | null
  mine: boolean
  /** Whose recipe it is; their email address when CEPI has no name. */
  owner_name: string
}

export const recipePage = (address: string) => `/recipes/${encodeURIComponent(address)}`

/** Thrown when the API says nobody is signed in (e.g. the session expired in another tab). */
export class SignedOutError extends Error {
  constructor() {
    super('Not signed in')
  }
}

async function load<T>(url: string): Promise<T> {
  const response = await fetch(url)
  if (response.status === 401) throw new SignedOutError()
  if (response.status === 404) throw new NotFoundError()
  if (!response.ok) throw new Error(`API answered ${response.status}`)
  return (await response.json()) as T
}

/** The recipes of everyone in the user's household, sorted by title. */
export const fetchRecipes = () => load<RecipeCard[]>('/api/recipes')

/** One ingredient line; `writeLine` makes it text. Fields the line doesn't have are left out. */
export type IngredientLine = {
  item: string
  amount?: number
  /** Only for ranges ("200–250 g"). */
  amount_max?: number
  unit?: string
  /** Everything else the cook needs ("large, diced"). */
  note?: string
  optional: boolean
}

/** A named group of ingredient lines, e.g. "For the sauce". */
export type IngredientGroup = { group: string; items: IngredientLine[] }

/** What a recipe without a photo can get generated. */
export type PhotoGeneration = {
  /** `failed`: the last try failed. */
  state: 'none' | 'running' | 'failed'
  /** Why the last try failed, for the user. */
  problem: string | null
  /** How many the user can still generate this month. */
  left: number
  per_month: number
  /** The day from which there are new ones: "2027-01-01". */
  new_on: string
}

/** What a recipe says, in full. */
export type RecipeInFull = {
  title: string
  /** Empty when the recipe has none. */
  description: string
  servings: number
  prep_minutes: number
  cook_minutes: number
  /** The minutes to read: "1 hr 15 min". */
  prep_time: string
  cook_time: string
  /** Plain lines and groups, in the recipe's order. */
  ingredients: (IngredientLine | IngredientGroup)[]
  instructions: string[]
  /** Left out when the recipe has none. */
  notes?: string[]
  image_url: string | null
  /** Null when the recipe has none. */
  nutrition: RecipeNutrition | null
  /** Whose recipe it is; null when CEPI has no name for them. */
  owner_name: string | null
}

/** A recipe the user can open: their own, or another member's of their household. */
export type RecipeDetail = RecipeInFull & {
  id: string
  /** The last part of its page's address (`recipePage`). */
  address: string
  /** The meals it suits, in the order of a day; empty when nobody said. */
  meals: MealLabel[]
  /** Only then can they change, delete and share it. */
  mine: boolean
  /** Whose recipe it is; their email address when CEPI has no name. */
  owner_name: string
  /** Null when it isn't theirs, when it has a photo, or when this CEPI can't generate any. */
  photo_generation: PhotoGeneration | null
}

/** Thrown when the recipe doesn't exist or the user may not read it (the API doesn't say which). */
export class NotFoundError extends Error {
  constructor() {
    super('Not found')
  }
}

/** The recipe at this address. */
export const fetchRecipe = (address: string) => load<RecipeDetail>(`/api/recipes/${encodeURIComponent(address)}`)

// --- writing --------------------------------------------------------------------------------------

/** A number, or text that isn't one, which the API refuses with a problem for that field. */
type Typed = number | string
type NewLine = Omit<IngredientLine, 'amount'> & { amount?: Typed }

/** A recipe to save, as the form has it. The API checks it. */
export type RecipeContent = {
  title: string
  description: string
  servings: Typed
  prep_minutes: Typed
  cook_minutes: Typed
  ingredients: (NewLine | { group: string; items: NewLine[] })[]
  instructions: string[]
  notes: string[]
  /** A save that leaves them out keeps them. */
  meals?: MealLabel[]
}

/** What a save does to the nutrition; one that says nothing keeps it. */
export type NutritionChange = {
  nutrition?: Partial<Record<Nutrient, Typed>>
  /** The values are right for what this save says, also if they didn't change. */
  nutrition_confirmed?: true
  remove_nutrition?: true
}

/** One thing the API found wrong; `loc` is the path to the field. */
export type Problem = { loc: (string | number)[]; type: string; msg: string; ctx?: Record<string, unknown> }

/** Thrown when the API refuses what a form sent. */
export class InvalidFormError extends Error {
  problems: Problem[]
  constructor(problems: Problem[]) {
    super('Some of what you typed needs another look.')
    this.problems = problems
  }
}

/**
 * Thrown when the API refuses a photo, an email address, a change to the meal plan or the groceries, or a log entry;
 * the message is for the user.
 */
export class RefusedError extends Error {}

/** Thrown when there is no answer from CEPI, or none that is its own: the request can be sent again later. */
export class UnreachableError extends Error {}

/** Thrown when the API doesn't start a generation; the message is for the user. */
export class GenerationRefusedError extends Error {}

async function send(
  method: string,
  url: string,
  body?: { json: unknown } | { file: Blob },
  /** Gives up after this long. Only for what can be sent twice: it may have arrived. */
  timeout?: number,
): Promise<Response> {
  const init: RequestInit = { method }
  if (timeout) init.signal = AbortSignal.timeout(timeout)
  if (body && 'json' in body) {
    init.headers = { 'Content-Type': 'application/json' }
    init.body = JSON.stringify(body.json)
  } else if (body) {
    init.body = body.file
  }
  let response: Response
  try {
    response = await fetch(url, init)
  } catch {
    throw new UnreachableError("CEPI can't be reached. Check your connection and try again.")
  }
  if (response.status === 401) throw new SignedOutError()
  if (response.status === 404) throw new NotFoundError()
  if (response.status === 422) {
    const { detail } = (await response.json()) as { detail: Problem[] | string }
    if (typeof detail === 'string') throw new RefusedError(detail)
    throw new InvalidFormError(detail.map((problem) => ({ ...problem, loc: problem.loc.slice(1) })))
  }
  if (response.status === 409 || response.status === 429 || response.status === 503) {
    const answer = (await response.json().catch(() => null)) as { detail?: unknown } | null
    if (typeof answer?.detail === 'string') throw new GenerationRefusedError(answer.detail)
  }
  if (response.status >= 500)
    throw new UnreachableError(`Something went wrong (the API answered ${response.status}). Try again.`)
  if (!response.ok) throw new Error(`Something went wrong (the API answered ${response.status}). Try again.`)
  return response
}

/** Replaces the recipe's whole content; its photo stays, and so do meals and nutrition it doesn't mention. */
export async function updateRecipe(id: string, content: RecipeContent & NutritionChange): Promise<RecipeDetail> {
  return (await send('PUT', `/api/recipes/${id}`, { json: content })).json()
}

export async function deleteRecipe(id: string): Promise<void> {
  await send('DELETE', `/api/recipes/${id}`)
}

export async function setPhoto(id: string, file: Blob): Promise<void> {
  await send('PUT', `/api/recipes/${id}/image`, { file })
}

export async function removePhoto(id: string): Promise<void> {
  await send('DELETE', `/api/recipes/${id}/image`)
}

/** What a wish may have at most (the backend's `Wish`). */
export const MAX_WISH = 300

/** Starts making a photo for a recipe that has none; the recipe says when it is there. */
export async function generatePhoto(id: string, wish: string): Promise<RecipeDetail> {
  return (await send('POST', `/api/recipes/${id}/image/generate`, { json: { wish } })).json()
}

/** The item names in the user's recipes, to suggest while typing. */
export async function fetchIngredientItems(): Promise<string[]> {
  const response = await fetch('/api/ingredient-items')
  if (!response.ok) throw new Error(`API answered ${response.status}`)
  return (await response.json()) as string[]
}

// --- sharing --------------------------------------------------------------------------------------

/** Whether people outside the household can read a recipe. */
export type Sharing = {
  /** The public link; null while it is off. */
  link: string | null
}

const sharing = async (method: string, id: string, path = ''): Promise<Sharing> =>
  (await send(method, `/api/recipes/${id}/sharing${path}`)).json()

export const fetchSharing = (id: string) => sharing('GET', id)
export const turnLinkOn = (id: string) => sharing('POST', id, '/link')
export const turnLinkOff = (id: string) => sharing('DELETE', id, '/link')

/** Saves a recipe of someone else that the user can read as their own; returns the copy. */
export async function copyRecipe(id: string): Promise<RecipeDetail> {
  return (await send('POST', `/api/recipes/${id}/copy`)).json()
}

const publicUrl = (token: string) => `/api/shared/${encodeURIComponent(token)}`

/** The recipe behind a public link; nobody needs to be signed in. */
export const fetchPublicRecipe = (token: string) => load<RecipeInFull>(publicUrl(token))

/** Saves the recipe behind a public link as the signed-in user's own; returns the copy. */
export async function copyPublicRecipe(token: string): Promise<RecipeDetail> {
  return (await send('POST', `${publicUrl(token)}/copy`)).json()
}

// --- household ------------------------------------------------------------------------------------

/** The user's household; someone alone is its only member. */
export type Household = {
  /** The user comes first. `name` is the email address when CEPI has no name. */
  members: { id: string; name: string; me: boolean }[]
  /** Not answered yet. */
  invitations: { id: string; email: string; invited_by: string }[]
}

const household = async (method: string, path = '', body?: { json: unknown }): Promise<Household> =>
  (await send(method, `/api/household${path}`, body)).json()

export const fetchHousehold = () => household('GET')
export const inviteToHousehold = (email: string) => household('POST', '/invitations', { json: { email } })
export const withdrawInvitation = (id: string) => household('DELETE', `/invitations/${id}`)
/** Takes a member out; with the user's own id, they leave. */
export const removeMember = (id: string) => household('DELETE', `/members/${id}`)

/** Someone invites the user to their household. */
export type Invitation = {
  id: string
  /** Their name, or their email address when CEPI has none. */
  invited_by: string
  /** The household's other members; null for one without a name. */
  others: (string | null)[]
}

export const fetchInvitations = () => load<Invitation[]>('/api/invitations')

/** Returns the household the user is in from now on. Their own meal plan and groceries are gone then. */
export async function acceptInvitation(id: string): Promise<Household> {
  return (await send('POST', `/api/invitations/${id}/accept`)).json()
}

export async function declineInvitation(id: string): Promise<void> {
  await send('DELETE', `/api/invitations/${id}`)
}

// --- the log --------------------------------------------------------------------------------------

/** Something the user ate. It keeps its own numbers, whatever happens to the recipe. */
export type LogEntry = {
  id: string
  /** A calendar date: "2026-12-22". */
  day: string
  name: string
  nutrition: SomeNutrition
  /** Null when it didn't come from a recipe. */
  servings: number | null
  /** The recipe it came from, while the user can read it. */
  recipe: { id: string; address: string } | null
}

/** A total or an average. */
export type Sum = {
  nutrition: SomeNutrition
  /** The values some entry doesn't say, so there was more than this. */
  incomplete: Nutrient[]
}

/** One day of the log, and the 7 days up to it. */
export type LogPage = {
  day: string
  entries: LogEntry[]
  total: Sum
  targets: SomeNutrition
  /** Oldest first; `total` is null for a day with nothing in it. */
  week: { day: string; total: Sum | null }[]
  /** Over the days that have entries. */
  average: Sum | null
}

type TypedNutritionValues = Partial<Record<Nutrient, Typed>>

/** From a recipe (then only the servings are needed), or anything with a name and its values. */
export type NewLogEntry = {
  day: string
  name?: string
  nutrition?: TypedNutritionValues
  recipe_id?: string
  servings?: number
}

export const fetchLog = (day: string) => load<LogPage>(`/api/log?${new URLSearchParams({ day })}`)

/** What the user logged before, one entry per name, the latest first. */
export const fetchRecentEntries = () => load<LogEntry[]>('/api/log/recent')

export async function addLogEntry(entry: NewLogEntry): Promise<LogEntry> {
  return (await send('POST', '/api/log', { json: entry })).json()
}

/** What is left out stays; `nutrition` replaces all four values. */
export async function changeLogEntry(id: string, change: Partial<Omit<NewLogEntry, 'recipe_id'>>): Promise<LogEntry> {
  return (await send('PATCH', `/api/log/${id}`, { json: change })).json()
}

export async function deleteLogEntry(id: string): Promise<void> {
  await send('DELETE', `/api/log/${id}`)
}

export async function fetchTargets(): Promise<SomeNutrition> {
  return (await send('GET', '/api/targets')).json()
}

/** Replaces all four; a value left out has no target. */
export async function saveTargets(targets: TypedNutritionValues): Promise<SomeNutrition> {
  return (await send('PUT', '/api/targets', { json: targets })).json()
}

// --- the meal plan --------------------------------------------------------------------------------

/** In the order of a day. */
export const MEAL_LABELS = ['breakfast', 'lunch', 'dinner', 'snack'] as const
export type MealLabel = (typeof MEAL_LABELS)[number]

/** A meal in the household's plan: a recipe to cook, leftovers of one, or a text. */
export type Meal = {
  id: string
  /** A calendar date: "2026-12-22". */
  day: string
  label: MealLabel | null
  /** The recipe's title, or the text. */
  title: string
  from_recipe: boolean
  /** Null for a text, and when the recipe is gone or the user can't read it. */
  recipe: { id: string; address: string; nutrition: RecipeNutrition | null } | null
  /** How many are cooked, for everyone together; null for leftovers and texts. */
  servings: number | null
  leftovers: boolean
}

/** What a meal may have at most (the backend's `NewMeal`). */
export const MAX_MEAL_TEXT = 200
export const MAX_SERVINGS_TO_COOK = 100

/** What is planned: a recipe, with servings or as leftovers, or a text. */
export type MealContent = { recipe_id?: string; text?: string; servings?: number; leftovers?: boolean }

export type NewMeal = MealContent & { day: string; label: MealLabel | null }
/** What is left out stays. */
export type MealChange = MealContent & { id: string; day?: string; label?: MealLabel | 'none' }

export type PlanChanges = { add?: NewMeal[]; change?: MealChange[]; remove?: string[] }

export type ChangedPlan = {
  added: Meal[]
  changed: Meal[]
  /** They can be restored for a while. */
  removed: Meal[]
  /** Meals to change or remove that aren't there. */
  not_found: string[]
}

export type PlannedDay = { day: string; meals: Meal[] }

/** The days from `first` to `last`, each with its meals in order. */
export const fetchPlan = async (first: string, last: string) =>
  (await load<{ days: PlannedDay[] }>(`/api/plan?${new URLSearchParams({ first, last })}`)).days

export async function changePlan(changes: PlanChanges): Promise<ChangedPlan> {
  return (await send('PATCH', '/api/plan', { json: changes })).json()
}

/** Brings a meal back that was just removed. */
export async function restoreMeal(id: string): Promise<void> {
  await send('POST', `/api/plan/${id}/restore`)
}

// --- the groceries --------------------------------------------------------------------------------

/** In the order of a walk through the shop. */
export const SECTIONS = [
  'produce',
  'meat and fish',
  'dairy and eggs',
  'bakery',
  'pasta, rice and baking',
  'tins and jars',
  'oils, sauces and spices',
  'snacks and sweets',
  'drinks',
  'frozen',
  'household',
  'other',
] as const
export type Section = (typeof SECTIONS)[number]

export type Amount = { amount: number; unit: string }

/** Something the household has to buy or has at home. Its name is there once. */
export type Grocery = {
  id: string
  name: string
  /** Otherwise it is at home. */
  to_buy: boolean
  /** How much to buy, one per unit; empty when nobody said, and for what is at home. */
  amounts: Amount[]
  /** For what was bought a short while ago, `amounts` as they were; null for everything else. */
  bought: Amount[] | null
  /** Empty when there is none. */
  note: string
  section: Section
  /** Goes up when more is needed: a tick from before doesn't count then. */
  version: number
  /** When someone last changed or confirmed it. */
  changed_at: string
}

/** What an item may have at most (the backend's `AtHome`). */
export const MAX_ITEM_NAME = 100
export const MAX_ITEM_NOTE = 100

/** An amount is added to what is to buy already. */
export type NewToBuy = { name: string; amount?: number; unit?: string }
/** What is left out stays. `seen` has the amounts the form started with, so that what others added since stays too. */
export type GroceryChange = {
  name: string
  amounts?: Amount[]
  seen?: Amount[]
  note?: string
  section?: Section
}

export type GroceryChanges = {
  to_buy?: NewToBuy[]
  at_home?: { name: string }[]
  change?: GroceryChange[]
  remove?: string[]
}

type AllGroceries = { items: Grocery[] }

/** The groceries after a change. */
export type ChangedGroceries = AllGroceries & {
  /** For `restoreGrocery`, for a while. */
  removed: { id: string; name: string }[]
  /** Items to change or remove that aren't there. */
  not_found: string[]
}

/** How long to wait for an answer in a shop with a bad connection. */
const SHOP_TIMEOUT = 15_000

const groceries = async (method: string, path = '', json?: unknown, timeout?: number): Promise<Grocery[]> => {
  const response = await send(method, `/api/groceries${path}`, json === undefined ? undefined : { json }, timeout)
  return ((await response.json()) as AllGroceries).items
}

/** What the household has to buy and has at home, by section and name. */
export const fetchGroceries = () => groceries('GET', '', undefined, SHOP_TIMEOUT)

export async function changeGroceries(changes: GroceryChanges): Promise<ChangedGroceries> {
  return (await send('PATCH', '/api/groceries', { json: changes })).json()
}

/** Brings back an item that was just removed. */
export const restoreGrocery = (id: string) => groceries('POST', `/removed/${id}/restore`)

export type Tick = { id: string; version: number; ticked: boolean }

/** Ticks may be sent late, and twice. */
export const sendTicks = (ticks: Tick[]) => groceries('POST', '/ticks', { ticks }, SHOP_TIMEOUT)

/** An item that meals or a recipe need. */
export type Need = {
  name: string
  amounts: Amount[]
  optional: boolean
  /** The household has it, but CEPI doesn't know how much. */
  at_home: boolean
  /** The titles of what needs it. */
  meals: string[]
}

/** What a member chose; anything else is added unless it is at home or optional. */
export type Picks = Record<'take' | 'leave', { name: string; optional: boolean }[]>

export type MealName = { day: string; title: string }

/** What the meals of some days need that wasn't added yet. */
export type PlanNeeds = {
  meals: MealName[]
  needs: Need[]
  already_added: MealName[]
  /** Their ingredients aren't known: only a text, or the recipe can't be read. */
  unknown: (MealName & { recipe_unavailable: boolean })[]
}

export const fetchPlanNeeds = (days: string[]) =>
  load<PlanNeeds>(`/api/groceries/planned?${new URLSearchParams(days.map((day) => ['day', day]))}`)
export const addPlannedDays = (days: string[], picks: Picks) => groceries('POST', '/planned', { days, ...picks })

export const fetchRecipeNeeds = (id: string, servings: number) =>
  load<Need[]>(`/api/groceries/recipes/${id}?servings=${servings}`)
export const addRecipeToGroceries = (id: string, servings: number, picks: Picks) =>
  groceries('POST', `/recipes/${id}`, { servings, ...picks })

/** An item to suggest, with the unit it usually has, if any. */
export type SuggestedItem = { name: string; unit: string | null }

/** Those in the household's recipes and groceries, what most recipes use first. */
export const fetchGrocerySuggestions = () => load<SuggestedItem[]>('/api/groceries/suggestions')

// --- settings -------------------------------------------------------------------------------------

/** What `text` in the preferences may have at most (the backend's `PreferencesText`). */
export const MAX_PREFERENCES = 20_000

/** The user's preferences, as markdown; empty at first. */
export async function fetchPreferences(): Promise<string> {
  return ((await (await send('GET', '/api/preferences')).json()) as { text: string }).text
}

export async function savePreferences(text: string): Promise<void> {
  await send('PUT', '/api/preferences', { json: { text } })
}

/** An app, such as Claude, that can use the user's recipes, preferences, meal plan, groceries and food log. */
export type ConnectedApp = { id: string; name: string; connected_at: string; last_used_at: string }

/** `mcp_url` is the address to give to Claude. */
export type ConnectedApps = { mcp_url: string; apps: ConnectedApp[] }

export async function fetchConnectedApps(): Promise<ConnectedApps> {
  return (await send('GET', '/api/connected-apps')).json()
}

export async function disconnectApp(id: string): Promise<void> {
  await send('DELETE', `/api/connected-apps/${id}`)
}

/** An app that asks to be connected. */
export type AskingApp = {
  /** What it calls itself; nobody checks that. */
  name: string
  /** The site the browser goes back to. */
  return_host: string
  on_this_computer: boolean
}

/** Who sent the user here with this request. Throws NotFoundError when it is too old or made up. */
export async function fetchAskingApp(request: string): Promise<AskingApp> {
  return (await send('GET', `/api/connect?${new URLSearchParams({ request })}`)).json()
}

/** Answers the app; returns the address that takes the answer back to it. */
export async function answerApp(request: string, allow: boolean): Promise<string> {
  const response = await send('POST', '/api/connect', { json: { request, allow } })
  return ((await response.json()) as { url: string }).url
}

export async function signOut(): Promise<void> {
  const response = await fetch('/api/auth/logout', { method: 'POST' })
  if (!response.ok) throw new Error(`Sign-out failed (${response.status})`)
}

// Codes the backend puts in /?auth_error=… when it refuses a sign-in.
const AUTH_ERRORS: Record<string, string> = {
  not_invited: "CEPI is invite-only for now, and this Google account isn't on the list.",
  unverified: "This Google account's email address isn't verified, so CEPI can't sign you in.",
  state: 'That sign-in expired or was started in another window. Please try again.',
  cancelled: 'Sign-in was cancelled.',
  google: "Signing in with Google didn't work. Please try again.",
  not_configured: "Google sign-in isn't set up in this environment yet.",
  conflict: 'This email address already belongs to another CEPI account.',
}

export function authErrorMessage(code: string): string {
  return AUTH_ERRORS[code] ?? 'Sign-in failed. Please try again.'
}
