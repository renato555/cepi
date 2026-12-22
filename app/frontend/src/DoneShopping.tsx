import { useState, type FormEvent } from 'react'
import { finishShopping, SignedOutError, type BoughtPlace, type Section, type ShoppingItem } from './api'
import Dialog from './Dialog'
import { useShopping } from './shopping-store'

const PLACES: [BoughtPlace, string][] = [
  ['fridge', 'Fridge'],
  ['freezer', 'Freezer'],
  ['cupboard', 'Cupboard'],
  ['none', 'Not in the pantry'],
]

/** Where most people keep it: only what the choice starts with, until the household has made one. */
const USUAL: Partial<Record<Section, BoughtPlace>> = {
  produce: 'fridge',
  'meat and fish': 'fridge',
  'dairy and eggs': 'fridge',
  bakery: 'cupboard',
  'pasta, rice and baking': 'cupboard',
  'tins and jars': 'cupboard',
  'oils, sauces and spices': 'cupboard',
  'snacks and sweets': 'cupboard',
  drinks: 'cupboard',
  frozen: 'freezer',
  household: 'none',
}

type Props = {
  /** What is ticked. */
  items: ShoppingItem[]
  onClose: () => void
  onDone: () => void
  onSignedOut: () => void
}

/** Takes what is in the basket off the list and puts it in the pantry; asks where new things go. */
export default function DoneShopping({ items, onClose, onDone, onSignedOut }: Props) {
  const [store] = useShopping()
  // As they were when the dialog opened: what others tick meanwhile stays on the list.
  const [bought] = useState(items)
  const [places, setPlaces] = useState<Record<string, BoughtPlace>>({})
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const known = bought.filter((item) => item.in_pantry)
  const fresh = bought.filter((item) => !item.in_pantry)
  const placeOf = (item: ShoppingItem) => places[item.id] ?? item.place ?? USUAL[item.section]
  const missing = fresh.some((item) => !placeOf(item))

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    if (missing || busy) return
    setBusy(true)
    setError(null)
    try {
      const all = [...known.map(({ id }) => ({ id })), ...fresh.map((item) => ({ id: item.id, place: placeOf(item) }))]
      await store.change(async () => ({ items: await finishShopping(all) }))
      onDone()
    } catch (failure) {
      if (failure instanceof SignedOutError) return onSignedOut()
      setBusy(false)
      setError(failure instanceof Error ? failure.message : String(failure))
    }
  }

  return (
    <Dialog title="Done shopping?" busy={busy} onClose={onClose}>
      <form noValidate onSubmit={(event) => void handleSubmit(event)}>
        <p>What is in the basket comes off the list. The rest stays on it.</p>
        {known.length > 0 && <p>In stock in the pantry again: {known.map((item) => item.name).join(', ')}.</p>}
        {fresh.length > 0 && (
          <fieldset className="needs">
            <legend>New to the pantry</legend>
            <p className="hint">Where do they go? CEPI remembers it for the next time.</p>
            {fresh.map((item) => (
              <div key={item.id} className="field new-place">
                <label htmlFor={`place-${item.id}`}>{item.name}</label>
                <select
                  id={`place-${item.id}`}
                  value={placeOf(item) ?? ''}
                  onChange={(event) => setPlaces({ ...places, [item.id]: event.target.value as BoughtPlace })}
                >
                  {!placeOf(item) && <option value="">Choose…</option>}
                  {PLACES.map(([place, name]) => (
                    <option key={place} value={place}>
                      {name}
                    </option>
                  ))}
                </select>
              </div>
            ))}
          </fieldset>
        )}
        {error && <p role="alert">{error}</p>}
        <div className="dialog-actions">
          <button type="button" disabled={busy} onClick={onClose}>
            Not yet
          </button>
          <button type="submit" className="primary" disabled={busy || missing}>
            Done shopping
          </button>
        </div>
      </form>
    </Dialog>
  )
}
