import type { RecipeNutrition } from './api'
import { NUTRIENTS, writeNumber } from './nutrition'

type Props = {
  nutrition: RecipeNutrition | null
  /** Whether the reader can change the recipe. */
  mine: boolean
}

/** What one serving of the recipe contains; for its owner also what to do when that isn't known. */
export default function NutritionFacts({ nutrition, mine }: Props) {
  if (!nutrition) {
    if (!mine) return null
    return (
      <p className="nutrition-missing hint">
        No nutrition yet. Ask Claude to estimate it, or fill it in under Edit.
      </p>
    )
  }
  return (
    <section className="nutrition" aria-labelledby="nutrition-heading">
      <h2 id="nutrition-heading">
        Per serving <span className="hint">(estimate)</span>
      </h2>
      <dl className="detail-facts nutrition-facts">
        {NUTRIENTS.map(({ key, label, unit }) => (
          <div key={key}>
            <dt>{label}</dt>
            <dd>
              {writeNumber(nutrition[key], unit)} {unit}
            </dd>
          </div>
        ))}
      </dl>
      {nutrition.outdated && (
        <p className="nutrition-outdated">
          The ingredients or servings changed after this was estimated, so it may no longer match.
          {mine && ' Correct or confirm it under Edit, or ask Claude to estimate it again.'}
        </p>
      )}
    </section>
  )
}
