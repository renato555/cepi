import { useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import {
  addRecipeToGroceries,
  fetchRecipeNeeds,
  MAX_SERVINGS_TO_COOK,
  NotFoundError,
  SignedOutError,
  type Need,
  type RecipeDetail,
} from './api'
import Dialog from './Dialog'
import Field from './Field'
import Icon from './Icon'
import { toPicks, type Picked } from './needs'
import NeedsPicker from './NeedsPicker'

type Props = { recipe: RecipeDetail; onSignedOut: () => void }

/** On a recipe's page: adds its ingredients to what the household has to buy, planned or not. */
export default function AddToGroceries({ recipe, onSignedOut }: Props) {
  const [open, setOpen] = useState(false)
  const [added, setAdded] = useState(false)
  return (
    <>
      <button
        type="button"
        onClick={() => {
          setAdded(false)
          setOpen(true)
        }}
      >
        <Icon name="groceries" />
        Add to groceries
      </button>
      {open && (
        <AddRecipeDialog
          recipe={recipe}
          onClose={() => setOpen(false)}
          onAdded={() => {
            setOpen(false)
            setAdded(true)
          }}
          onSignedOut={onSignedOut}
        />
      )}
      <p className="logged" role="status">
        {added && (
          <>
            Added. <Link to="/groceries">See the groceries</Link>
          </>
        )}
      </p>
    </>
  )
}

type DialogProps = Props & { onClose: () => void; onAdded: () => void }

const messageOf = (failure: unknown) => {
  if (failure instanceof NotFoundError) return "This recipe is gone, or you can't read it any more."
  return failure instanceof Error ? failure.message : String(failure)
}

function AddRecipeDialog({ recipe, onClose, onAdded, onSignedOut }: DialogProps) {
  const [typed, setTyped] = useState(String(recipe.servings))
  const [loaded, setLoaded] = useState<{ servings: number; needs: Need[] } | null>(null)
  const [picked, setPicked] = useState<Picked>({})
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const count = /^\s*\d+\s*$/.test(typed) ? Number(typed) : 0
  const servings = count >= 1 && count <= MAX_SERVINGS_TO_COOK ? count : null
  // What is shown is what is added: never for another number of servings.
  const ready = loaded !== null && loaded.servings === servings
  const some = ready && toPicks(loaded.needs, picked).take.length > 0

  useEffect(() => {
    if (servings === null) return
    let active = true
    fetchRecipeNeeds(recipe.id, servings)
      .then((needs) => {
        if (!active) return
        setLoaded({ servings, needs })
        setError(null)
      })
      .catch((failure: unknown) => {
        if (!active) return
        if (failure instanceof SignedOutError) onSignedOut()
        else setError(messageOf(failure))
      })
    return () => {
      active = false
    }
  }, [recipe.id, servings, onSignedOut])

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    if (!some || busy) return
    setBusy(true)
    setError(null)
    try {
      await addRecipeToGroceries(recipe.id, loaded.servings, toPicks(loaded.needs, picked))
      onAdded()
    } catch (failure) {
      if (failure instanceof SignedOutError) return onSignedOut()
      setBusy(false)
      setError(messageOf(failure))
    }
  }

  return (
    <Dialog title={`Shop for “${recipe.title}”`} busy={busy} onClose={onClose}>
      <form noValidate onSubmit={(event) => void handleSubmit(event)}>
        <Field
          id="shop-servings"
          label="Servings to cook"
          problem={servings === null ? `Write a whole number from 1 to ${MAX_SERVINGS_TO_COOK}.` : undefined}
        >
          <div className="servings-field">
            <button
              type="button"
              aria-label="One serving less"
              disabled={servings === null || servings <= 1}
              onClick={() => setTyped(String(count - 1))}
            >
              <Icon name="minus" />
            </button>
            <input
              id="shop-servings"
              inputMode="numeric"
              autoComplete="off"
              aria-invalid={servings === null ? true : undefined}
              aria-describedby={servings === null ? 'shop-servings-problem' : undefined}
              value={typed}
              onChange={(event) => setTyped(event.target.value)}
            />
            <button
              type="button"
              aria-label="One serving more"
              disabled={servings === null || servings >= MAX_SERVINGS_TO_COOK}
              onClick={() => setTyped(String(count + 1))}
            >
              <Icon name="plus" />
            </button>
          </div>
        </Field>
        {loaded && (
          <div aria-busy={!ready}>
            <NeedsPicker needs={loaded.needs} picked={picked} onChange={setPicked} />
          </div>
        )}
        <p className="hint">
          If you planned this meal, add it on the Groceries page instead, with “Add planned meals”: then it isn't added
          twice.
        </p>
        {error && <p role="alert">{error}</p>}
        <div className="dialog-actions">
          <button type="button" disabled={busy} onClick={onClose}>
            Cancel
          </button>
          <button type="submit" className="primary" disabled={busy || !some}>
            Add to groceries
          </button>
        </div>
      </form>
    </Dialog>
  )
}
