import { useEffect, useId, useRef, useState } from 'react'
import { useSearchParams } from 'react-router'
import {
  changeGroceries,
  fetchGrocerySuggestions,
  fetchPlan,
  InvalidFormError,
  MAX_ITEM_NAME,
  MAX_ITEM_NOTE,
  restoreGrocery,
  SECTIONS,
  SignedOutError,
  type Grocery,
  type GroceryChange,
  type NewToBuy,
  type PlannedDay,
  type Section,
  type SuggestedItem,
} from './api'
import AddPlannedDays from './AddPlannedDays'
import Combobox, { type Suggestion } from './Combobox'
import { addDays, today, writeDay, writeWeekday } from './days'
import { mainMeal } from './main-meal'
import { useGroceries } from './groceries-store'
import Icon from './Icon'
import { formatAmount, parseAmount, UNITS, writeAmounts } from './line'
import { asName } from './names'
import { useRecipePhotos } from './recipe-photos'
import { SECTION_NAMES } from './section-names'
import { dayTint, tintStyle, useTint } from './tint'
import { useNeeded, type Needed } from './week-needs'

/** How often the page looks for what the others changed. */
const REFRESH_MS = 10_000

const RELATIVE = new Intl.RelativeTimeFormat('en-GB', { numeric: 'auto' })

/** "today", "5 days ago", "3 weeks ago" */
function howLongAgo(time: string): string {
  const midnight = (date: Date) => new Date(date).setHours(0, 0, 0, 0)
  const days = Math.min(0, Math.round((midnight(new Date(time)) - midnight(new Date())) / 86_400_000))
  if (days > -14) return RELATIVE.format(days, 'day')
  if (days > -60) return RELATIVE.format(Math.ceil(days / 7), 'week')
  return RELATIVE.format(Math.ceil(days / 30), 'month')
}

/** In the address while the page shows what is at home, so that Back and a reload find it again. */
const AT_HOME = 'home'

/** What the user just did that a tap takes back. */
type Undo = { text: string; undo: () => Promise<{ items: Grocery[] }> }

type Props = {
  /** Called when the API says the session has ended. */
  onSignedOut: () => void
}

/**
 * `/groceries`: what the household has to buy, made for a phone in the shop, and what it has at home. Ticking works
 * without a connection.
 */
