// Calls to the CEPI API. Same origin: in development Vite proxies /api to the backend, and the
// session cookie (HttpOnly) rides along on its own.

import { currentLanguage, type Language } from './language'

export type User = {
  id: string
  email: string
  name: string | null
  picture_url: string | null
  language: Language
}

export const SIGN_IN_URL = '/api/auth/google/login'

/** The home page's own address, for someone who is signed in: `/` leads them to their recipes. */
export const HOME_PAGE = '/home'

/** The sign-in that comes back to the page that is open now; from the home page it leads to the recipes. A new account gets the language the page is in. */
export function signInUrl(): string {
  const params = new URLSearchParams()
  const page = window.location.pathname + window.location.search
  if (page !== '/' && window.location.pathname !== HOME_PAGE) params.set('next', page)
  if (currentLanguage() !== 'en') params.set('language', currentLanguage())
  return params.size > 0 ? `${SIGN_IN_URL}?${params}` : SIGN_IN_URL
}

/** The signed-in user, or null when nobody is signed in. Throws if the API can't be reached. */
export async function fetchMe(): Promise<User | null> {
  const response = await reach('/api/me')
  if (response.status === 401) return null
  if (!response.ok) throw new ApiError(response.status)
  return (await response.json()) as User
}

/** The four values: calories in kcal, the rest in grams. */
export type Nutrient = 'calories' | 'protein' | 'carbs' | 'fat'
export type Nutrition = Record<Nutrient, number>
/** Null is a value that isn't known, or isn't filled in. */
export type SomeNutrition = Record<Nutrient, number | null>

/** What one serving of a recipe contains, estimated. */
export type RecipeNutrition = Nutrition & {
  /** The ingredients or servings changed since: it may no longer match. */
  outdated: boolean
}

/** What every card of a recipe says. */
export type PublicCard = {
  /** The last part of its page's address (`recipePage`). */
  address: string
  /** The one it is written in. */
  language: Language
  title: string
  /** Empty when the recipe has none. */
  description: string
  servings: number
  prep_minutes: number
  cook_minutes: number
  /** The meals it suits, in the order of a day; empty when nobody said. */
  meals: MealLabel[]
  /** Same-origin URL of the photo, or null when the recipe has none. */
  image_url: string | null
  /** Null when the recipe has none. */
  nutrition: RecipeNutrition | null
}

/** One recipe as the gallery shows it. */
export type RecipeCard = PublicCard & {
  id: string
  mine: boolean
  /** Whose recipe it is; their email address when CEPI has no name. */
  owner_name: string
}

export const recipePage = (address: string) => `/recipes/${encodeURIComponent(address)}`

// The errors don't have texts to show: `describeProblem` writes those, in the language the app is in.

/** Thrown when the API says nobody is signed in (e.g. the session expired in another tab). */
export class SignedOutError extends Error {
  constructor() {
    super('Not signed in')
  }
}

/** Thrown when the API answers with something it shouldn't. */
export class ApiError extends Error {
  status: number
  constructor(status: number) {
    super(`API answered ${status}`)
    this.status = status
  }
}

/** Thrown when there is no answer from CEPI, or none that is its own: the request can be sent again later. */
export class UnreachableError extends Error {
  /** Null without any answer. */
  status: number | null
  constructor(status: number | null = null) {
    super(status === null ? 'No answer' : `API answered ${status}`)
    this.status = status
  }
}

async function reach(url: string, init?: RequestInit): Promise<Response> {
  try {
    return await (init ? fetch(url, init) : fetch(url))
  } catch {
    throw new UnreachableError()
  }
}

async function load<T>(url: string): Promise<T> {
  const response = await reach(url)
  if (response.status === 401) throw new SignedOutError()
  if (response.status === 404) throw new NotFoundError()
  if (!response.ok) throw new ApiError(response.status)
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
  /** Why the last try failed. */
  problem: 'refused' | 'unavailable' | 'failed' | 'interrupted' | null
  /** How many the user can still generate this month. */
  left: number
  per_month: number
  /** The day from which there are new ones: "2027-01-01". */
  new_on: string
}

/** What a recipe says, in full. */
export type RecipeInFull = {
  /** The one it is written in. */
  language: Language
  title: string
  /** Empty when the recipe has none. */
  description: string
  servings: number
  prep_minutes: number
  cook_minutes: number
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
  language: Language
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
    super('Invalid')
    this.problems = problems
  }
}

/** What the API says when it doesn't do something. */
type Refusal = { code: string; values: Record<string, unknown> }

/** Thrown when the API refuses a photo, making one, an email address, or a change to the groceries. */
export class RefusedError extends Error {
  /** Why: a key of `refusals` in the texts. */
  code: string
  values: Record<string, unknown>
  constructor({ code, values }: Refusal) {
    super(code)
    this.code = code
    this.values = values
  }
}

