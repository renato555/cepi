// Calls to the CEPI API. Same origin: in development Vite proxies /api to the backend, and the
// session cookie (HttpOnly) rides along on its own.

export type User = {
  id: string
  email: string
  name: string | null
  picture_url: string | null
}

export const SIGN_IN_URL = '/api/auth/google/login'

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
  description: string
  servings: number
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

/** One ingredient line. Fields the line doesn't have are left out; `text` is what the user reads. */
export type IngredientLine = {
  text: string
  /** The part of `text` that holds the amount, exactly as written; present when `amount` is. */
  quantity?: string
  item?: string
  amount?: number
  /** Only for ranges ("200–250g"). */
  amount_max?: number
  unit?: string
  optional: boolean
}

/** A named group of ingredient lines, e.g. "For the sauce". */
export type IngredientGroup = { group: string; items: IngredientLine[] }

/** One recipe in full. */
export type RecipeDetail = {
  id: string
  slug: string
  title: string
  description: string
  servings: number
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
