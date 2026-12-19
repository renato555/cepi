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