const isRefusal = (detail: unknown): detail is Refusal =>
  typeof detail === 'object' && detail !== null && 'code' in detail && 'values' in detail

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
  const response = await reach(url, init)
  if (response.status === 401) throw new SignedOutError()
  if (response.status === 404) throw new NotFoundError()
  if (response.status === 422) {
    const { detail } = (await response.json()) as { detail: Problem[] | Refusal }
    if (isRefusal(detail)) throw new RefusedError(detail)
    throw new InvalidFormError(detail.map((problem) => ({ ...problem, loc: problem.loc.slice(1) })))
  }
  if (response.status === 409 || response.status === 429 || response.status === 503) {
    const answer = (await response.json().catch(() => null)) as { detail?: unknown } | null
    if (isRefusal(answer?.detail)) throw new RefusedError(answer.detail)
  }
  if (response.status >= 500) throw new UnreachableError(response.status)
  if (!response.ok) throw new ApiError(response.status)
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
export const fetchIngredientItems = () => load<string[]>('/api/ingredient-items')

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

const sharedUrl = (token: string) => `/api/shared/${encodeURIComponent(token)}`

/** The recipe behind a public link; nobody needs to be signed in. */
export const fetchSharedRecipe = (token: string) => load<RecipeInFull>(sharedUrl(token))

/** Saves the recipe behind a public link as the signed-in user's own; returns the copy. */
export async function copySharedRecipe(token: string): Promise<RecipeDetail> {
  return (await send('POST', `${sharedUrl(token)}/copy`)).json()
}

// --- public recipes, for anyone -------------------------------------------------------------------

/** What it says doesn't include whose it is. */
export type PublicRecipe = Omit<RecipeInFull, 'owner_name'> & { address: string; meals: MealLabel[] }

export const publicPage = (address: string) => `/recipes/public/${encodeURIComponent(address)}`
const publicUrl = (address: string) => `/api/public/${encodeURIComponent(address)}`

/** The list of them on the Recipes page. */
export const PUBLIC_LIST = '/recipes?public'

/** Each dish once, in the user's language; the newest first. */
export const fetchPublic = () => load<PublicCard[]>('/api/public')
export const fetchPublicRecipe = (address: string) => load<PublicRecipe>(publicUrl(address))

/** Saves it as the signed-in user's own; returns the copy. */
export async function copyPublicRecipe(address: string): Promise<RecipeDetail> {
  return (await send('POST', `${publicUrl(address)}/copy`)).json()
}

// --- household ------------------------------------------------------------------------------------

/** The user's household; someone alone is its only member. */
export type Household = {
  /** The user comes first. `name` is the email address when CEPI has no name. */
  members: { id: string; name: string; me: boolean; picture_url: string | null }[]
  /** Not answered yet. */
  invitations: { id: string; email: string; invited_by: string }[]
  /** The unused links into it, the newest first. */
  links: (OpenLink & { made_by: string })[]
}

/** An invite link that nobody has used yet. CEPI can't show the link itself again. */
export type OpenLink = { id: string; created_at: string; expires_at: string }

const household = async (method: string, path = '', body?: { json: unknown }): Promise<Household> =>
  (await send(method, `/api/household${path}`, body)).json()

export const fetchHousehold = () => household('GET')
/** A link that lets one person into CEPI and invites them to the household. */
export async function makeHouseholdLink(): Promise<{ link: string; household: Household }> {
  return (await send('POST', '/api/household/links')).json()
}
export const cancelHouseholdLink = (id: string) => household('DELETE', `/links/${id}`)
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

/** Returns the household the user is in from now on. Their own groceries are gone then. */
export async function acceptInvitation(id: string): Promise<Household> {
  return (await send('POST', `/api/invitations/${id}/accept`)).json()
}

export async function declineInvitation(id: string): Promise<void> {
  await send('DELETE', `/api/invitations/${id}`)
}

// --- invite links ---------------------------------------------------------------------------------

/** The user's unused links into CEPI, the newest first; not those into the household. */
export const fetchInviteLinks = () => load<OpenLink[]>('/api/invite-links')

/** A link that lets one person into CEPI. */
export async function makeInviteLink(): Promise<{ link: string; links: OpenLink[] }> {
  return (await send('POST', '/api/invite-links')).json()
}

export async function cancelInviteLink(id: string): Promise<OpenLink[]> {
  return (await send('DELETE', `/api/invite-links/${id}`)).json()
}

/** What an invite link is, for whoever opens it. */
export type LinkInfo = {
  /** Whether it is also for a household. */
  household: boolean
  invited_by: string | null
  /** Whether it is for whoever asks, or why not. */
  state: 'open' | 'own' | 'member' | 'has_access'
}

/** Doesn't use the link. */
export async function lookAtLink(token: string): Promise<LinkInfo> {
  return (await send('POST', '/api/invite-links/look', { json: { token } })).json()
}

/** Uses a household's link; returns the page that has its invitation. */
export async function takeHouseholdLink(token: string): Promise<string> {
  return ((await (await send('POST', '/api/invite-links/use', { json: { token } })).json()) as { page: string }).page
}

