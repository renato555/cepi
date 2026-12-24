import { InvalidFormError, NotFoundError, RefusedError, SignedOutError, UnreachableError, ApiError } from './api'
import type { Texts } from './texts'

/** Why something didn't work, to read. `gone` is for what isn't there (any more). */
export function describeProblem(t: Texts, error: unknown, gone = t.problems.gone): string {
  if (error instanceof SignedOutError) return t.problems.signedOut
  if (error instanceof NotFoundError) return gone
  if (error instanceof InvalidFormError) return t.problems.invalid
  if (error instanceof RefusedError) {
    const text = (t.refusals as Record<string, ((values: Record<string, unknown>) => string) | undefined>)[error.code]
    return text ? text(error.values) : t.problems.wentWrong(null)
  }
  if (error instanceof ApiError) return t.problems.wentWrong(error.status)
  if (error instanceof UnreachableError) return error.status === null ? t.problems.unreachable : t.problems.wentWrong(error.status)
  return t.problems.wentWrong(null)
}

/** Why a sign-in was refused; null when none was. */
export function describeAuthError(t: Texts, code: string | null): string | null {
  if (code === null) return null
  return (t.authErrors as Record<string, string | undefined>)[code] ?? t.authErrors.other
}
