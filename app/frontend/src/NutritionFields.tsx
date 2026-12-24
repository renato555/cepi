import type { Nutrient } from './api'
import Field from './Field'
import { NUTRIENTS, type TypedNutrition } from './nutrition'
import { useTexts } from './texts'

type Props = {
  /** The inputs' ids are this and the value's name: "nutrition-protein". */
  id: string
  values: TypedNutrition
  problems: Partial<Record<string, string>>
  onChange: (nutrient: Nutrient, value: string) => void
}

/** Inputs for the four values. */
export default function NutritionFields({ id, values, problems, onChange }: Props) {
  const t = useTexts()
  return (
    <div className="nutrition-fields">
      {NUTRIENTS.map(({ key, unit }) => {
        const field = `${id}-${key}`
        const problem = problems[field]
        return (
          <Field key={key} id={field} label={`${t.nutrients[key]} (${unit})`} problem={problem}>
            <input
              id={field}
              inputMode="decimal"
              autoComplete="off"
              aria-invalid={problem ? true : undefined}
              aria-describedby={problem ? `${field}-problem` : undefined}
              value={values[key]}
              onChange={(event) => onChange(key, event.target.value)}
            />
          </Field>
        )
      })}
    </div>
  )
}
