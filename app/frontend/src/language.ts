// The language the app is in. For someone who is signed in it is their account's, for a visitor the one they chose, or
// else the first of their browser's that CEPI speaks. The texts are in `texts/`. See docs/plans/languages.md.

import { useSyncExternalStore } from 'react'

/** The backend's (`language.LANGUAGES`). */
export const LANGUAGES = ['en', 'hr'] as const
export type Language = (typeof LANGUAGES)[number]

/** Each in its own language, so that everyone finds theirs. */
export const LANGUAGE_NAMES: Record<Language, string> = { en: 'English', hr: 'Hrvatski' }

const COOKIE = 'cepi_language'
const YEAR = 365 * 24 * 60 * 60

const isLanguage = (text: string | undefined): text is Language => LANGUAGES.some((each) => each === text)

let language: Language = 'en'
const listeners = new Set<() => void>()

/** For what isn't a component; those use `useLanguage`, or `useTexts`. */
export const currentLanguage = () => language

function show(next: Language) {
  language = next
  document.documentElement.lang = next
  for (const listener of listeners) listener()
}

/** Shows the app in this language at once, and remembers it in this browser. */
export function setLanguage(next: Language) {
  document.cookie = `${COOKIE}=${next}; path=/; max-age=${YEAR}; samesite=lax`
  if (next !== language) show(next)
}

/** The one to start with, before anyone is known to be signed in. */
function preferred(): Language {
  const remembered = document.cookie
    .split('; ')
    .find((each) => each.startsWith(`${COOKIE}=`))
    ?.slice(COOKIE.length + 1)
  if (isLanguage(remembered)) return remembered
  // "hr-HR" is "hr".
  const spoken = navigator.languages.map((each) => each.toLowerCase().split('-')[0])
  return spoken.find(isLanguage) ?? 'en'
}

/** Before anything shows. */
export const startLanguage = () => show(preferred())

function subscribe(listener: () => void) {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

export const useLanguage = (): Language => useSyncExternalStore(subscribe, currentLanguage)
