// The four nutrition values: their names, how they are shown, and how typed ones are read.

import type { Nutrient, Nutrition, SomeNutrition } from './api'
import { parseAmount } from './line'

export const NUTRIENTS: { key: Nutrient; label: string; unit: 'kcal' | 'g' }[] = [
  { key: 'calories', label: 'Calories', unit: 'kcal' },
  { key: 'protein', label: 'Protein', unit: 'g' },
  { key: 'carbs', label: 'Carbs', unit: 'g' },
  { key: 'fat', label: 'Fat', unit: 'g' },
]

const WHOLE = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 0 })
const ONE_DECIMAL = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 1 })

/** The number to read. Estimates aren't exact, so only small ones have a decimal: "1,850", "43", "4.5". */
export function writeNumber(value: number, unit: 'kcal' | 'g'): string {
  return (unit === 'g' && value < 10 ? ONE_DECIMAL : WHOLE).format(value)
}

/** "520 kcal · 43 g protein · 60 g carbs", without what isn't known. */
export function writeNutrition(nutrition: SomeNutrition, only = NUTRIENTS.map((n) => n.key)): string {
  return NUTRIENTS.filter(({ key }) => only.includes(key) && nutrition[key] !== null)
    .map(({ key, label, unit }) => {
      const number = `${writeNumber(nutrition[key]!, unit)} ${unit}`
      return key === 'calories' ? number : `${number} ${label.toLowerCase()}`
    })
    .join(' · ')
}

// --- typed values ---------------------------------------------------------------------------------

/** The four fields as someone types them. */
export type TypedNutrition = Record<Nutrient, string>

export const NOTHING_TYPED: TypedNutrition = { calories: '', protein: '', carbs: '', fat: '' }

export function toTyped(nutrition: SomeNutrition | null): TypedNutrition {
  const typed = { ...NOTHING_TYPED }
  if (nutrition) for (const { key } of NUTRIENTS) typed[key] = nutrition[key] === null ? '' : String(nutrition[key])
  return typed
}

/** One number as people write it ("43,5", "1½"), or what was typed instead, which the API refuses. */
export function typedNumber(text: string): number | string {
  const parsed = parseAmount(text)
  return parsed?.amount !== undefined && parsed.amount_max === undefined ? parsed.amount : text.trim()
}

/** What was typed, for the API; fields with nothing in them are left out. */
export function fromTyped(typed: TypedNutrition): Partial<Record<Nutrient, number | string>> {
  const values: Partial<Record<Nutrient, number | string>> = {}
  for (const { key } of NUTRIENTS) if (typed[key].trim()) values[key] = typedNumber(typed[key])
  return values
}

/** Whether the fields still say these values. */
export function saysTheSame(typed: TypedNutrition, nutrition: Nutrition | SomeNutrition | null): boolean {
  const values = fromTyped(typed)
  return NUTRIENTS.every(({ key }) => (values[key] ?? null) === (nutrition?.[key] ?? null))
}
