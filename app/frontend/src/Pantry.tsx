import { useCallback, useEffect, useId, useRef, useState } from 'react'
import { Link } from 'react-router'
import {
  changePantry,
  fetchPantry,
  fetchPantrySuggestions,
  InvalidFormError,
  MAX_ITEM_NAME,
  MAX_ITEM_NOTE,
  PANTRY_PLACES,
  PANTRY_STATES,
  restorePantryItem,
  SignedOutError,
  type PantryChange,
  type PantryItem,
} from './api'
import { asName } from './names'

type Place = PantryItem['place']

const PLACE_NAMES: Record<Place, string> = { fridge: 'Fridge', freezer: 'Freezer', cupboard: 'Cupboard' }
const STATE_NAMES: Record<PantryItem['state'], string> = { 'in stock': 'In stock', low: 'Low', out: 'Out' }

const RELATIVE = new Intl.RelativeTimeFormat('en-GB', { numeric: 'auto' })

/** "today", "5 days ago", "3 weeks ago" */
function howLongAgo(time: string): string {
  const midnight = (date: Date) => new Date(date).setHours(0, 0, 0, 0)
  const days = Math.min(0, Math.round((midnight(new Date(time)) - midnight(new Date())) / 86_400_000))
  if (days > -14) return RELATIVE.format(days, 'day')
  if (days > -60) return RELATIVE.format(Math.ceil(days / 7), 'week')
  return RELATIVE.format(Math.ceil(days / 30), 'month')
}

/** What the user did that CEPI hasn't confirmed yet. */
type Pending = { set: PantryChange } | { remove: string }

/** The items as they will be, so that a tap shows at once. New items wait for the answer. */
function withPending(items: PantryItem[], pending: Pending[]): PantryItem[] {
  return pending.reduce(
    (list, change) =>
      'remove' in change
        ? list.filter((item) => item.name !== change.remove)
        : list.map((item) =>
            item.name === change.set.name ? { ...item, ...change.set, changed_at: new Date().toISOString() } : item,
          ),
    items,
  )
}

type Props = {
  /** Called when the API says the session has ended. */
  onSignedOut: () => void
}

/** `/pantry`: what the household has at home, for quick changes on a phone. */
export default function Pantry({ onSignedOut }: Props) {
  const [items, setItems] = useState<PantryItem[] | null>(null)
  const [pending, setPending] = useState<Pending[]>([])
  const [problem, setProblem] = useState<string | null>(null)
  const [removed, setRemoved] = useState<PantryItem | null>(null)
  const [suggestions, setSuggestions] = useState<string[]>([])
  const [search, setSearch] = useState('')
  const [justToBuy, setJustToBuy] = useState(false)
  const [editing, setEditing] = useState<string | null>(null)
  const searchId = useId()

  // Requests go one after the other, so that the last answer is the newest pantry.
  const queue = useRef(Promise.resolve())
  const inTurn = useCallback(
    (request: () => Promise<void>) => {
      const run = queue.current.then(request).catch((error: unknown) => {
        if (error instanceof SignedOutError) onSignedOut()
        else if (error instanceof InvalidFormError) setProblem("CEPI can't save this. Check what you typed.")
        else setProblem(error instanceof Error ? error.message : String(error))
      })
      queue.current = run
      return run
    },
    [onSignedOut],
  )

  useEffect(() => {
    document.title = 'Pantry · CEPI'
    return () => {
      document.title = 'CEPI'
    }
  }, [])

  // Again whenever the user comes back to the page: the others change the pantry too.
  useEffect(() => {
    const refresh = () => {
      if (document.visibilityState === 'visible') void inTurn(async () => setItems(await fetchPantry()))
    }
    refresh()
    document.addEventListener('visibilitychange', refresh)
    return () => document.removeEventListener('visibilitychange', refresh)
  }, [inTurn])

  useEffect(() => {
    // Without them, the field just suggests nothing.
    fetchPantrySuggestions()
      .then(setSuggestions)
      .catch(() => {})
  }, [])

  /** Makes one change; returns whether it worked. */
  async function change(what: Pending): Promise<boolean> {
    let worked = false
    setProblem(null)
    setRemoved(null)
    setPending((all) => [...all, what])
    await inTurn(async () => {
      try {
        const answer = await changePantry('remove' in what ? { remove: [what.remove] } : { set: [what.set] })
        setItems(answer.items)
        if (answer.removed.length > 0) setRemoved(answer.removed[0])
        worked = answer.not_found.length === 0
        if (!worked) setProblem(`“${answer.not_found[0]}” is no longer in the pantry.`)
      } finally {
        setPending((all) => all.filter((each) => each !== what))
      }
    })
    return worked
  }

  function undo(item: PantryItem) {
    setProblem(null)
    setRemoved(null)
    void inTurn(async () => {
      try {
        setItems(await restorePantryItem(item))
      } catch (error) {
        setRemoved(item)
        throw error
      }
    })
  }

  const all = withPending(items ?? [], pending)
  const toBuy = all.filter((item) => item.state !== 'in stock')
  const wanted = asName(search)
  const shown = (justToBuy ? toBuy : all).filter((item) => item.name.includes(wanted))

  return (
    <main className="page pantry">
      <h1>Pantry</h1>
      <p className="hint">
        What you mark as low or out goes on the <Link to="/shopping">shopping list</Link>.
      </p>
      {items === null && !problem && <p className="status">Loading the pantry…</p>}
      {problem && (
        <p role="alert" className="notice">
          {problem}
        </p>
      )}
      {items !== null && (
        <>
          <AddItem items={all} suggestions={suggestions} onAdd={(item) => change({ set: item })} />
          {all.length === 0 ? (
            <section className="empty">
              <h2>Nothing here yet</h2>
              <p>Add what you have at home, or tell Claude or show it a photo: it can fill the pantry in one go.</p>
            </section>
          ) : (
            <>
              <div className="list-bar">
                <div className="field">
                  <label htmlFor={searchId}>Find an item</label>
                  <input id={searchId} type="search" value={search} onChange={(event) => setSearch(event.target.value)} />
                </div>
                <div className="filter" role="group" aria-label="Which items">
                  <button type="button" aria-pressed={!justToBuy} onClick={() => setJustToBuy(false)}>
                    All ({all.length})
                  </button>
                  <button type="button" aria-pressed={justToBuy} onClick={() => setJustToBuy(true)}>
                    Low or out ({toBuy.length})
                  </button>
                </div>
              </div>
              {shown.length === 0 && (
                <p className="empty">{wanted ? 'No item with this name.' : 'Nothing is low or out.'}</p>
              )}
              {PANTRY_PLACES.map((place) => {
                const here = shown.filter((item) => item.place === place)
                if (here.length === 0) return null
                return (
                  <section key={place} className="pantry-place" aria-label={PLACE_NAMES[place]}>
                    <h2>{PLACE_NAMES[place]}</h2>
                    <ul className="pantry-items">
                      {here.map((item) => (
                        <Row
                          key={item.name}
                          item={item}
                          editing={editing === item.name}
                          onEdit={(open) => setEditing(open ? item.name : null)}
                          onChange={(fields) => void change({ set: { name: item.name, ...fields } })}
                          onRemove={() => {
                            setEditing(null)
                            void change({ remove: item.name })
                          }}
                        />
                      ))}
                    </ul>
                  </section>
                )
              })}
            </>
          )}
        </>
      )}
      <div role="status">
        {removed && (
          <div className="undo">
            <span>Removed “{removed.name}”.</span>
            <button type="button" onClick={() => undo(removed)}>
              Undo
            </button>
          </div>
        )}
      </div>
    </main>
  )
}

