import { useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { addLogEntry, NotFoundError, SignedOutError, type RecipeDetail, type RecipeNutrition } from './api'
import { isDay, nearName, today, writeDay } from './days'
import Dialog from './Dialog'
import Field from './Field'
import { readServings, scale, writeNutrition } from './nutrition'
import ServingsField from './ServingsField'

type Props = { recipe: RecipeDetail; onSignedOut: () => void }

/** Logs servings of the recipe for the person who reads it. Only for a recipe with nutrition. */
export default function AteThis({ recipe, onSignedOut }: Props) {
  const [open, setOpen] = useState(false)
  const [logged, setLogged] = useState<string | null>(null)
  if (!recipe.nutrition) return null
  return (
    <>
      <button
        type="button"
        onClick={() => {
          setLogged(null)
          setOpen(true)
        }}
      >
        Ate this
      </button>
      {open && (
        <AteDialog
          recipe={{ ...recipe, nutrition: recipe.nutrition }}
          onClose={() => setOpen(false)}
          onLogged={(day) => {
            setOpen(false)
            setLogged(day)
          }}
          onSignedOut={onSignedOut}
        />
      )}
      {/* Always there, so that screen readers announce what appears in it. */}
      <p className="logged" role="status">
        {logged && <Logged day={logged} />}
      </p>
    </>
  )
}

/** Says that something was logged, with a link to its day. */
export function Logged({ day }: { day: string }) {
  return (
    <>
      Logged for {nearName(day)?.toLowerCase() ?? writeDay(day)}. <Link to={`/log/${day}`}>See the log</Link>
    </>
  )
}

type DialogProps = {
  recipe: { id: string; title: string; nutrition: RecipeNutrition }
  /** The day to start with; today without one. */
  day?: string
  onClose: () => void
  onLogged: (day: string) => void
  onSignedOut: () => void
}

/** Asks how many servings were eaten and when, starting with one, and logs them. */
export function AteDialog({ recipe, day: initialDay, onClose, onLogged, onSignedOut }: DialogProps) {
  const [typed, setTyped] = useState('1')
  const [day, setDay] = useState(initialDay ?? today)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const servings = readServings(typed)

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    if (servings === null || !isDay(day)) return
    setBusy(true)
    setError(null)
    try {
      await addLogEntry({ day, recipe_id: recipe.id, servings })
      onLogged(day)
    } catch (failure) {
      if (failure instanceof SignedOutError) return onSignedOut()
      setBusy(false)
      if (failure instanceof NotFoundError) setError("This recipe is gone, or it isn't shared with you any more.")
      else setError(failure instanceof Error ? failure.message : String(failure))
    }
  }

  return (
    <Dialog title={`Log “${recipe.title}”`} busy={busy} onClose={onClose}>
      <form noValidate onSubmit={(event) => void handleSubmit(event)}>
        <ServingsField
          id="ate-servings"
          value={typed}
          problem={servings === null ? 'Write a number up to 20, like 1, 1.5 or ½.' : undefined}
          onChange={setTyped}
        />
        <Field id="ate-day" label="Day" problem={isDay(day) ? undefined : 'Choose a day.'}>
          <input id="ate-day" type="date" value={day} onChange={(event) => setDay(event.target.value)} />
        </Field>
        <p className="eaten" aria-live="polite">
          {servings !== null && `About ${writeNutrition(scale(recipe.nutrition, servings))}`}
        </p>
        {error && <p role="alert">Not logged: {error}</p>}
        <div className="dialog-actions">
          <button type="button" disabled={busy} onClick={onClose}>
            Cancel
          </button>
          <button type="submit" className="primary" disabled={busy || servings === null || !isDay(day)}>
            Log it
          </button>
        </div>
      </form>
    </Dialog>
  )
}
