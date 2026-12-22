import type { RecipeCard } from './api'
import RecipePhoto from './RecipePhoto'
import { recipeTint, tintStyle } from './tint'

/** What the list shows of a recipe. */
export type SuggestedRecipe = Pick<RecipeCard, 'id' | 'title' | 'image_url' | 'mine'> & {
  owner_name: string | null
  /** To read, like "25 min"; left out when it isn't known. */
  total_time?: string
}

type Props<T extends SuggestedRecipe> = {
  /** What the list is, for screen readers. */
  label: string
  /** In the order to show them; all of them are shown, in a list that scrolls. */
  recipes: T[]
  onChoose: (recipe: T) => void
}

/** Recipes to choose one from, with their photos. Without any, there is nothing. */
export default function RecipeSuggestions<T extends SuggestedRecipe>({ label, recipes, onChoose }: Props<T>) {
  if (recipes.length === 0) return null
  return (
    <div className="recipe-suggestions" role="group" aria-label={label}>
      {recipes.map((recipe) => {
        const facts = [recipe.total_time, !recipe.mine && recipe.owner_name && `From ${recipe.owner_name}`]
        const hint = facts.filter(Boolean).join(' · ')
        return (
          <button type="button" key={recipe.id} onClick={() => onChoose(recipe)}>
            <span className="suggestion-photo tinted" style={tintStyle(recipeTint(recipe.title))} aria-hidden="true">
              <RecipePhoto url={recipe.image_url} />
            </span>
            <span>
              {hint ? `${recipe.title} ` : recipe.title}
              {hint && <span className="hint">{hint}</span>}
            </span>
          </button>
        )
      })}
    </div>
  )
}
