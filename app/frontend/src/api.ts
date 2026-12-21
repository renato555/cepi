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

/** One recipe as the gallery shows it. Times read like "1 hr 15 min". */
export type RecipeCard = {
  id: string
  slug: string
  title: string
  /** Empty when the recipe has none. */
  description: string
  servings: number
  prep_minutes: number
  cook_minutes: number
  prep_time: string
  cook_time: string
  total_time: string
  /** Same-origin URL of the photo, or null when the recipe has none. */
  image_url: string | null
}

/** Thrown when the API says nobody is signed in (e.g. the session expired in another tab). */
export class SignedOutError extends Error {
  constructor() {
    super('Not signed in')
  }
}

/** The signed-in user's recipes, sorted by title. */
export async function fetchRecipes(): Promise<RecipeCard[]> {
  const response = await fetch('/api/recipes')
  if (response.status === 401) throw new SignedOutError()
  if (!response.ok) throw new Error(`API answered ${response.status}`)
  return (await response.json()) as RecipeCard[]
}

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

/** One recipe in full. */
export type RecipeDetail = {
  id: string
  slug: string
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
}

/** Thrown when the recipe doesn't exist or belongs to someone else (the API doesn't say which). */
export class NotFoundError extends Error {
  constructor() {
    super('Not found')
  }
}

/** One of the signed-in user's recipes, by slug. */
export async function fetchRecipe(slug: string): Promise<RecipeDetail> {
  const response = await fetch(`/api/recipes/${encodeURIComponent(slug)}`)
  if (response.status === 401) throw new SignedOutError()
  if (response.status === 404) throw new NotFoundError()
  if (!response.ok) throw new Error(`API answered ${response.status}`)
  return (await response.json()) as RecipeDetail
}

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
}

/** One thing the API found wrong; `loc` is the path to the field. */
export type Problem = { loc: (string | number)[]; type: string; msg: string; ctx?: Record<string, unknown> }

/** Thrown when the API refuses a recipe. */
export class InvalidRecipeError extends Error {
  problems: Problem[]
  constructor(problems: Problem[]) {
    super('The recipe has problems')
    this.problems = problems
  }
}

/** Thrown when the API refuses a photo; the message is for the user. */
export class PhotoRefusedError extends Error {}

async function send(method: string, url: string, body?: { json: unknown } | { file: Blob }): Promise<Response> {
  const init: RequestInit = { method }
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
    throw new Error("CEPI can't be reached. Check your connection and try again.")
  }
  if (response.status === 401) throw new SignedOutError()
  if (response.status === 404) throw new NotFoundError()
  if (response.status === 422) {
    const { detail } = (await response.json()) as { detail: Problem[] | string }
    if (typeof detail === 'string') throw new PhotoRefusedError(detail)
    throw new InvalidRecipeError(detail.map((problem) => ({ ...problem, loc: problem.loc.slice(1) })))
  }
  if (!response.ok) throw new Error(`Something went wrong (the API answered ${response.status}). Try again.`)
  return response
}

/** Replaces the recipe's whole content; its slug and photo stay. */
export async function updateRecipe(id: string, content: RecipeContent): Promise<RecipeDetail> {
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

/** The item names in the user's recipes, to suggest while typing. */
export async function fetchIngredientItems(): Promise<string[]> {
  const response = await fetch('/api/ingredient-items')
  if (!response.ok) throw new Error(`API answered ${response.status}`)
  return (await response.json()) as string[]
}

// --- settings -------------------------------------------------------------------------------------

/** What `text` in the preferences may have at most (the backend's `PreferencesText`). */
export const MAX_PREFERENCES = 20_000

/** The user's food preferences, as markdown; empty at first. */
export async function fetchPreferences(): Promise<string> {
  return ((await (await send('GET', '/api/preferences')).json()) as { text: string }).text
}

export async function savePreferences(text: string): Promise<void> {
  await send('PUT', '/api/preferences', { json: { text } })
}

/** An app, such as Claude, that can use the user's recipes and preferences. */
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
