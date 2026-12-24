import { useEffect, useId, useState, type InputHTMLAttributes, type KeyboardEvent, type Ref } from 'react'
import { plain } from './names'
import { useTexts } from './texts'

const SHOWN = 7

type Props = Omit<InputHTMLAttributes<HTMLInputElement>, 'value' | 'onChange' | 'list'> & {
  ref?: Ref<HTMLInputElement>
  value: string
  suggestions: string[]
  /** Suggests as soon as someone is in the field, not only once they type. */
  atOnce?: boolean
  onChange: (value: string) => void
}

/** A text field that suggests what is known already. Anything else can be typed too. */
export default function Combobox({
  value,
  suggestions,
  atOnce = false,
  onChange,
  ...input
}: Props) {
  const t = useTexts()
  const listId = useId()
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(-1)

  const typed = value.trim().toLowerCase()
  const wanted = plain(typed)
  // "cesnjak" still suggests "češnjak"; only what is typed exactly has nothing to add.
  const matches = suggestions.filter((name) => plain(name).includes(wanted) && name.toLowerCase() !== typed)
  // What starts with the typed text comes first.
  const starts = (name: string) => (plain(name).startsWith(wanted) ? 0 : 1)
  const shown = open ? matches.sort((a, b) => starts(a) - starts(b)).slice(0, SHOWN) : []
  const activeId = shown[active] ? `${listId}-${active}` : undefined

  useEffect(() => {
    if (activeId) document.getElementById(activeId)?.scrollIntoView?.({ block: 'nearest' })
  }, [activeId])

  function show(now: boolean) {
    setOpen(now)
    setActive(-1)
  }

  function choose(name: string) {
    onChange(name)
    show(false)
  }

  function handleKeyDown(event: KeyboardEvent) {
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault()
      setOpen(true)
      const count = shown.length || Math.min(matches.length, SHOWN)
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
          aria-label={t.suggestions}
          // Before the field loses the keyboard.
          onPointerDown={(event) => event.preventDefault()}
          onMouseDown={(event) => event.preventDefault()}
        >
          {shown.map((name, index) => (
            <li
              key={name}
              id={`${listId}-${index}`}
              role="option"
              aria-selected={index === active}
              onClick={() => choose(name)}
            >
              {name}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
