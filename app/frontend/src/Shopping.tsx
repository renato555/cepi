import { useCallback, useEffect, useId, useRef, useState } from 'react'
import {
  changeShoppingList,
  fetchPlanChanges,
  fetchShoppingSuggestions,
  followPlan,
  InvalidFormError,
  MAX_ITEM_NAME,
  MAX_ITEM_NOTE,
  restoreShoppingItem,
  SECTIONS,
  SignedOutError,
  type Amount,
  type NewShoppingItem,
  type PlanChange,
  type Section,
  type ShoppingItem,
  type ShoppingItemChange,
} from './api'
import AddPlannedDays from './AddPlannedDays'
import { nearName, today, writeDay } from './days'
import DoneShopping from './DoneShopping'
import { formatAmount, parseAmount, UNITS, writeAmounts } from './line'
import { asName } from './names'
import { useShopping } from './shopping-store'

const SECTION_NAMES: Record<Section, string> = {
  produce: 'Fruit and vegetables',
  'meat and fish': 'Meat and fish',
  'dairy and eggs': 'Dairy and eggs',
  bakery: 'Bakery',
  'pasta, rice and baking': 'Pasta, rice and baking',
  'tins and jars': 'Tins and jars',
  'oils, sauces and spices': 'Oils, sauces and spices',
  'snacks and sweets': 'Snacks and sweets',
  drinks: 'Drinks',
  frozen: 'Frozen',
  household: 'Household',
  other: 'Other',
}

/** How often the page looks for what the others changed. */
const REFRESH_MS = 10_000

type Props = {
  /** Called when the API says the session has ended. */
  onSignedOut: () => void
}

