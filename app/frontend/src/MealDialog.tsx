import { useEffect, useState, type FormEvent } from 'react'
import {
  changePlan,
  fetchRecipes,
  MAX_MEAL_TEXT,
  MAX_SERVINGS_TO_COOK,
  MEAL_LABELS,
  SignedOutError,
  type Meal,
  type MealContent,
  type MealLabel,
  type RecipeCard,
} from './api'
import { isDay } from './days'
import DayField from './DayField'
import Dialog from './Dialog'
import Field from './Field'
import { LABEL_NAMES } from './meal-labels'
import RecipeSuggestions from './RecipeSuggestions'

const SHOWN_SUGGESTIONS = 5

/** A recipe to plan. */
type Choice = Pick<RecipeCard, 'id' | 'title' | 'servings'>

/** Null when it isn't a number of servings that can be cooked. */
function readCount(typed: string): number | null {
  const count = Number(typed)
  return /^\s*\d+\s*$/.test(typed) && count >= 1 && count <= MAX_SERVINGS_TO_COOK ? count : null
}

type Props = {
  /** The day a new meal starts with. */
  day: string
  /** The meal to change; without one, a new one is added. */
  meal?: Meal
  /** Plans this recipe, without asking what. */
  recipe?: Choice
  onClose: () => void
  /** Called with the meal's day once it is saved. */
  onSaved: (day: string) => void
  onSignedOut: () => void
}