export default function Groceries({ onSignedOut }: Props) {
  const [store, { items, offline, problem: syncProblem }] = useGroceries()
  const [params, setParams] = useSearchParams()
  const atHome = params.has(AT_HOME)
  const [suggestions, setSuggestions] = useState<SuggestedItem[]>([])
  const [problem, setProblem] = useState<string | null>(null)
  const [done, setDone] = useState<Undo | null>(null)
  const [editing, setEditing] = useState<string | null>(null)
  const [search, setSearch] = useState('')
  const [planning, setPlanning] = useState(false)
  const searchId = useId()
  const [days, setDays] = useState<PlannedDay[] | null>(null)
  const needed = useNeeded(days)
  const photos = useRecipePhotos()

  useEffect(() => {
    document.title = 'Groceries · CEPI'
    return () => {
      document.title = 'CEPI'
    }
  }, [])

  // Again and again while the page is open: the others change them too.
  useEffect(() => {
    const refresh = () => {
      if (document.visibilityState === 'visible') void store.sync()
    }
    refresh()
    const timer = setInterval(refresh, REFRESH_MS)
    document.addEventListener('visibilitychange', refresh)
    window.addEventListener('online', refresh)
    return () => {
      clearInterval(timer)
      document.removeEventListener('visibilitychange', refresh)
      window.removeEventListener('online', refresh)
    }
  }, [store])

  useEffect(() => {
    // Without them, the field just suggests nothing.
    fetchGrocerySuggestions()
      .then(setSuggestions)
      .catch(() => {})
  }, [])

  useEffect(() => {
    // Only says which days need an item: the page works without it.
    fetchPlan(today(), addDays(today(), 6)).then(setDays, () => {})
  }, [])

  /** Makes a change that needs a connection; returns whether it worked. */
  async function run(request: () => Promise<{ items: Grocery[]; not_found?: string[] }>): Promise<boolean> {
    setProblem(null)
    setDone(null)
    try {
      const { not_found = [] } = await store.change(request)
      if (not_found.length === 0) return true
      setProblem(`“${not_found[0]}” isn't there any more.`)
    } catch (error) {
      if (error instanceof SignedOutError) onSignedOut()
      else if (error instanceof InvalidFormError) setProblem("CEPI can't save this. Check what you typed.")
      else setProblem(error instanceof Error ? error.message : String(error))
    }
    return false
  }

  async function remove({ name }: Grocery) {
    setEditing(null)
    let id: string | undefined
    await run(async () => {
      const answer = await changeGroceries({ remove: [name] })
      id = answer.removed[0]?.id
      return answer
    })
    if (id === undefined) return
    const removed = id
    setDone({ text: `Removed “${name}”.`, undo: async () => ({ items: await restoreGrocery(removed) }) })
  }

  async function markUsedUp({ name }: Grocery) {
    setEditing(null)
    if (await run(() => changeGroceries({ to_buy: [{ name }] })))
      setDone({ text: `“${name}” is to buy now.`, undo: () => changeGroceries({ at_home: [{ name }] }) })
  }

  function show(home: boolean) {
    setEditing(null)
    setProblem(null)
    setParams(home ? { [AT_HOME]: '' } : {}, { replace: true })
  }

  const all = items ?? []
  const toBuy = all.filter((item) => item.to_buy)
  const have = all.filter((item) => !item.to_buy)
  const justBought = have.filter((item) => item.bought !== null)
  const wanted = asName(search)
  const shown = atHome ? have.filter((item) => item.name.includes(wanted)) : toBuy
  const shownProblem = problem ?? syncProblem

  const row = (item: Grocery) => (
    <Row
      key={item.id}
      item={item}
      days={(days ?? []).filter(({ day }) => needed.get(item.name)?.includes(day))}
      photos={photos}
      editing={editing === item.id}
      onTick={
        atHome
          ? undefined
          : (ticked) => {
              setDone(null)
              store.tick(item, ticked)
            }
      }
      onUsedUp={() => void markUsedUp(item)}
      onEdit={(open) => setEditing(open ? item.id : null)}
      onChange={(change) => run(() => changeGroceries({ change: [{ name: item.name, ...change }] }))}
      onRemove={() => void remove(item)}
    />
  )

  return (
    <main className="page groceries">
      <header className="grocery-head tinted">
        <h1>Groceries</h1>
        {items !== null && (
          <>
            <p className="grocery-count">
              <strong>{atHome ? have.length : toBuy.length}</strong>
              <span>{atHome ? 'at home' : toBuy.length === 1 ? 'thing to buy' : 'things to buy'}</span>
            </p>
            {!atHome && (
              <button
                type="button"
                className="button"
                onClick={() => {
                  setDone(null)
                  setPlanning(true)
                }}
              >
                <Icon name="plan" />
                Add planned meals
              </button>
            )}
          </>
        )}
        <img src="/art/bag.webp" alt="" />
      </header>
      <div className="grocery-main">
        {items === null && !shownProblem && !offline && <p className="status">Loading the groceries…</p>}
        <div role="status">
          {offline && (
            <p className="offline">
              {items === null
                ? "CEPI can't be reached. Check your connection."
                : 'No connection. You can go on ticking: it is kept here and sent when the connection is back.'}
            </p>
          )}
        </div>
        {shownProblem && (
          <p role="alert" className="notice">
            {shownProblem}
          </p>
        )}
        {items !== null && (
          <>
            <div className="filter" role="group" aria-label="Which groceries">
              <button type="button" aria-pressed={!atHome} onClick={() => show(false)}>
                To buy ({toBuy.length})
              </button>
              <button type="button" aria-pressed={atHome} onClick={() => show(true)}>
                At home ({have.length})
              </button>
            </div>
            <AddItem
              // What was typed for one part isn't meant for the other.
              key={String(atHome)}
              atHome={atHome}
              items={items}
              known={suggestions}
              needed={needed}
              onAdd={(item) => run(() => changeGroceries(atHome ? { at_home: [{ name: item.name }] } : { to_buy: [item] }))}
            />
            {!atHome && toBuy.length === 0 && (
              <section className="empty">
                <h2>Nothing to buy</h2>
                <p>Add what your planned meals need, or type an item. What you use up at home comes here too.</p>
              </section>
            )}
            {atHome && have.length === 0 && (
              <section className="empty">
                <h2>Nothing here yet</h2>
                <p>
                  What you buy comes here by itself. Add what you have already, or tell Claude or show it a photo: it can
                  fill this in one go.
                </p>
              </section>
            )}
            {atHome && have.length > 0 && (
              <div className="field grocery-search">
                <label htmlFor={searchId}>Find an item</label>
                <input id={searchId} type="search" value={search} onChange={(event) => setSearch(event.target.value)} />
              </div>
            )}
            {atHome && have.length > 0 && shown.length === 0 && <p className="empty">No item with this name.</p>}
            {SECTIONS.map((section) => {
              const here = shown.filter((item) => item.section === section)
              if (here.length === 0) return null
              return (
                <section key={section} className="grocery-section" aria-label={SECTION_NAMES[section]}>
                  <h2>{SECTION_NAMES[section]}</h2>
                  <ul className="grocery-list">{here.map(row)}</ul>
                </section>
              )
            })}
            {!atHome && justBought.length > 0 && (
              <section className="grocery-section just-bought" aria-label="Just bought">
                <h2>Just bought ({justBought.length})</h2>
                <p className="hint">At home now. Untick what you didn't take after all.</p>
                <ul className="grocery-list">{justBought.map(row)}</ul>
              </section>
            )}
          </>
        )}
      </div>
      {planning && (
        <AddPlannedDays onClose={() => setPlanning(false)} onAdded={() => setPlanning(false)} onSignedOut={onSignedOut} />
      )}
      <div role="status">
        {done && (
          <div className="undo">
            <span>{done.text}</span>
            <button type="button" onClick={() => void run(done.undo)}>
              <Icon name="undo" />
              Undo
            </button>
          </div>
        )}
      </div>
    </main>
  )
}

