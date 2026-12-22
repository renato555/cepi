import { useEffect, useId, useState, type InputHTMLAttributes, type KeyboardEvent, type Ref } from 'react'

const SHOWN = 7

/** Something to choose. A plain text is only its name. */
export type Suggestion = {
  /** What the field says once it is chosen. */
  name: string
  /** Why it is here, or what it is. */
  hint?: string
  /** Its photo; null for an empty plate. Left out where nothing has a picture. */
  image?: string | null
}

type Props<S> = Omit<InputHTMLAttributes<HTMLInputElement>, 'value' | 'onChange' | 'list'> & {
  ref?: Ref<HTMLInputElement>
  value: string
  suggestions: S[]
  /** Suggests as soon as someone is in the field, not only once they type. */
  atOnce?: boolean
  /** How many it shows at most; what doesn't fit is scrolled to. */
  most?: number
  onChange: (value: string) => void
  /** Called instead of `onChange` when a suggestion is chosen, for what else it says. */
  onChoose?: (suggestion: S) => void
}

/** A text field that suggests what is known already. Anything else can be typed too. */
export default function Combobox<S extends string | Suggestion>({
  value,
  suggestions,
  atOnce = false,
  most = SHOWN,
  onChange,
  onChoose,
  ...input
}: Props<S>) {
  const listId = useId()
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(-1)

  const wanted = value.trim().toLowerCase()
  const all = suggestions.map((from) => {
    const suggestion: Suggestion = typeof from === 'string' ? { name: from } : from
    return { from, ...suggestion }
  })
  // Choosing what is typed already only does something when there is more to it than the name.
  const matches = all.filter(
    ({ name }) => name.toLowerCase().includes(wanted) && (onChoose || name.toLowerCase() !== wanted),
  )
  // What starts with the typed text comes first.
  const starts = ({ name }: Suggestion) => (name.toLowerCase().startsWith(wanted) ? 0 : 1)
  const shown = open ? matches.sort((a, b) => starts(a) - starts(b)).slice(0, most) : []
  const activeId = shown[active] ? `${listId}-${active}` : undefined

  useEffect(() => {
    if (activeId) document.getElementById(activeId)?.scrollIntoView?.({ block: 'nearest' })
  }, [activeId])

  function show(now: boolean) {
    setOpen(now)
    setActive(-1)
  }

  function choose({ from, name }: (typeof all)[number]) {
    if (onChoose) onChoose(from)
    else onChange(name)
    show(false)
  }

  function handleKeyDown(event: KeyboardEvent) {
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault()
      setOpen(true)
      const count = shown.length || Math.min(matches.length, most)
      const next = active === -1 && event.key === 'ArrowUp' ? count - 1 : active + (event.key === 'ArrowDown' ? 1 : -1)
      setActive(count === 0 ? -1 : (next + count) % count)
    } else if (event.key === 'Enter' && shown[active]) {
      event.preventDefault()
      choose(shown[active])
    } else if (event.key === 'Escape' && shown.length > 0) {
      // Not the dialog around it.
      event.preventDefault()
      event.stopPropagation()
      show(false)
    }
  }

  return (
    <div className="combobox">
      <input
        {...input}
        role="combobox"
        autoComplete="off"
        aria-autocomplete="list"
        aria-expanded={shown.length > 0}
        aria-controls={shown.length > 0 ? listId : undefined}
        aria-activedescendant={activeId}
        value={value}
        onChange={(event) => {
          onChange(event.target.value)
          show(atOnce || event.target.value.trim() !== '')
        }}
        onKeyDown={handleKeyDown}
        onFocus={() => atOnce && show(true)}
        // After choosing or Escape the field still has the focus.
        onClick={() => atOnce && !open && show(true)}
        onBlur={() => show(false)}
      />
      {shown.length > 0 && (
        <ul
          className="combobox-list"
          id={listId}
          role="listbox"
          aria-label="Suggestions"
          // Before the field loses the keyboard.
          onPointerDown={(event) => event.preventDefault()}
          onMouseDown={(event) => event.preventDefault()}
        >
          {shown.map((suggestion, index) => {
            const { name, hint, image } = suggestion
            return (
              <li
                key={`${index} ${name}`}
                id={`${listId}-${index}`}
                role="option"
                aria-selected={index === active}
                onClick={() => choose(suggestion)}
              >
                {image && <img src={image} alt="" />}
                {image === null && <span className="plate" aria-hidden="true" />}
                {hint ? (
                  <span>
                    {name} <span className="hint">{hint}</span>
                  </span>
                ) : (
                  name
                )}
              </li>
            )
          })}
        </ul>
      )}
    </div>
  )
}
