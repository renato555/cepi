// The filters on the Recipes page: what each asks of a recipe, and how they are written in the address.

import { MEAL_LABELS, type PublicCard, type MealLabel } from './api'
import type { Language } from './language'

/** What a recipe may lack, so that a filter can't say whether it fits. */
type Lacking = 'meals' | 'nutrition'

type NumberFilter = {
  /** Its name in the address, and in the texts. */
  key: 'quick' | 'light' | 'protein'
  /** Null when the recipe doesn't say. */
  fits: (recipe: PublicCard) => boolean | null
}

/** They follow from a recipe's numbers; the limits are the same for everyone, and the texts name them. */
export const NUMBER_FILTERS: NumberFilter[] = [
  {
    key: 'quick',
    fits: ({ prep_minutes, cook_minutes }) => prep_minutes + cook_minutes <= 20,
  },
  {
    key: 'light',
    fits: ({ nutrition }) => nutrition && nutrition.calories <= 450,
  },
  {
    key: 'protein',
    fits: ({ nutrition }) => nutrition && nutrition.protein >= 30,
  },
]

const MEAL = 'meal'

/** One meal at most, and any of the others. */
export type Filters = { meal: MealLabel | null; numbers: NumberFilter[] }

export const readFilters = (params: URLSearchParams): Filters => ({
  meal: MEAL_LABELS.find((meal) => meal === params.get(MEAL)) ?? null,
  numbers: NUMBER_FILTERS.filter(({ key }) => params.has(key)),
})

/** The address's parameters with this meal, or without one. */
export function withMeal(params: URLSearchParams, meal: MealLabel | null): URLSearchParams {
  const changed = new URLSearchParams(params)
  if (meal) changed.set(MEAL, meal)
  else changed.delete(MEAL)
  return changed
}

/** The address's parameters with this one switched on or off. */
export function withSwitch(params: URLSearchParams, key: string, on: boolean): URLSearchParams {
  const changed = new URLSearchParams(params)
  if (on) changed.set(key, '')
  else changed.delete(key)
  return changed
}

export function withoutFilters(params: URLSearchParams): URLSearchParams {
  const changed = withMeal(params, null)
  for (const { key } of NUMBER_FILTERS) changed.delete(key)
  return changed
}

/** Those in the reader's language first, otherwise as they were. */
export const byLanguage = <Card extends PublicCard>(recipes: Card[], language: Language): Card[] => [
  ...recipes.filter((recipe) => recipe.language === language),
  ...recipes.filter((recipe) => recipe.language !== language),
]

export type Filtered<Card> = {
  shown: Card[]
  /** Those that may fit, but lack what a filter asks about. */
  unknown: Card[]
  /** What they lack. */
  lacking: Lacking[]
}

/** A recipe has to match every filter. One that fails any of them is out, whatever else it lacks. */
export function applyFilters<Card extends PublicCard>(recipes: Card[], { meal, numbers }: Filters): Filtered<Card> {
  const shown: Card[] = []
  const unknown: Card[] = []
  const lacking = new Set<Lacking>()
  for (const recipe of recipes) {
    const mealFits = meal === null || (recipe.meals.length === 0 ? null : recipe.meals.includes(meal))
    const numbersFit = numbers.map(({ fits }) => fits(recipe))
    if (mealFits === false || numbersFit.includes(false)) continue
    if (mealFits === null) lacking.add('meals')
    if (numbersFit.includes(null)) lacking.add('nutrition')
    if (mealFits === null || numbersFit.includes(null)) unknown.push(recipe)
    else shown.push(recipe)
  }
  return { shown, unknown, lacking: (['meals', 'nutrition'] as const).filter((each) => lacking.has(each)) }
}
