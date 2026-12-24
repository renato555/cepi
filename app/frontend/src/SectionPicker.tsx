import { SECTIONS, type Section } from './api'
import Icon from './Icon'
import { SECTION_ICONS, SHORT_SECTION_NAMES } from './section-names'

type Props = {
  /** The id of the text that says what is chosen here. */
  labelledBy: string
  /** Null when nobody knows yet. */
  value: Section | null
  onChoose: (section: Section) => void
}

/** The sections of a shop, to choose one with a tap. */
export default function SectionPicker({ labelledBy, value, onChoose }: Props) {
  return (
    <div className="section-picker" role="group" aria-labelledby={labelledBy}>
      {SECTIONS.map((section) => (
        <button key={section} type="button" aria-pressed={section === value} onClick={() => onChoose(section)}>
          <Icon name={SECTION_ICONS[section]} />
          {SHORT_SECTION_NAMES[section]}
        </button>
      ))}
    </div>
  )
}
