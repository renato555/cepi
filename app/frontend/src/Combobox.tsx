import { useId, useState, type InputHTMLAttributes, type KeyboardEvent, type Ref } from 'react'

const SHOWN = 7

type Props = Omit<InputHTMLAttributes<HTMLInputElement>, 'value' | 'onChange' | 'list'> & {
  ref?: Ref<HTMLInputElement>
  value: string
  suggestions: string[]
  onChange: (value: string) => void
}

/** A text field that suggests what is known already. Anything else can be typed too. */
export default function Combobox({ value, suggestions, onChange, ...input }: Props) {
  const listId = useId()
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(-1)

  const wanted = value.trim().toLowerCase()
  const matches = suggestions.filter((each) => each.toLowerCase().includes(wanted) && each.toLowerCase() !== wanted)
  // What starts with the typed text comes first.
  const starts = (text: string) => (text.toLowerCase().startsWith(wanted) ? 0 : 1)
  const shown = open ? matches.sort((a, b) => starts(a) - starts(b)).slice(0, SHOWN) : []

  function choose(suggestion: string) {
    onChange(suggestion)
    setOpen(false)
    setActive(-1)
  }

  function handleKeyDown(event: KeyboardEvent) {
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault()
      setOpen(true)
      const count = shown.length || Math.min(matches.length, SHOWN)
      const next = active + (event.key === 'ArrowDown' ? 1 : -1)
      setActive(count === 0 ? -1 : (next + count) % count)
    } else if (event.key === 'Enter' && shown[active]) {
      event.preventDefault()
      choose(shown[active])
    } else if (event.key === 'Escape' && shown.length > 0) {
      // Not the dialog around it.
      event.preventDefault()
      event.stopPropagation()
      setOpen(false)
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
        aria-activedescendant={shown[active] ? `${listId}-${active}` : undefined}
        value={value}
        onChange={(event) => {
          onChange(event.target.value)
          setOpen(event.target.value.trim() !== '')
          setActive(-1)
        }}
        onKeyDown={handleKeyDown}
        onBlur={() => setOpen(false)}
      />
      {shown.length > 0 && (
        <ul className="combobox-list" id={listId} role="listbox" aria-label="Suggestions">
          {shown.map((suggestion, index) => (
            <li
              key={suggestion}
              id={`${listId}-${index}`}
              role="option"
              aria-selected={index === active}
              // Before the field loses the keyboard.
              onPointerDown={(event) => event.preventDefault()}
              onClick={() => choose(suggestion)}
            >
              {suggestion}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
