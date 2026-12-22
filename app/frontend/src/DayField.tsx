import { useState, type KeyboardEvent } from 'react'
import { addDays, isDay, mondayOf, today, writeDay, writeMonth, writeWeekday } from './days'
import Field from './Field'
import Icon from './Icon'

type Props = {
  id: string
  value: string
  problem?: string
  /** Offers the seven days from today on to tap. */
  coming?: boolean
  onChange: (day: string) => void
}

/** A day, typed or chosen in a calendar that opens under the field. */
export default function DayField({ id, value, problem, coming = false, onChange }: Props) {
  const [open, setOpen] = useState(false)
  const wrong = isDay(value) ? problem : 'Choose a day.'
  return (
    <>
      {coming && (
        <div className="day-chips" role="group" aria-label="The coming days">
          {Array.from({ length: 7 }, (_, index) => addDays(today(), index)).map((day) => (
            <button
              type="button"
              key={day}
              aria-pressed={day === value}
              aria-label={`Choose ${writeDay(day)}`}
              onClick={() => onChange(day)}
            >
              <span>{writeWeekday(day)}</span>
              {Number(day.slice(8))}
            </button>
          ))}
        </div>
      )}
      <Field id={id} label="Day" problem={wrong}>
        <div className="day-field">
          <input id={id} type="date" value={value} onChange={(event) => onChange(event.target.value)} />
          <button
            type="button"
            className="icon-button"
            aria-label={open ? 'Close the calendar' : 'Open the calendar'}
            aria-expanded={open}
            onClick={() => setOpen(!open)}
          >
            <Icon name="plan" />
          </button>
        </div>
      </Field>
      {open && (
        <Calendar
          chosen={isDay(value) ? value : today()}
          onChoose={(day) => {
            onChange(day)
            setOpen(false)
            document.getElementById(id)?.focus()
          }}
        />
      )}
    </>
  )
}

const WEEKDAYS = ['Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa', 'Su']

function Calendar({ chosen, onChoose }: { chosen: string; onChoose: (day: string) => void }) {
  // The day the keyboard is on; its month is what shows.
  const [current, setCurrent] = useState(chosen)
  const month = current.slice(0, 7)
  const first = mondayOf(`${month}-01`)
  const days = Array.from({ length: 42 }, (_, index) => addDays(first, index))
  const weeks = days[35].startsWith(month) ? 6 : 5

  /** The same day of another month, or its first. */
  const turn = (by: number) => setCurrent(`${addDays(`${month}-15`, by * 30).slice(0, 7)}-01`)

  function handleKeyDown(event: KeyboardEvent<HTMLElement>) {
    const by = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 }[event.key]
    if (by === undefined) return
    event.preventDefault()
    const next = addDays(current, by)
    if (!isDay(next)) return
    setCurrent(next)
    const grid = event.currentTarget
    requestAnimationFrame(() => grid.querySelector<HTMLElement>('[tabindex="0"]')?.focus())
  }

  return (
    <div className="calendar" role="group" aria-label="Calendar">
      <div className="calendar-head">
        <button type="button" className="icon-button" aria-label="Previous month" onClick={() => turn(-1)}>
          <Icon name="left" />
        </button>
        <strong aria-live="polite">{writeMonth(current)}</strong>
        <button type="button" className="icon-button" aria-label="Next month" onClick={() => turn(1)}>
          <Icon name="right" />
        </button>
      </div>
      <div className="calendar-days" onKeyDown={handleKeyDown}>
        {WEEKDAYS.map((name) => (
          <span key={name} aria-hidden="true">
            {name}
          </span>
        ))}
        {days.slice(0, weeks * 7).map((day) => (
          <button
            type="button"
            key={day}
            className={day.startsWith(month) ? undefined : 'other-month'}
            tabIndex={day === current ? 0 : -1}
            aria-label={writeDay(day)}
            aria-pressed={day === chosen}
            aria-current={day === today() ? 'date' : undefined}
            onClick={() => onChoose(day)}
          >
            {Number(day.slice(8))}
          </button>
        ))}
      </div>
    </div>
  )
}
