import { useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { addLogEntry, NotFoundError, SignedOutError, type RecipeDetail } from './api'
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
          recipe={recipe}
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
        {logged && (
          <>
            Logged for {nearName(logged)?.toLowerCase() ?? writeDay(logged)}.{' '}
            <Link to={`/log/${logged}`}>See the log</Link>
          </>
        )}
      </p>
    </>
  )
}

type DialogProps = Props & { onClose: () => void; onLogged: (day: string) => void }

function AteDialog({ recipe, onClose, onLogged, onSignedOut }: DialogProps) {
  const [typed, setTyped] = useState('1')
  const [day, setDay] = useState(today)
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
          {servings !== null && `About ${writeNutrition(scale(recipe.nutrition!, servings))}`}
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
