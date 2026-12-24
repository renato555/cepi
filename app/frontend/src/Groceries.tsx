import { useEffect, useId, useRef, useState } from 'react'
import { useSearchParams } from 'react-router'
import {
  changeGroceries,
  fetchGrocerySuggestions,
  InvalidFormError,
  MAX_ITEM_NAME,
  MAX_ITEM_NOTE,
  restoreGrocery,
  SECTIONS,
  SignedOutError,
  type AllGroceries,
  type Grocery,
  type GroceryChange,
  type GroceryChanges,
  type NewToBuy,
  type Section,
  type SuggestedItem,
  type UsualItem,
} from './api'
import Combobox from './Combobox'
import { useGroceries } from './groceries-store'
import { useHousehold } from './household-changes'
import HouseholdPanel from './HouseholdPanel'
import Icon from './Icon'
import { InvitationNotice } from './Invitations'
import { formatAmount, parseAmount, UNITS, writeAmounts } from './line'
import { asName } from './names'
import { SECTION_ICONS, SECTION_NAMES } from './section-names'
import SectionPicker from './SectionPicker'

/** How often the page looks for what the others changed. */
const REFRESH_MS = 10_000

/** What the page shows. What is usual is in the address, so that Back and a reload find it again. */
type Part = 'buy' | 'usual'

/** What the user just did that a tap takes back. */
type Undo = { text: string; undo: () => Promise<AllGroceries> }

type Props = {
  /** Called when the API says the session has ended. */
  onSignedOut: () => void
}

/**
 * `/groceries`: what the household has to buy, made for a phone in the shop, and what it always wants to have. Ticking
 * works without a connection.
 */
