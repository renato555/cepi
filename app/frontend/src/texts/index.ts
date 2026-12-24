// Everything the app says, in each language. The Croatian texts have the type of the English ones, so one that is
// missing fails the build. A text with something filled in is a function; one with a link in it gets the link's maker.

import { useLanguage, type Language } from '../language'
import { en, type Texts } from './en'
import { hr } from './hr'

export type { Texts }

export const TEXTS: Record<Language, Texts> = { en, hr }

/** The texts in the language the app is in. */
export const useTexts = (): Texts => TEXTS[useLanguage()]
