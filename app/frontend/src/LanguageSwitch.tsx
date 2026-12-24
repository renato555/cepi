import { LANGUAGE_NAMES, LANGUAGES, setLanguage, useLanguage } from './language'

/** For visitors: shows everything in the other language. It says so in that language. */
export default function LanguageSwitch() {
  const language = useLanguage()
  const other = LANGUAGES.find((each) => each !== language)!
  return (
    <button
      type="button"
      className="language-switch"
      lang={other}
      aria-label={LANGUAGE_NAMES[other]}
      onClick={() => setLanguage(other)}
    >
      {/* One of the two, by the width of the page (CSS). */}
      <span className="language-code">{other.toUpperCase()}</span>
      <span className="language-name">{LANGUAGE_NAMES[other]}</span>
    </button>
  )
}