export default function Groceries({ onSignedOut }: Props) {
  const [store, { items, usual, offline, problem: syncProblem }] = useGroceries()
  // Without it, for example offline in the shop, only who shares the groceries is left out.
  const { household, refresh: refreshHousehold, change: changeHousehold } = useHousehold()
  const [params, setParams] = useSearchParams()
  const part: Part = params.has('usual') ? 'usual' : 'buy'
  const [suggestions, setSuggestions] = useState<SuggestedItem[]>([])
  const [problem, setProblem] = useState<string | null>(null)
  const [done, setDone] = useState<Undo | null>(null)
  const [editing, setEditing] = useState<string | null>(null)
  // What was just added: if CEPI doesn't know where the shop has it, it asks.
  const [added, setAdded] = useState<string | null>(null)
  // One more to load the suggestions again.
  const [round, setRound] = useState(0)

  useEffect(() => {
    document.title = 'Groceries · CEPI'
    return () => {
      document.title = 'CEPI'
    }
  }, [])

  // Again and again while the page is open: the others change them too.
  useEffect(() => {
    const refresh = () => {
      if (document.visibilityState !== 'visible') return
      void store.sync()
      void refreshHousehold()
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
  }, [store, refreshHousehold])

  useEffect(() => {
    // Without them, the field just suggests nothing.
    fetchGrocerySuggestions()
      .then(setSuggestions)
      .catch(() => {})
  }, [round])

  /** The user is in another household: what was going on here was about the groceries from before. */
  function forget() {
    setProblem(null)
    setDone(null)
    setEditing(null)
    setAdded(null)
    setRound((n) => n + 1)
  }

  /** Makes a change that needs a connection; returns whether it worked. */
  async function run(request: () => Promise<AllGroceries & { not_found?: string[] }>): Promise<boolean> {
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
    setDone({ text: `Removed “${name}”.`, undo: () => restoreGrocery(removed) })
  }

  /** From what is usual. */
  async function buy(name: string) {
    if (await run(() => changeGroceries({ to_buy: [{ name }] })))
      setDone({ text: `“${name}” is to buy now.`, undo: () => changeGroceries({ remove: [name] }) })
  }

  async function takeOffUsual(name: string) {
    if (await run(() => changeGroceries({ not_usual: [name] })))
      setDone({ text: `“${name}” isn't usual any more.`, undo: () => changeGroceries({ usual: [name] }) })
  }

  /** It is remembered for the name. */
  const chooseSection = (name: string, section: Section) => run(() => changeGroceries({ change: [{ name, section }] }))

  function show(next: Part) {
    setEditing(null)
    setAdded(null)
    setProblem(null)
    setParams(next === 'buy' ? {} : { [next]: '' }, { replace: true })
  }

  const all = items ?? []
  const toBuy = all.filter((item) => item.to_buy)
  const tickedOff = all.filter((item) => !item.to_buy)
  const isUsual = (name: string) => usual.some((each) => each.name === name)
  const shownProblem = problem ?? syncProblem
  const asking = (part === 'buy' ? toBuy : usual).find((each) => each.name === added && !each.section_known)?.name

  const row = (item: Grocery) => (
    <Row
      key={item.id}
      item={item}
      editing={editing === item.id}
      usual={isUsual(item.name)}
      onTick={(ticked) => {
        setDone(null)
        store.tick(item, ticked)
      }}
      onEdit={(open) => setEditing(open ? item.id : null)}
      onChange={(changes) => run(() => changeGroceries(changes))}
      onRemove={() => void remove(item)}
    />
  )

  return (
    <main className="page groceries">
      <InvitationNotice
        onJoined={(joined) => {
          changeHousehold(joined)
          forget()
        }}
        onSignedOut={onSignedOut}
      />
      <header className="grocery-head tinted">
        <h1>Groceries</h1>
        {items !== null && (
          <p className="grocery-count">
            <strong>{{ buy: toBuy, usual }[part].length}</strong>
            <span>
              {
                {
                  buy: toBuy.length === 1 ? 'thing to buy' : 'things to buy',
                  usual: usual.length === 1 ? 'usual item' : 'usual items',
                }[part]
              }
            </span>
          </p>
        )}
        {household && (
          <HouseholdPanel
            household={household}
            onChange={changeHousehold}
            onLeft={forget}
            onSignedOut={onSignedOut}
          />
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
              <button type="button" aria-pressed={part === 'buy'} onClick={() => show('buy')}>
                To buy ({toBuy.length})
              </button>
              <button type="button" aria-pressed={part === 'usual'} onClick={() => show('usual')}>
                Usual ({usual.length})
              </button>
            </div>
            {asking !== undefined && (
              <AskSection
                name={asking}
                onChoose={(section) => void chooseSection(asking, section)}
                onClose={() => setAdded(null)}
              />
            )}
            <AddItem
              // What was typed for one part isn't meant for another.
              key={part}
              part={part}
              items={items}
              usual={usual}
              known={suggestions}
              onAdd={async (item) => {
                const worked = await run(() =>
                  changeGroceries(part === 'buy' ? { to_buy: [item] } : { usual: [item.name] }),
                )
                if (worked) setAdded(item.name)
                return worked
              }}
            />
            {part === 'buy' && toBuy.length === 0 && (
              <section className="empty">
                <h2>Nothing to buy</h2>
                <p>Add what a recipe needs on its page, go through what is usual, or type an item.</p>
              </section>
            )}
            {part === 'usual' && usual.length === 0 && (
              <section className="empty">
                <h2>Nothing usual yet</h2>
                <p>
                  Add what you always want to have, like milk or coffee. It stays here when you buy it, so you can go
                  through it before you shop.
                </p>
              </section>
            )}
            {SECTIONS.map((section) => {
              const here =
                part === 'usual'
                  ? usual
                      .filter((each) => each.section === section)
                      .map(({ name, section_known }) => (
                        <UsualRow
                          key={name}
                          name={name}
                          toBuy={toBuy.some((item) => item.name === name)}
                          section={section_known ? section : null}
                          editing={editing === name}
                          onEdit={(open) => setEditing(open ? name : null)}
                          onChoose={async (chosen) => {
                            if (await chooseSection(name, chosen)) setEditing(null)
                          }}
                          onBuy={() => void buy(name)}
                          onTakeOff={() => void takeOffUsual(name)}
                        />
                      ))
                  : toBuy.filter((item) => item.section === section).map(row)
              if (here.length === 0) return null
              return (
                <section key={section} className="grocery-section" aria-label={SECTION_NAMES[section]}>
                  <h2>
                    <Icon name={SECTION_ICONS[section]} />
                    {SECTION_NAMES[section]}
                  </h2>
                  <ul className="grocery-list">{here}</ul>
                </section>
              )
            })}
            {part === 'buy' && tickedOff.length > 0 && (
              <section className="grocery-section" aria-label="Done">
                <h2>Done ({tickedOff.length})</h2>
                <p className="hint">Bought, or at home already. These go by themselves; untick what you still need.</p>
                <ul className="grocery-list">{tickedOff.map(row)}</ul>
              </section>
            )}
          </>
        )}
      </div>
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
 * What to suggest: everything known, what is used most first. Until something is typed, only what isn't to buy yet.
 * What is usual already is never suggested for that.
 */
function suggest({ part, items, usual, known }: Omit<AddProps, 'onAdd'>, typed: boolean): string[] {
  const names = known.map(({ name }) => name)
  if (part === 'usual') return names.filter((name) => !usual.some((each) => each.name === name))
  const missing = (name: string) => !items.some((item) => item.name === name && item.to_buy)
  return names.filter((name) => typed || missing(name))
}

type AddProps = {
  /** Which part it goes to. */
  part: Part
  items: Grocery[]
  usual: UsualItem[]
  known: SuggestedItem[]
  /** Returns whether it worked. */
  onAdd: (item: NewToBuy) => Promise<boolean>
}

function AddItem({ onAdd, ...from }: AddProps) {
  const { part, items, usual, known } = from
  const id = useId()
  const nameField = useRef<HTMLInputElement>(null)
  const [name, setName] = useState('')
  const [typed, setTyped] = useState('')
  // Null until someone chooses one: it is the item's then.
  const [chosenUnit, setUnit] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const there = items.find((item) => item.name === asName(name) && item.to_buy)
  const unit =
    chosenUnit ?? there?.amounts[0]?.unit ?? known.find((item) => item.name === asName(name))?.unit ?? 'piece'
  const amount = readAmount(typed)
  const wrong = typed.trim() !== '' && amount === null

  return (
    <>
      <form
        className={part === 'buy' ? 'grocery-add' : 'grocery-add name-only'}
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
        {part === 'buy' && (
          <AmountFields id={id} typed={typed} unit={unit} wrong={wrong} onTyped={setTyped} onUnit={setUnit} />
        )}
        <button type="submit" className="button" disabled={busy || wrong || asName(name) === ''}>
          Add
        </button>
      </form>
      {wrong && <p className="problem">{AMOUNT_PROBLEM}</p>}
      {part === 'usual'
        ? usual.some((each) => each.name === asName(name)) && <p className="hint">It is usual already.</p>
        : there && <p className="hint">{alreadyToBuy(there)}</p>}
    </>
  )
}

function alreadyToBuy({ amounts }: Grocery): string {
  const much = amounts.length > 0 ? ` (${writeAmounts(amounts)})` : ''
  return `It is to buy already${much}. An amount is added to it.`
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

type AskSectionProps = {
  name: string
  onChoose: (section: Section) => void
  onClose: () => void
}

function AskSection({ name, onChoose, onClose }: AskSectionProps) {
  const id = useId()
  return (
    <div className="ask-section">
      <div className="ask-section-head">
        <p id={id}>Where is “{name}” in the shop?</p>
        <button type="button" onClick={onClose}>
          Not now
        </button>
      </div>
      <SectionPicker labelledBy={id} value={null} onChoose={onChoose} />
    </div>
  )
}

type UsualRowProps = {
  name: string
  toBuy: boolean
  /** Null when CEPI doesn't know it. */
  section: Section | null
  editing: boolean
  onEdit: (open: boolean) => void
  onChoose: (section: Section) => void
  onBuy: () => void
  onTakeOff: () => void
}

function UsualRow({ name, toBuy, section, editing, onEdit, onChoose, onBuy, onTakeOff }: UsualRowProps) {
  const id = useId()
  return (
    <li>
      <div className="grocery">
        <div className="grocery-text">
          <p>
            <strong>{name}</strong>
          </p>
          {toBuy && <p className="hint">to buy</p>}
        </div>
        {!toBuy && (
          <button type="button" aria-label={`Add ${name} to buy`} onClick={onBuy}>
            <Icon name="plus" />
            Add
          </button>
        )}
        <button type="button" className="icon-button star" aria-label={`Take ${name} off usual`} onClick={onTakeOff}>
          <Icon name="star" />
        </button>
        <button
          type="button"
          className="icon-button"
          aria-label={`Edit ${name}`}
          aria-expanded={editing}
          onClick={() => onEdit(!editing)}
        >
          <Icon name="edit" />
        </button>
      </div>
      {editing && (
        <div className="grocery-edit">
          <div className="field">
            <p className="field-name" id={id}>
              Shop section
            </p>
            <SectionPicker labelledBy={id} value={section} onChoose={onChoose} />
          </div>
        </div>
      )}
    </li>
  )
}

type RowProps = {
  item: Grocery
  usual: boolean
  editing: boolean
  onTick: (ticked: boolean) => void
  onEdit: (open: boolean) => void
  /** Returns whether it worked. */
  onChange: (changes: GroceryChanges) => Promise<boolean>
  onRemove: () => void
}

function Row({ item, usual, editing, onTick, onEdit, onChange, onRemove }: RowProps) {
  const amounts = item.bought ?? item.amounts
  return (
    <li>
      <div className="grocery">
        <label className="tick">
          <input type="checkbox" checked={!item.to_buy} onChange={(event) => onTick(event.target.checked)} />
          <span>
            <strong>{item.name}</strong>
            {amounts.length > 0 && <span className="tick-amount"> {writeAmounts(amounts)}</span>}
            {item.note && <span className="hint tick-note">{item.note}</span>}
          </span>
        </label>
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
      {editing && (
        <EditItem item={item} usual={usual} onClose={() => onEdit(false)} onChange={onChange} onRemove={onRemove} />
      )}
    </li>
  )
}

type EditProps = Pick<RowProps, 'item' | 'usual' | 'onChange' | 'onRemove'> & { onClose: () => void }

function EditItem({ item, usual, onClose, onChange, onRemove }: EditProps) {
  const id = useId()
  // As it was when the form opened: only what the user changed is sent, not what others did since.
  const [before] = useState(item)
  const [wasUsual] = useState(usual)
  const [first] = useState(() => {
    const rows = item.amounts.map(({ amount, unit }) => ({ typed: formatAmount(amount, unit), unit }))
    return rows.length > 0 ? rows : [{ typed: '', unit: 'piece' }]
  })
  const [rows, setRows] = useState(first)
  const [note, setNote] = useState(item.note)
  const [section, setSection] = useState(item.section)
  const [isUsual, setIsUsual] = useState(usual)
  const [busy, setBusy] = useState(false)
  const isWrong = (typed: string) => typed.trim() !== '' && readAmount(typed) === null
  const wrong = rows.some(({ typed }) => isWrong(typed))

  function changes(): GroceryChanges {
    const amounts = new Map<string, number>()
    for (const [index, { typed, unit }] of rows.entries()) {
      // What wasn't touched is what it was, not what its text says.
      const same = first[index]?.typed === typed && first[index]?.unit === unit
      const amount = same ? before.amounts[index]?.amount : readAmount(typed)
      if (amount) amounts.set(unit, (amounts.get(unit) ?? 0) + amount)
    }
    const now = [...amounts].map(([unit, amount]) => ({ amount, unit }))
    const change: Omit<GroceryChange, 'name'> = {
      ...(writeAmounts(now) !== writeAmounts(before.amounts) && { amounts: now, seen: before.amounts }),
      ...(note.trim() !== before.note && { note: note.trim() }),
      ...(section !== before.section && { section }),
    }
    return {
      ...(Object.keys(change).length > 0 && { change: [{ name: item.name, ...change }] }),
      ...(isUsual !== wasUsual && { [isUsual ? 'usual' : 'not_usual']: [item.name] }),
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
      {/* What is ticked off has no amounts. */}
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
        <p className="field-name" id={`${id}-section`}>
          Shop section
        </p>
        <SectionPicker labelledBy={`${id}-section`} value={section} onChoose={setSection} />
      </div>
      <label className="check">
        <input type="checkbox" checked={isUsual} onChange={(event) => setIsUsual(event.target.checked)} />
        <span>Usual: we always want to have this</span>
      </label>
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