/** The typed number; null when it isn't one that can be bought. */
function readAmount(typed: string): number | null {
  const read = parseAmount(typed)
  return read?.amount !== undefined && read.amount_max === undefined && read.amount > 0 && read.amount <= 1_000_000
    ? read.amount
    : null
}

const AMOUNT_PROBLEM = 'Write a number, like 2, 1.5 or ½.'

/**
 * What to suggest: what the coming days need, then everything known, what is used most first. Until something is
 * typed, only what isn't there: to buy it, or to say that it is at home.
 */
function suggest({ atHome, items, known, needed }: Omit<AddProps, 'onAdd'>, typed: boolean): Suggestion[] {
  const missing = (name: string) => !items.some((item) => item.name === name && (!atHome || !item.to_buy))
  const firstDay = (name: string) => needed.get(name)![0]
  const forDays = atHome
    ? []
    : [...needed.keys()].filter(missing).sort((a, b) => firstDay(a).localeCompare(firstDay(b)) || a.localeCompare(b))
  const others = known.map(({ name }) => name).filter((name) => !forDays.includes(name) && (typed || missing(name)))
  return [
    ...forDays.map((name) => ({ name, hint: `Needed on ${needed.get(name)!.map(writeWeekday).join(', ')}` })),
    ...others.map((name) => ({ name })),
  ]
}

type AddProps = {
  /** Which part it goes to. */
  atHome: boolean
  items: Grocery[]
  known: SuggestedItem[]
  needed: Needed
  /** Returns whether it worked. */
  onAdd: (item: NewToBuy) => Promise<boolean>
}

function AddItem({ onAdd, ...from }: AddProps) {
  const { atHome, items, known } = from
  const id = useId()
  const nameField = useRef<HTMLInputElement>(null)
  const [name, setName] = useState('')
  const [typed, setTyped] = useState('')
  // Null until someone chooses one: it is the item's then.
  const [chosenUnit, setUnit] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const there = items.find((item) => item.name === asName(name))
  const unit =
    chosenUnit ?? there?.amounts[0]?.unit ?? known.find((item) => item.name === asName(name))?.unit ?? 'piece'
  const amount = readAmount(typed)
  const wrong = typed.trim() !== '' && amount === null

  return (
    <>
      <form
        className={atHome ? 'grocery-add at-home' : 'grocery-add'}
        onSubmit={async (event) => {
          event.preventDefault()
          if (busy || wrong || asName(name) === '') return
          setBusy(true)
          if (await onAdd({ name: asName(name), ...(amount !== null && { amount, unit }) })) {
            setName('')
            setTyped('')
            setUnit(null)
            nameField.current?.focus()
          }
          setBusy(false)
        }}
      >
        <div className="field">
          <label htmlFor={`${id}-name`}>Add an item</label>
          <Combobox
            id={`${id}-name`}
            ref={nameField}
            autoCapitalize="none"
            maxLength={MAX_ITEM_NAME}
            atOnce
            suggestions={suggest(from, name.trim() !== '')}
            value={name}
            onChange={setName}
          />
        </div>
        {!atHome && (
          <AmountFields id={id} typed={typed} unit={unit} wrong={wrong} onTyped={setTyped} onUnit={setUnit} />
        )}
        <button type="submit" className="button" disabled={busy || wrong || asName(name) === ''}>
          Add
        </button>
      </form>
      {wrong && <p className="problem">{AMOUNT_PROBLEM}</p>}
      {there && <p className="hint">{whereItIs(there, atHome)}</p>}
    </>
  )
}