/** `/shopping`: what the household has to buy, made for a phone in the shop. Ticking works without a connection. */
export default function Shopping({ onSignedOut }: Props) {
  const [store, { items, offline, problem: syncProblem }] = useShopping()
  const [planChanges, setPlanChanges] = useState<PlanChange[]>([])
  const [suggestions, setSuggestions] = useState<string[]>([])
  const [problem, setProblem] = useState<string | null>(null)
  const [removed, setRemoved] = useState<{ id: string; name: string } | null>(null)
  const [editing, setEditing] = useState<string | null>(null)
  const [open, setOpen] = useState<'planned' | 'done' | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    document.title = 'Shopping list · CEPI'
    return () => {
      document.title = 'CEPI'
    }
  }, [])

  const loadPlanChanges = useCallback(() => {
    // Only a notice: without a connection the last one stays.
    fetchPlanChanges(today())
      .then(setPlanChanges)
      .catch(() => {})
  }, [])

  // Again and again while the page is open: the others change the list too.
  useEffect(() => {
    const refresh = () => {
      if (document.visibilityState === 'visible') void store.sync()
    }
    const comeBack = () => {
      if (document.visibilityState !== 'visible') return
      refresh()
      loadPlanChanges()
    }
    comeBack()
    const timer = setInterval(refresh, REFRESH_MS)
    document.addEventListener('visibilitychange', comeBack)
    window.addEventListener('online', comeBack)
    return () => {
      clearInterval(timer)
      document.removeEventListener('visibilitychange', comeBack)
      window.removeEventListener('online', comeBack)
    }
  }, [store, loadPlanChanges])

  useEffect(() => {
    // Without them, the field just suggests nothing.
    fetchShoppingSuggestions()
      .then(setSuggestions)
      .catch(() => {})
  }, [])

  /** Makes a change that needs a connection; returns whether it worked. */
  async function run(request: () => Promise<{ items: ShoppingItem[]; not_found?: string[] }>): Promise<boolean> {
    setProblem(null)
    setRemoved(null)
    try {
      const { not_found = [] } = await store.change(request)
      if (not_found.length === 0) return true
      setProblem(`“${not_found[0]}” is no longer on the list.`)
    } catch (error) {
      if (error instanceof SignedOutError) onSignedOut()
      else if (error instanceof InvalidFormError) setProblem("CEPI can't save this. Check what you typed.")
      else setProblem(error instanceof Error ? error.message : String(error))
    }
    return false
  }

  async function remove(item: ShoppingItem) {
    let gone: typeof removed = null
    await run(async () => {
      const answer = await changeShoppingList({ remove: [item.name] })
      gone = answer.removed[0] ?? null
      return answer
    })
    setRemoved(gone)
  }

  async function undo(item: { id: string }) {
    await run(async () => ({ items: await restoreShoppingItem(item.id) }))
  }

  async function update() {
    setBusy(true)
    await run(async () => ({ items: await followPlan(today()) }))
    setBusy(false)
    loadPlanChanges()
  }

  async function askDone() {
    setProblem(null)
    setBusy(true)
    // What is bought is what everyone's list says is ticked, with this phone's last ticks.
    await store.sync()
    setBusy(false)
    const now = store.get()
    if (now.offline || now.waiting > 0) setProblem('This needs a connection. Your ticks are kept until then.')
    else if (now.items?.some((item) => item.ticked)) setOpen('done')
  }

  const toBuy = items?.filter((item) => !item.ticked) ?? []
  const basket = items?.filter((item) => item.ticked) ?? []
  const shownProblem = problem ?? syncProblem

  const row = (item: ShoppingItem) => (
    <Row
      key={item.id}
      item={item}
      editing={editing === item.id}
      onTick={(ticked) => {
        setRemoved(null)
        store.tick(item, ticked)
      }}
      onEdit={(open) => setEditing(open ? item.id : null)}
      onChange={(change) => run(() => changeShoppingList({ change: [{ name: item.name, ...change }] }))}
      onRemove={() => {
        setEditing(null)
        void remove(item)
      }}
    />
  )

  return (
    <main className="page pantry shopping">
      <h1>Shopping list</h1>
      {items === null && !shownProblem && !offline && <p className="status">Loading the list…</p>}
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
          {planChanges.length > 0 && <PlanNotice changes={planChanges} busy={busy} onUpdate={() => void update()} />}
          <AddItem
            items={items}
            suggestions={suggestions}
            onAdd={(item) => run(() => changeShoppingList({ add: [item] }))}
          />
          <p className="shopping-actions">
            <button
              type="button"
              onClick={() => {
                setRemoved(null)
                setOpen('planned')
              }}
            >
              Add planned meals
            </button>
          </p>
          {items.length === 0 && (
            <section className="empty">
              <h2>Nothing to buy</h2>
              <p>Add what your planned meals need, or type an item. What is low or out in the pantry comes by itself.</p>
            </section>
          )}
          {SECTIONS.map((section) => {
            const here = toBuy.filter((item) => item.section === section)
            if (here.length === 0) return null
            return (
              <section key={section} className="pantry-place" aria-label={SECTION_NAMES[section]}>
                <h2>{SECTION_NAMES[section]}</h2>
                <ul className="pantry-items">{here.map(row)}</ul>
              </section>
            )
          })}
          {basket.length > 0 && (
            <section className="pantry-place basket" aria-label="In the basket">
              <div className="basket-head">
                <h2>In the basket ({basket.length})</h2>
                <button type="button" className="button" disabled={busy} onClick={() => void askDone()}>
                  Done shopping
                </button>
              </div>
              <ul className="pantry-items">{basket.map(row)}</ul>
            </section>
          )}
        </>
      )}
      {open === 'planned' && (
        <AddPlannedDays
          onClose={() => setOpen(null)}
          onAdded={() => {
            setOpen(null)
            loadPlanChanges()
          }}
          onSignedOut={onSignedOut}
        />
      )}
      {open === 'done' && (
        <DoneShopping
          items={basket}
          onClose={() => setOpen(null)}
          onDone={() => setOpen(null)}
          onSignedOut={onSignedOut}
        />
      )}
      <div role="status">
        {removed && (
          <div className="undo">
            <span>Removed “{removed.name}”.</span>
            <button type="button" onClick={() => void undo(removed)}>
              Undo
            </button>
          </div>
        )}
      </div>
    </main>
  )
}

const WHAT_HAPPENED: Record<PlanChange['change'], string> = {
  changed: 'was changed',
  moved: 'was moved here',
  removed: 'was taken out of the plan',
}