// --- meals ------------------------------------------------------------------------------------------

/** In the order of a day. */
export const MEAL_LABELS = ['breakfast', 'lunch', 'dinner', 'snack'] as const
export type MealLabel = (typeof MEAL_LABELS)[number]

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
  'personal care',
  'baby and pets',
  'other',
] as const
export type Section = (typeof SECTIONS)[number]

export type Amount = { amount: number; unit: string }

/** Something the household has to buy, or has just ticked off. Its name is there once. */
export type Grocery = {
  id: string
  name: string
  /** Otherwise it was ticked off a short while ago. */
  to_buy: boolean
  /** How much to buy, one per unit; empty when nobody said, and once it is ticked off. */
  amounts: Amount[]
  /** For what was ticked off, `amounts` as they were; null for what is to buy. */
  bought: Amount[] | null
  /** Empty when there is none. */
  note: string
  section: Section
  /** False when it is in "other" only because CEPI doesn't know the item. */
  section_known: boolean
  /** Goes up when more is needed: a tick from before doesn't count then. */
  version: number
}

/** Something the household always wants to have, whether or not it is to buy now. */
export type UsualItem = { name: string; section: Section; section_known: boolean }

/** What an item may have at most (the backend's `ToBuy`). */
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
  change?: GroceryChange[]
  remove?: string[]
  /** Names that become usual, and that aren't any more; that doesn't change the items. */
  usual?: string[]
  not_usual?: string[]
}

/** Both by section and name. */
export type AllGroceries = { items: Grocery[]; usual: UsualItem[] }

/** The groceries after a change. */
export type ChangedGroceries = AllGroceries & {
  /** For `restoreGrocery`, for a while. */
  removed: { id: string; name: string }[]
  /** Items to change, remove or take off what is usual that aren't there. */
  not_found: string[]
}

/** How long to wait for an answer in a shop with a bad connection. */
const SHOP_TIMEOUT = 15_000

const groceries = async (method: string, path = '', json?: unknown, timeout?: number): Promise<AllGroceries> => {
  const response = await send(method, `/api/groceries${path}`, json === undefined ? undefined : { json }, timeout)
  return (await response.json()) as AllGroceries
}

/** What the household has to buy and usually has. */
export const fetchGroceries = () => groceries('GET', '', undefined, SHOP_TIMEOUT)

export async function changeGroceries(changes: GroceryChanges): Promise<ChangedGroceries> {
  return (await send('PATCH', '/api/groceries', { json: changes })).json()
}

/** Brings back an item that was just removed. */
export const restoreGrocery = (id: string) => groceries('POST', `/removed/${id}/restore`)

export type Tick = { id: string; version: number; ticked: boolean }

/** Ticks may be sent late, and twice. */
export const sendTicks = (ticks: Tick[]) => groceries('POST', '/ticks', { ticks }, SHOP_TIMEOUT)

/** An item that a recipe needs. */
export type Need = {
  name: string
  amounts: Amount[]
  optional: boolean
  /** The household left it out the last time: it probably has it. */
  left_out: boolean
}

/** What a member chose; anything else is added unless it was left out last time or is optional. */
export type Picks = Record<'take' | 'leave', { name: string; optional: boolean }[]>

export const MAX_SERVINGS_TO_COOK = 100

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

/** The app's for this account, and what the AI assistant writes recipes in. */
export async function saveLanguage(language: Language): Promise<void> {
  await send('PUT', '/api/me/language', { json: { language } })
}

/** The user's preferences, as markdown; empty at first. */
export async function fetchPreferences(): Promise<string> {
  return ((await (await send('GET', '/api/preferences')).json()) as { text: string }).text
}

export async function savePreferences(text: string): Promise<void> {
  await send('PUT', '/api/preferences', { json: { text } })
}

/** An app, such as Claude or ChatGPT, that can use the user's recipes, preferences and groceries. */
export type ConnectedApp = { id: string; name: string; connected_at: string; last_used_at: string }

/** `mcp_url` is the address to give to the AI app. */
export type ConnectedApps = { mcp_url: string; apps: ConnectedApp[] }

export async function fetchConnectedApps(): Promise<ConnectedApps> {
  return (await send('GET', '/api/connected-apps')).json()
}

export async function disconnectApp(id: string): Promise<void> {
  await send('DELETE', `/api/connected-apps/${id}`)
}

/** An app that asks to be connected. */
export type AskingApp = {
  /** What it calls itself; nobody checks that. Empty when it didn't say. */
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

/** Whom to write to about one's data, or null when nobody said. For visitors too. */
export const fetchContact = async () => (await load<{ email: string | null }>('/api/contact')).email

/** Deletes the user's account and all that is theirs. */
export async function deleteAccount(): Promise<void> {
  await send('DELETE', '/api/me')
}

export async function signOut(): Promise<void> {
  const response = await reach('/api/auth/logout', { method: 'POST' })
  if (!response.ok) throw new ApiError(response.status)
}