/** What adding does to an item that is there. */
function whereItIs({ to_buy, amounts }: Grocery, atHome: boolean): string {
  const much = amounts.length > 0 ? ` (${writeAmounts(amounts)})` : ''
  if (atHome) return to_buy ? `It is to buy${much}. Adding it here means that you have it.` : 'It is at home already.'
  return to_buy ? `It is to buy already${much}. An amount is added to it.` : 'You have it at home. Adding it means that you need more.'
}

type AmountProps = {
  id: string
  typed: string
  unit: string
  wrong: boolean
  onTyped: (typed: string) => void
  onUnit: (unit: string) => void
}

function AmountFields({ id, typed, unit, wrong, onTyped, onUnit }: AmountProps) {
  return (
    <>
      <div className="field">
        <label htmlFor={`${id}-amount`}>Amount</label>
        <input
          id={`${id}-amount`}
          inputMode="decimal"
          autoComplete="off"
          aria-invalid={wrong ? true : undefined}
          value={typed}
          onChange={(event) => onTyped(event.target.value)}
        />
      </div>
      <div className="field">
        <label htmlFor={`${id}-unit`}>Unit</label>
        <select id={`${id}-unit`} value={unit} onChange={(event) => onUnit(event.target.value)}>
          {UNITS.map((each) => (
            <option key={each}>{each}</option>
          ))}
        </select>
      </div>
    </>
  )
}

type RowProps = {
  item: Grocery
  /** The coming days that need it. */
  days: PlannedDay[]
  photos: Record<string, string>
  editing: boolean
  /** Missing where nothing is ticked: in what is at home. */
  onTick?: (ticked: boolean) => void
  onUsedUp: () => void
  onEdit: (open: boolean) => void
  /** Returns whether it worked. */
  onChange: (change: Omit<GroceryChange, 'name'>) => Promise<boolean>
  onRemove: () => void
}

/** A day that needs the item, in its colour. */
function NeededOn({ day: { day, meals }, photos }: { day: PlannedDay; photos: Record<string, string> }) {
  const tint = useTint(photos[mainMeal(meals)?.recipe?.id ?? ''], dayTint(day))
  return (
    <li className="tinted" style={tintStyle(tint)}>
      <span aria-hidden="true">{writeWeekday(day)}</span>
      <span className="visually-hidden">{writeDay(day)}</span>
    </li>
  )
}

function Row({ item, days, photos, editing, onTick, onUsedUp, onEdit, onChange, onRemove }: RowProps) {
  const amounts = item.bought ?? item.amounts
  return (
    <li>
      <div className="grocery">
        {onTick ? (
          <label className="tick">
            <input type="checkbox" checked={!item.to_buy} onChange={(event) => onTick(event.target.checked)} />
            <span>
              <strong>{item.name}</strong>
              {amounts.length > 0 && <span className="tick-amount"> {writeAmounts(amounts)}</span>}
              {item.note && <span className="hint tick-note">{item.note}</span>}
            </span>
          </label>
        ) : (
          <>
            <div className="grocery-text">
              <p>
                <strong>{item.name}</strong>
                {item.note && ` · ${item.note}`}
              </p>
              <p className="hint">Updated {howLongAgo(item.changed_at)}</p>
            </div>
            <button type="button" aria-label={`Used up ${item.name}`} onClick={onUsedUp}>
              Used up
            </button>
          </>
        )}
        {onTick && days.length > 0 && (
          <ul className="needed-on" aria-label={`Days that need ${item.name}`}>
            {days.map((each) => (
              <NeededOn key={each.day} day={each} photos={photos} />
            ))}
          </ul>
        )}
        <button
          type="button"
          className="icon-button"
          aria-label={`Edit ${item.name}`}
          aria-expanded={editing}
          onClick={() => onEdit(!editing)}
        >
          <Icon name="edit" />
        </button>
      </div>
      {editing && <EditItem item={item} onClose={() => onEdit(false)} onChange={onChange} onRemove={onRemove} />}
    </li>
  )
}