/** Says which meals on the list aren't in the plan any more as they were; the list follows with one tap. */
function PlanNotice({ changes, busy, onUpdate }: { changes: PlanChange[]; busy: boolean; onUpdate: () => void }) {
  const write = (items: { name: string; amounts: Amount[] }[]) =>
    items.map(({ name, amounts }) => [writeAmounts(amounts), name].filter(Boolean).join(' ')).join(', ')
  return (
    <section className="plan-notice" aria-label="Changes in the meal plan">
      <h2>The meal plan changed</h2>
      <ul>
        {changes.map((change) => (
          <li key={change.meal_id}>
            <strong>{change.title}</strong> ({nearName(change.day) ?? writeDay(change.day)}){' '}
            {WHAT_HAPPENED[change.change]}.
            {change.more.length > 0 && <> More to buy: {write(change.more)}.</>}
            {change.less.length > 0 && <> Not needed any more: {write(change.less)}.</>}
            {change.left_out.length > 0 && (
              <> It needs more of these too, but they are at home or optional: {write(change.left_out)}.</>
            )}
            {change.more.length + change.less.length + change.left_out.length === 0 && (
              <> What there is to buy stays the same.</>
            )}
          </li>
        ))}
      </ul>
      <button type="button" className="button" disabled={busy} onClick={onUpdate}>
        Update the list
      </button>
    </section>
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

type AddProps = {
  items: ShoppingItem[]
  suggestions: string[]
  /** Returns whether it worked. */
  onAdd: (item: NewShoppingItem) => Promise<boolean>
}

function AddItem({ items, suggestions, onAdd }: AddProps) {
  const id = useId()
  const nameField = useRef<HTMLInputElement>(null)
  const [name, setName] = useState('')
  const [typed, setTyped] = useState('')
  const [unit, setUnit] = useState('piece')
  const [busy, setBusy] = useState(false)
  const there = items.find((item) => item.name === asName(name))
  const amount = readAmount(typed)
  const wrong = typed.trim() !== '' && amount === null

  return (
    <>
      <form
        className="pantry-add shopping-add"
        onSubmit={async (event) => {
          event.preventDefault()
          if (busy || wrong || asName(name) === '') return
          setBusy(true)
          if (await onAdd({ name: asName(name), ...(amount !== null && { amount, unit }) })) {
            setName('')
            setTyped('')
            setUnit('piece')
            nameField.current?.focus()
          }
          setBusy(false)
        }}
      >
        <div className="field">
          <label htmlFor={`${id}-name`}>Add an item</label>
          <input
            id={`${id}-name`}
            ref={nameField}
            list={`${id}-names`}
            autoComplete="off"
            autoCapitalize="none"
            maxLength={MAX_ITEM_NAME}
            value={name}
            onChange={(event) => setName(event.target.value)}
          />
          <datalist id={`${id}-names`}>
            {suggestions.map((suggestion) => (
              <option key={suggestion} value={suggestion} />
            ))}
          </datalist>
        </div>
        <AmountFields
          id={id}
          typed={typed}
          unit={unit}
          wrong={wrong}
          onTyped={setTyped}
          onUnit={setUnit}
        />
        <button type="submit" className="button" disabled={busy || wrong || asName(name) === ''}>
          Add
        </button>
      </form>
      {wrong && <p className="problem">{AMOUNT_PROBLEM}</p>}
      {there && (
        <p className="hint">
          Already on the list{there.amounts.length > 0 && ` (${writeAmounts(there.amounts)})`}. An amount is added to it.
        </p>
      )}
    </>
  )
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
  item: ShoppingItem
  editing: boolean
  onTick: (ticked: boolean) => void
  onEdit: (open: boolean) => void
  /** Returns whether it worked. */
  onChange: (change: Omit<ShoppingItemChange, 'name'>) => Promise<boolean>
  onRemove: () => void
}

function Row({ item, editing, onTick, onEdit, onChange, onRemove }: RowProps) {
  return (
    <li>
      <div className="pantry-item">
        <label className="tick">
          <input type="checkbox" checked={item.ticked} onChange={(event) => onTick(event.target.checked)} />
          <span>
            <strong>{item.name}</strong>
            {item.amounts.length > 0 && ` · ${writeAmounts(item.amounts)}`}
            {item.note && <span className="hint tick-note">{item.note}</span>}
          </span>
        </label>
        <button type="button" aria-label={`Edit ${item.name}`} aria-expanded={editing} onClick={() => onEdit(!editing)}>
          Edit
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

  function changes(): Omit<ShoppingItemChange, 'name'> {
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
      className="shopping-edit"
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
      {rows.map((row, index) => (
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
          placeholder="the big pack"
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
