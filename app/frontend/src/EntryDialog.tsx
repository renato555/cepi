import { useEffect, useState, type FormEvent } from 'react'
import {
  addLogEntry,
  changeLogEntry,
  fetchPlan,
  fetchRecentEntries,
  fetchRecipes,
  InvalidFormError,
  NotFoundError,
  SignedOutError,
  type LogEntry,
  type Meal,
  type Nutrient,
  type RecipeCard,
  type SomeNutrition,
} from './api'
import Combobox, { type Suggestion } from './Combobox'
import { isDay } from './days'
import DayField from './DayField'
import Dialog from './Dialog'
import Field from './Field'
import { formatAmount } from './line'
import { LABEL_NAMES } from './meal-labels'
import { fromTyped, NOTHING_TYPED, NUTRIENTS, readServings, scale, toTyped, writeNutrition } from './nutrition'
import NutritionFields from './NutritionFields'
import { explain, type Problems } from './recipe-form'
import ServingsField from './ServingsField'

/** How many it suggests. Until something is typed, what was logged before leaves room for the recipes. */
const SHOWN = 20
const SHOWN_BEFORE = 6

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

/** Something to log, with what is known of it. */
type Offer = Suggestion & { nutrition: SomeNutrition; servings: number | null; recipeId: string | null }

const NOTHING_KNOWN: SomeNutrition = { calories: null, protein: null, carbs: null, fat: null }

/** What is planned for the day, what the person logged before, and the recipes of their household. */
function offersOf(planned: Meal[], recent: LogEntry[], recipes: RecipeCard[], typed: string): Offer[] {
  const photos = new Map(recipes.map((recipe) => [recipe.id, recipe.image_url]))
  const say = (what: string, nutrition: SomeNutrition | null) =>
    [what, nutrition && writeNutrition(nutrition, ['calories', 'protein'])].filter(Boolean).join(' · ')
  const offer = (
    name: string,
    what: string,
    recipeId: string | null,
    servings: number | null,
    nutrition: SomeNutrition | null,
  ): Offer => ({
    name,
    hint: say(what, nutrition),
    image: photos.get(recipeId ?? '') ?? null,
    nutrition: nutrition ?? NOTHING_KNOWN,
    servings,
    recipeId,
  })
  // One serving to start with, as when a recipe is logged from its page.
  const forToday = planned
    .filter((meal, index) => planned.findIndex((each) => each.title === meal.title) === index)
    // A text that is typed already has nothing to add.
    .filter(({ title, recipe }) => recipe || title.toLowerCase() !== typed)
    .map(({ title, label, recipe }) => {
      const what = label ? `Planned for ${LABEL_NAMES[label].toLowerCase()}` : 'Planned'
      return offer(title, what, recipe?.id ?? null, recipe && 1, recipe?.nutrition ?? null)
    })
  // Without a recipe to link to, only the numbers count.
  const before = recent
    // Another number of servings is worth offering again, the same one isn't.
    .filter(({ recipe, servings }) => !recipe || servings !== 1 || !forToday.some((each) => each.recipeId === recipe.id))
    .map(({ name, nutrition, recipe, servings }) =>
      offer(name, 'Logged before', recipe?.id ?? null, recipe && servings, nutrition),
    )
  const first = [...forToday, ...(typed ? before : before.slice(0, SHOWN_BEFORE))]
  const rest = recipes
    .filter(({ id }) => !first.some((each) => each.recipeId === id))
    .map(({ id, title, mine, owner_name, nutrition }) =>
      offer(title, mine ? 'Your recipe' : `Recipe from ${owner_name}`, id, 1, nutrition),
    )
  return [...first, ...rest]
}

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
  const [recipes, setRecipes] = useState<RecipeCard[]>([])
  const [planned, setPlanned] = useState<Meal[]>([])
  const [picked, setPicked] = useState(false)
  const [busy, setBusy] = useState(false)
  const [problems, setProblems] = useState<Problems>({})
  const [error, setError] = useState<string | null>(null)

  const adding = !entry
  useEffect(() => {
    // Only suggestions: without them the form works the same.
    if (!adding) return
    fetchRecentEntries().then(setRecent, () => {})
    fetchRecipes().then(setRecipes, () => {})
  }, [adding])
  useEffect(() => {
    if (!adding || !isDay(day)) return
    let active = true
    fetchPlan(day, day).then(
      (days) => active && setPlanned(days.flatMap(({ meals }) => meals)),
      () => active && setPlanned([]),
    )
    return () => {
      active = false
    }
  }, [adding, day])

  const offers = adding && !picked ? offersOf(planned, recent, recipes, name.trim().toLowerCase()) : []

  function pick(offer: Offer) {
    setName(offer.name)
    setNutrition(toTyped(offer.nutrition))
    setPortion(offer.servings === null ? null : { nutrition: offer.nutrition, servings: offer.servings })
    setServings(offer.servings === null ? '' : formatAmount(offer.servings, undefined))
    setRecipeId(offer.recipeId)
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
          <Combobox
            id="entry-name"
            maxLength={200}
            aria-invalid={problems['entry-name'] ? true : undefined}
            aria-describedby={problems['entry-name'] ? 'entry-name-problem' : undefined}
            atOnce
            most={SHOWN}
            suggestions={offers}
            value={name}
            onChange={changeName}
            onChoose={pick}
          />
        </Field>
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
        <DayField id="entry-day" value={day} problem={problems['entry-day']} onChange={setDay} />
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