type EditProps = Pick<RowProps, 'item' | 'onChange' | 'onRemove'> & { onClose: () => void }

function EditItem({ item, onClose, onChange, onRemove }: EditProps) {
  const id = useId()
  // As it was when the form opened: only what the user changed is sent, not what others did since.
  const [before] = useState(item)
  const [first] = useState(() => {
    const rows = item.amounts.map(({ amount, unit }) => ({ typed: formatAmount(amount, unit), unit }))
    return rows.length > 0 ? rows : [{ typed: '', unit: 'piece' }]
  })
  const [rows, setRows] = useState(first)
  const [note, setNote] = useState(item.note)
  const [section, setSection] = useState(item.section)
  const [busy, setBusy] = useState(false)
  const isWrong = (typed: string) => typed.trim() !== '' && readAmount(typed) === null
  const wrong = rows.some(({ typed }) => isWrong(typed))

  function changes(): Omit<GroceryChange, 'name'> {
    const amounts = new Map<string, number>()
    for (const [index, { typed, unit }] of rows.entries()) {
      // What wasn't touched is what it was, not what its text says.
      const same = first[index]?.typed === typed && first[index]?.unit === unit
      const amount = same ? before.amounts[index]?.amount : readAmount(typed)
      if (amount) amounts.set(unit, (amounts.get(unit) ?? 0) + amount)
    }
    const now = [...amounts].map(([unit, amount]) => ({ amount, unit }))
    return {
      ...(writeAmounts(now) !== writeAmounts(before.amounts) && { amounts: now, seen: before.amounts }),
      ...(note.trim() !== before.note && { note: note.trim() }),
      ...(section !== before.section && { section }),
    }
  }

  return (
    <form
      className="grocery-edit"
      aria-label={`Edit ${item.name}`}
      onSubmit={async (event) => {
        event.preventDefault()
        if (wrong || busy) return
        const change = changes()
        setBusy(true)
        // When it fails, what was typed stays.
        if (Object.keys(change).length === 0 || (await onChange(change))) onClose()
        else setBusy(false)
      }}
    >
      {/* What is at home has no amounts. */}
      {before.to_buy &&
        rows.map((row, index) => (
          <div key={index} className="amount-row">
            <AmountFields
              id={`${id}-${index}`}
              typed={row.typed}
              unit={row.unit}
              wrong={isWrong(row.typed)}
              onTyped={(typed) => setRows(rows.map((each, n) => (n === index ? { ...each, typed } : each)))}
              onUnit={(unit) => setRows(rows.map((each, n) => (n === index ? { ...each, unit } : each)))}
            />
          </div>
        ))}
      {wrong && <p className="problem">{AMOUNT_PROBLEM}</p>}
      <div className="field">
        <label htmlFor={`${id}-note`}>Note</label>
        <input
          id={`${id}-note`}
          autoComplete="off"
          placeholder={before.to_buy ? 'the big pack' : 'open, use soon'}
          maxLength={MAX_ITEM_NOTE}
          value={note}
          onChange={(event) => setNote(event.target.value)}
        />
      </div>
      <div className="field">
        <label htmlFor={`${id}-section`}>Shop section</label>
        <select id={`${id}-section`} value={section} onChange={(event) => setSection(event.target.value as Section)}>
          {SECTIONS.map((each) => (
            <option key={each} value={each}>
              {SECTION_NAMES[each]}
            </option>
          ))}
        </select>
      </div>
      <div className="row-actions">
        <button type="submit" className="button" disabled={busy || wrong}>
          Save
        </button>
        <button type="button" onClick={onClose}>
          Cancel
        </button>
        <button type="button" onClick={onRemove}>
          Remove
        </button>
      </div>
    </form>
  )
}
