import { useEffect, useState, type FormEvent } from 'react'
import {
  addLogEntry,
  changeLogEntry,
  fetchRecentEntries,
  InvalidFormError,
  NotFoundError,
  SignedOutError,
  type LogEntry,
  type Nutrient,
  type SomeNutrition,
} from './api'
import { isDay } from './days'
import Dialog from './Dialog'
import Field from './Field'
import { formatAmount } from './line'
import { fromTyped, NOTHING_TYPED, NUTRIENTS, readServings, scale, toTyped, writeNutrition } from './nutrition'
import NutritionFields from './NutritionFields'
import { explain, type Problems } from './recipe-form'
import ServingsField from './ServingsField'

const SHOWN_SUGGESTIONS = 5

type Props = {
  /** The entry to correct; without one, a new one is added. */
  entry?: LogEntry
  /** The day for a new entry. */
  day: string
  /** The name a new entry starts with. */
  name?: string
  onClose: () => void
  /** Called with the entry's day once it is saved. */
  onSaved: (day: string) => void
  onSignedOut: () => void
}

/** Values and the servings they are for, to work out what other servings contain. */
type Portion = { nutrition: SomeNutrition; servings: number }

const portionOf = (entry: LogEntry | undefined): Portion | null =>
  entry && entry.servings !== null ? { nutrition: entry.nutrition, servings: entry.servings } : null

/** What the fields say as numbers; anything else counts as unknown. */
function numbersIn(typed: typeof NOTHING_TYPED): SomeNutrition {
  const values = fromTyped(typed)
  const numbers = {} as SomeNutrition
  for (const { key } of NUTRIENTS) {
    const value = values[key]
    numbers[key] = typeof value === 'number' ? value : null
  }
  return numbers
}

/** Adds an entry to the log, or corrects one. */
export default function EntryDialog({ entry, day: initialDay, name: initialName = '', onClose, onSaved, onSignedOut }: Props) {
  const [name, setName] = useState(entry?.name ?? initialName)
  const [day, setDay] = useState(entry?.day ?? initialDay)
  const [nutrition, setNutrition] = useState(() => toTyped(entry?.nutrition ?? null))
  // Only when it comes from a recipe.
  const [portion, setPortion] = useState(() => portionOf(entry))
  const [servings, setServings] = useState(portion ? formatAmount(portion.servings, undefined) : '')
  const [recipeId, setRecipeId] = useState<string | null>(null)

  const [recent, setRecent] = useState<LogEntry[]>([])
  const [picked, setPicked] = useState(false)
  const [busy, setBusy] = useState(false)
  const [problems, setProblems] = useState<Problems>({})
  const [error, setError] = useState<string | null>(null)

  const adding = !entry
  useEffect(() => {
    // Only suggestions: without them the form works the same.
    if (adding) fetchRecentEntries().then(setRecent, () => {})
  }, [adding])

  const wanted = name.trim().toLowerCase()
  const suggestions = picked ? [] : recent.filter((e) => e.name.toLowerCase().includes(wanted)).slice(0, SHOWN_SUGGESTIONS)

  function pick(earlier: LogEntry) {
    setName(earlier.name)
    setNutrition(toTyped(earlier.nutrition))
    // Without a recipe to link to, only the numbers count.
    const again = earlier.recipe ? portionOf(earlier) : null
    setPortion(again)
    setServings(again ? formatAmount(again.servings, undefined) : '')
    setRecipeId(earlier.recipe?.id ?? null)
    setPicked(true)
    setProblems({})
  }

  function changeName(value: string) {
    setName(value)
    setProblems({})
    if (!adding) return
    // It is something else now; the numbers stay as a start.
    setPicked(false)
    setPortion(null)
    setRecipeId(null)
  }

  function changeServings(value: string) {
    setServings(value)
    const count = readServings(value)
    if (count !== null && portion) setNutrition(toTyped(scale(portion.nutrition, count / portion.servings)))
  }

  function changeValue(nutrient: Nutrient, value: string) {
    const changed = { ...nutrition, [nutrient]: value }
    setNutrition(changed)
    setProblems({})
    if (portion) setPortion({ nutrition: numbersIn(changed), servings: readServings(servings) ?? portion.servings })
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    const count = portion ? readServings(servings) : null
    if ((portion && count === null) || !isDay(day)) return
    setBusy(true)
    setProblems({})
    setError(null)
    const content = {
      day,
      name: name.trim(),
      nutrition: fromTyped(nutrition),
      ...(count !== null && { servings: count }),
    }
    try {
      if (entry) await changeLogEntry(entry.id, content)
      else await addLogEntry(recipeId ? { ...content, recipe_id: recipeId } : content)
      onSaved(day)
    } catch (failure) {
      if (failure instanceof SignedOutError) return onSignedOut()
      setBusy(false)
      if (failure instanceof InvalidFormError) {
        const found: Problems = {}
        for (const problem of failure.problems) {
          const [field, value] = problem.loc
          found[field === 'nutrition' && value ? `entry-${value}` : `entry-${field}`] ??= explain(problem)
        }
        setProblems(found)
      } else if (failure instanceof NotFoundError) {
        if (entry) return setError('This entry is gone.')
        setRecipeId(null)
        setPortion(null)
        setError("Its recipe can't be opened any more. Save again to log it without the recipe.")
      } else {
        setError(failure instanceof Error ? failure.message : String(failure))
      }
    }
  }

  return (
    <Dialog title={entry ? 'Change entry' : 'Add to the log'} busy={busy} onClose={onClose}>
      <form noValidate onSubmit={(event) => void handleSubmit(event)}>
        <Field id="entry-name" label="What" problem={problems['entry-name']}>
          <input
            id="entry-name"
            autoComplete="off"
            maxLength={200}
            aria-invalid={problems['entry-name'] ? true : undefined}
            aria-describedby={problems['entry-name'] ? 'entry-name-problem' : undefined}
            value={name}
            onChange={(event) => changeName(event.target.value)}
          />
        </Field>
        {suggestions.length > 0 && (
          <div className="suggestions" role="group" aria-label="Log again">
            <p className="hint">Log again</p>
            {suggestions.map((earlier) => (
              <button type="button" key={earlier.id} onClick={() => pick(earlier)}>
                <span>{earlier.name}</span> <span className="hint">{writeNutrition(earlier.nutrition)}</span>
              </button>
            ))}
          </div>
        )}
        {portion && (
          <ServingsField
            id="entry-servings"
            value={servings}
            problem={readServings(servings) === null ? 'Write a number up to 20, like 1, 1.5 or ½.' : undefined}
            onChange={changeServings}
          />
        )}
        <NutritionFields id="entry" values={nutrition} problems={problems} onChange={changeValue} />
        <p className={problems['entry-nutrition'] ? 'problem' : 'hint'} role={problems['entry-nutrition'] ? 'alert' : undefined}>
          {problems['entry-nutrition'] ?? "What you ate in all. Leave out what you don't know; one value is enough."}
        </p>
        <Field id="entry-day" label="Day" problem={isDay(day) ? problems['entry-day'] : 'Choose a day.'}>
          <input id="entry-day" type="date" value={day} onChange={(event) => setDay(event.target.value)} />
        </Field>
        {error && <p role="alert">Not saved: {error}</p>}
        <div className="dialog-actions">
          <button type="button" disabled={busy} onClick={onClose}>
            Cancel
          </button>
          <button type="submit" className="primary" disabled={busy}>
            Save
          </button>
        </div>
      </form>
    </Dialog>
  )
}
