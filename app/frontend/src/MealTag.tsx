import type { MealLabel } from './api'
import { LABEL_NAMES } from './meal-labels'

/** Which meal of the day it is. */
export default function MealTag({ label }: { label: MealLabel }) {
  return <p className={`meal-label meal-${label}`}>{LABEL_NAMES[label]}</p>
}