type AddProps = {
  items: PantryItem[]
  suggestions: string[]
  /** Returns whether it worked. */
  onAdd: (item: PantryChange) => Promise<boolean>
}

function AddItem({ items, suggestions, onAdd }: AddProps) {
  const id = useId()
  const nameField = useRef<HTMLInputElement>(null)
  const [name, setName] = useState('')
  // What the user chose for this name; several items in a row often go to the same place.
  const [chosen, setChosen] = useState<Place | null>(null)
  const [last, setLast] = useState<Place>('fridge')
  const [busy, setBusy] = useState(false)
  const there = items.find((item) => item.name === asName(name))
  const place = chosen ?? there?.place ?? last

  return (
    <>
      <form
        className="pantry-add"
        onSubmit={async (event) => {
          event.preventDefault()
          if (busy || asName(name) === '') return
          setBusy(true)
          if (await onAdd({ name: asName(name), place, state: 'in stock' })) {
            setName('')
            setChosen(null)
            setLast(place)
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
        <PlaceField value={place} onChange={setChosen} />
        <button type="submit" className="button" disabled={busy || asName(name) === ''}>
          Add
        </button>
      </form>
      {there && (
        <p className="hint">
          Already in the pantry ({STATE_NAMES[there.state].toLowerCase()}, {there.place}). Adding it marks it as in
          stock.
        </p>
      )}
    </>
  )
}

function PlaceField({ value, onChange }: { value: Place; onChange: (place: Place) => void }) {
  const id = useId()
  return (
    <div className="field">
      <label htmlFor={id}>Place</label>
      <select id={id} value={value} onChange={(event) => onChange(event.target.value as Place)}>
        {PANTRY_PLACES.map((place) => (
          <option key={place} value={place}>
            {PLACE_NAMES[place]}
          </option>
        ))}
      </select>
    </div>
  )
}

type RowProps = {
  item: PantryItem
  editing: boolean
  onEdit: (open: boolean) => void
  onChange: (fields: Omit<PantryChange, 'name'>) => void
  onRemove: () => void
}

function Row({ item, editing, onEdit, onChange, onRemove }: RowProps) {
  return (
    <li>
      <div className="pantry-item">
        <div className="pantry-text">
          <p>
            <strong>{item.name}</strong>
            {item.note && ` · ${item.note}`}
          </p>
          <p className="hint">Updated {howLongAgo(item.changed_at)}</p>
        </div>
        <div className="states" role="group" aria-label={`How much ${item.name}`}>
          {PANTRY_STATES.map((state) => (
            <button
              key={state}
              type="button"
              data-state={state}
              aria-pressed={item.state === state}
              // Also when it is that already: then it is confirmed.
              onClick={() => onChange({ state })}
            >
              {STATE_NAMES[state]}
            </button>
          ))}
        </div>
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
  const noteId = useId()
  // As it was when the form opened: only what the user changed is sent, not what others did since.
  const [before] = useState(item)
  const [place, setPlace] = useState(item.place)
  const [note, setNote] = useState(item.note)

  return (
    <form
      className="pantry-edit"
      aria-label={`Edit ${item.name}`}
      onSubmit={(event) => {
        event.preventDefault()
        const fields: Omit<PantryChange, 'name'> = {}
        if (place !== before.place) fields.place = place
        if (note.trim() !== before.note) fields.note = note.trim()
        if (Object.keys(fields).length > 0) onChange(fields)
        onClose()
      }}
    >
      <PlaceField value={place} onChange={setPlace} />
      <div className="field">
        <label htmlFor={noteId}>Note</label>
        <input
          id={noteId}
          autoComplete="off"
          placeholder="2 cans; open, use soon"
          maxLength={MAX_ITEM_NOTE}
          value={note}
          onChange={(event) => setNote(event.target.value)}
        />
      </div>
      <div className="row-actions">
        <button type="submit" className="button">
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
