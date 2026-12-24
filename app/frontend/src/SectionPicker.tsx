import { SECTIONS, type Section } from './api'
import Icon from './Icon'
import { SECTION_ICONS } from './section-icons'
import { useTexts } from './texts'

type Props = {
  /** The id of the text that says what is chosen here. */
  labelledBy: string
  /** Null when nobody knows yet. */
  value: Section | null
  onChoose: (section: Section) => void
}

/** The sections of a shop, to choose one with a tap. */
export default function SectionPicker({ labelledBy, value, onChoose }: Props) {
  const t = useTexts()
  return (
    <div className="section-picker" role="group" aria-labelledby={labelledBy}>
      {SECTIONS.map((section) => (
        <button key={section} type="button" aria-pressed={section === value} onClick={() => onChoose(section)}>
          <Icon name={SECTION_ICONS[section]} />
          {t.shortSections[section]}
        </button>
      ))}
    </div>
  )
}
