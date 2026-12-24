import { LANGUAGE_NAMES, LANGUAGES, setLanguage, useLanguage } from './language'
import { useTexts } from './texts'

/** For visitors, at the top of every page: a flag for each language. */
export default function LanguageSwitch() {
  const t = useTexts()
  const language = useLanguage()
  return (
    <div className="language-switch" role="group" aria-label={t.settings.language}>
      {LANGUAGES.map((each) => (
        <button
          key={each}
          type="button"
          lang={each}
          title={LANGUAGE_NAMES[each]}
          aria-label={LANGUAGE_NAMES[each]}
          aria-pressed={each === language}
          onClick={() => setLanguage(each)}
        >
          <img src={`/flags/${each}.svg`} alt="" />
        </button>
      ))}
    </div>
  )
}
