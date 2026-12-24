import type { RecipeNutrition } from './api'
import { NUTRIENTS, writeNumber } from './nutrition'
import { useTexts } from './texts'

type Props = {
  nutrition: RecipeNutrition | null
  /** Whether the reader can change the recipe. */
  mine: boolean
}

/** What one serving of the recipe contains; for its owner also what to do when that isn't known. */
export default function NutritionFacts({ nutrition, mine }: Props) {
  const t = useTexts()
  if (!nutrition) {
    if (!mine) return null
    return (
      <p className="nutrition-missing hint">{t.recipe.noNutrition}</p>
    )
  }
  return (
    <section className="nutrition" aria-labelledby="nutrition-heading">
      <h2 id="nutrition-heading">
        {t.recipe.perServing} <span className="hint">{t.recipe.estimate}</span>
      </h2>
      <dl className="detail-facts nutrition-facts">
        {NUTRIENTS.map(({ key, unit }) => (
          <div key={key}>
            <dt>{t.nutrients[key]}</dt>
            <dd>
              {writeNumber(t, nutrition[key], unit)} {unit}
            </dd>
          </div>
        ))}
      </dl>
      {nutrition.outdated && (
        <p className="nutrition-outdated">
          {t.recipe.outdated}
          {mine && ` ${t.recipe.outdatedFix}`}
        </p>
      )}
    </section>
  )
}