/** Adds a meal to the plan, or changes or moves one. */
export default function MealDialog({ day: initialDay, meal, recipe, onClose, onSaved, onSignedOut }: Props) {
  const [text, setText] = useState(meal?.title ?? recipe?.title ?? '')
  // The recipe that is planned; null for a text. `null` as its id: it was one that isn't there any more.
  const [chosen, setChosen] = useState<{ id: string | null } | null>(
    recipe ? { id: recipe.id } : meal?.from_recipe ? { id: meal.recipe?.id ?? null } : null,
  )
  const [day, setDay] = useState(meal?.day ?? initialDay)
  const [label, setLabel] = useState<MealLabel | null>(meal ? meal.label : 'dinner')
  const [servings, setServings] = useState(String(meal?.servings ?? recipe?.servings ?? ''))
  const [leftovers, setLeftovers] = useState(meal?.leftovers ?? false)

  const [recipes, setRecipes] = useState<RecipeCard[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const fixed = recipe !== undefined
  useEffect(() => {
    // Only suggestions: without them a meal can still be a text.
    if (!fixed) fetchRecipes().then(setRecipes, () => {})
  }, [fixed])

  const wanted = text.trim().toLowerCase()
  const suiting = recipes.filter((each) => label !== null && each.meals.includes(label))
  // Nothing typed yet: all that suit the meal, or all there are when none does. Then what has the title, those that
  // suit the meal first.
  const suggestions = chosen
    ? []
    : wanted
      ? [...suiting, ...recipes.filter((each) => !suiting.includes(each))]
          .filter((each) => each.title.toLowerCase().includes(wanted))
          .slice(0, SHOWN_SUGGESTIONS)
      : suiting.length > 0
        ? suiting
        : recipes

  const count = readCount(servings)
  const cooked = chosen !== null && !leftovers
  const textProblem = wanted === ''
  const invalid = textProblem || !isDay(day) || (cooked && count === null)

  function choose(choice: Choice) {
    setText(choice.title)
    setChosen({ id: choice.id })
    setServings(String(choice.servings))
  }

  /** What is planned, for the API. */
  function content(): MealContent {
    if (!chosen) return { text: text.trim() }
    const portions = leftovers ? { leftovers } : { leftovers, servings: count! }
    return chosen.id === null ? portions : { recipe_id: chosen.id, ...portions }
  }

  /** Whether the form says something else than the meal, the day and label aside. */
  const contentChanged =
    !meal ||
    (chosen
      ? !meal.from_recipe ||
        chosen.id !== (meal.recipe?.id ?? null) ||
        leftovers !== meal.leftovers ||
        (cooked && count !== meal.servings)
      : meal.from_recipe || text.trim() !== meal.title)

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    if (invalid) return
    setBusy(true)
    setError(null)
    try {
      if (meal) {
        // Only what the user changed, not what others did since.
        const changed = {
          ...(day !== meal.day && { day }),
          ...(label !== meal.label && { label: label ?? ('none' as const) }),
          ...(contentChanged && content()),
        }
        if (Object.keys(changed).length > 0) {
          const answer = await changePlan({ change: [{ id: meal.id, ...changed }] })
          if (answer.not_found.length > 0) {
            setBusy(false)
            return setError('Someone removed this meal in the meantime.')
          }
        }
      } else {
        await changePlan({ add: [{ day, label, ...content() }] })
      }
      onSaved(day)
    } catch (failure) {
      if (failure instanceof SignedOutError) return onSignedOut()
      setBusy(false)
      setError(failure instanceof Error ? failure.message : String(failure))
    }
  }

  return (
    <Dialog title={meal ? 'Change meal' : fixed ? `Plan “${recipe.title}”` : 'Add a meal'} busy={busy} onClose={onClose}>
      <form noValidate onSubmit={(event) => void handleSubmit(event)}>
        {/* Before what depends on the meal, so that it stays where it is when the suggestions change. */}
        <div className="meal-when">
          <DayField id="meal-day" coming value={day} onChange={setDay} />
          <Field id="meal-label" label="Meal">
            <select
              id="meal-label"
              value={label ?? ''}
              onChange={(event) => setLabel((event.target.value || null) as MealLabel | null)}
            >
              {MEAL_LABELS.map((each) => (
                <option key={each} value={each}>
                  {LABEL_NAMES[each]}
                </option>
              ))}
              <option value="">Any time</option>
            </select>
          </Field>
        </div>
        {!fixed && (
          <Field id="meal-what" label="What">
            <input
              id="meal-what"
              data-focus-first
              autoComplete="off"
              maxLength={MAX_MEAL_TEXT}
              aria-describedby="meal-what-hint"
              value={text}
              onChange={(event) => {
                setText(event.target.value)
                setChosen(null)
              }}
            />
            <p id="meal-what-hint" className="hint">
              {chosen
                ? chosen.id === null
                  ? "Its recipe isn't available any more."
                  : 'One of your household’s recipes.'
                : 'Find a recipe by its title, or write anything, like “eating out”.'}
            </p>
          </Field>
        )}
        <RecipeSuggestions
          // Another list starts at its top.
          key={wanted ? 'found' : label}
          label={wanted || !label || suiting.length === 0 ? 'Recipes' : `Recipes for ${LABEL_NAMES[label].toLowerCase()}`}
          recipes={suggestions}
          onChoose={choose}
        />
        {chosen && (
          <>
            {!leftovers && (
              <Field
                id="meal-servings"
                label="Servings to cook"
                problem={count === null ? `Write a whole number from 1 to ${MAX_SERVINGS_TO_COOK}.` : undefined}
              >
                <input
                  id="meal-servings"
                  inputMode="numeric"
                  autoComplete="off"
                  aria-invalid={count === null ? true : undefined}
                  aria-describedby={count === null ? 'meal-servings-problem' : undefined}
                  value={servings}
                  onChange={(event) => setServings(event.target.value)}
                />
              </Field>
            )}
            <label className="check switch">
              <input type="checkbox" checked={leftovers} onChange={(event) => setLeftovers(event.target.checked)} />
              Leftovers: already cooked for an earlier meal
            </label>
          </>
        )}
        {error && <p role="alert">Not saved: {error}</p>}
        <div className="dialog-actions">
          <button type="button" disabled={busy} onClick={onClose}>
            Cancel
          </button>
          <button type="submit" className="primary" disabled={busy || invalid}>
            {meal ? 'Save' : 'Add'}
          </button>
        </div>
      </form>
    </Dialog>
  )
}
