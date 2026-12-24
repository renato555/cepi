import { useId, useLayoutEffect, useRef, useState } from 'react'
import { Link, useNavigationType, useSearchParams } from 'react-router'
import { MEAL_LABELS, type PublicCard, type RecipeCard } from './api'
import type { CameFrom } from './came-from'
import Icon from './Icon'
import { LABEL_NAMES } from './meal-labels'
import { writeNutrition } from './nutrition'
import {
  applyFilters,
  NUMBER_FILTERS,
  readFilters,
  withMeal,
  withoutFilters,
  withSwitch,
  type Filtered,
} from './recipe-filters'
import RecipePhoto from './RecipePhoto'
import { recipeTint, tintStyle } from './tint'

/** A public one doesn't say whose recipe it is. */
type Listed = PublicCard & Partial<Pick<RecipeCard, 'mine' | 'owner_name'>>

/** Where the list was scrolled when a card was opened, so Back can return to the same place. */
const SCROLL_KEY = 'cepi.gallery-scroll'

type Props = {
  /** At least one. */
  recipes: Listed[]
  /** The page of the recipe with this address. */
  pageOf: (address: string) => string
}

/** Recipes as cards, with a search and the filters. */
export default function RecipeGrid({ recipes, pageOf }: Props) {
  const navigationType = useNavigationType()
  const [params, setParams] = useSearchParams()
  const change = (changed: URLSearchParams) => setParams(changed, { replace: true })
  const filterBar = useRef<HTMLDivElement>(null)
  const searchId = useId()
  const [search, setSearch] = useState('')
  const wanted = search.trim().toLowerCase()
  const found = recipes.filter(({ title, description }) => `${title} ${description}`.toLowerCase().includes(wanted))
  const filters = readFilters(params)
  const { shown, ...leftOut } = applyFilters(found, filters)

  // Coming back (browser Back or the detail page's Back): return to where the user was. The value
  // is used once; opening the list any other way starts at the top.
  useLayoutEffect(() => {
    const saved = sessionStorage.getItem(SCROLL_KEY)
    sessionStorage.removeItem(SCROLL_KEY)
    if (saved !== null && navigationType === 'POP') window.scrollTo(0, Number(saved))
  }, [navigationType])

  return (
    <>
      <div className="list-bar">
        <div className="search-field">
          <label className="visually-hidden" htmlFor={searchId}>
            Find a recipe
          </label>
          <Icon name="search" />
          <input
            id={searchId}
            type="search"
            placeholder="Find a recipe"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
        </div>
        <p className="status" role="status">
          {`${shown.length} ${shown.length === 1 ? 'recipe' : 'recipes'}`}
        </p>
      </div>
      <div className="recipe-filters" role="group" aria-label="Filters" ref={filterBar} tabIndex={-1}>
        <div className="chips" role="group" aria-label="Meal">
          {MEAL_LABELS.map((meal) => (
            <button
              key={meal}
              type="button"
              aria-pressed={filters.meal === meal}
              onClick={() => change(withMeal(params, filters.meal === meal ? null : meal))}
            >
              {LABEL_NAMES[meal]}
            </button>
          ))}
        </div>
        <div className="chips" role="group" aria-label="Time and nutrition">
          {NUMBER_FILTERS.map((filter) => {
            const on = filters.numbers.includes(filter)
            return (
              <button
                key={filter.key}
                type="button"
                aria-pressed={on}
                onClick={() => change(withSwitch(params, filter.key, !on))}
              >
                {filter.name} <span className="chip-limit">{filter.limit}</span>
              </button>
            )
          })}
        </div>
      </div>
      <p className="left-out" role="status">
        {writeLeftOut(leftOut)}
      </p>
      {found.length > 0 && shown.length === 0 && (
        <section className="empty">
          <h2>No recipe matches</h2>
          <p>{wanted ? `None that has “${search.trim()}” fits these filters.` : 'None fits all of these filters.'}</p>
          <button
            type="button"
            onClick={() => {
              change(withoutFilters(params))
              // This button goes away; the keyboard goes on where the filters are.
              filterBar.current?.focus()
            }}
          >
            Clear filters
          </button>
        </section>
      )}
      {found.length === 0 && (
        <p className="empty">No recipe has “{search.trim()}” in its title or description.</p>
      )}
      <ul className="recipe-grid">
        {shown.map((recipe) => (
          <li key={recipe.address}>
            <Card
              recipe={recipe}
              to={pageOf(recipe.address)}
              from="gallery"
              onOpen={() => sessionStorage.setItem(SCROLL_KEY, String(window.scrollY))}
            />
          </li>
        ))}
      </ul>
    </>
  )
}

/** Says how many recipes the filters can't judge, and what to do about it; empty when there are none. */
function writeLeftOut({ unknown, lacking }: Omit<Filtered<Listed>, 'shown'>): string {
  if (unknown.length === 0) return ''
  const [count, they] = unknown.length === 1 ? ['1 recipe is', 'it has'] : [`${unknown.length} recipes are`, 'they have']
  const why = `${count} left out because ${they} no ${lacking.join(' or ')} yet.`
  // Nobody can do anything about it on a public one.
  if (unknown.some((recipe) => recipe.mine === undefined)) return why
  // Only the owner of a recipe can have it filled in.
  const ask = unknown.every((recipe) => recipe.mine) ? 'Ask Claude' : "Each recipe's owner can ask Claude"
  return `${why} ${ask} to fill that in.`
}

type CardProps = {
  recipe: Listed
  to: string
  /** The page the card is on. */
  from: CameFrom['from']
  onOpen?: () => void
}

export function Card({ recipe, to, from, onOpen }: CardProps) {
  return (
    <article className="recipe-card">
      <div className="card-photo tinted" style={tintStyle(recipeTint(recipe.title))}>
        <RecipePhoto url={recipe.image_url} />
        <p className="recipe-time">
          <Icon name="clock" />
          <span className="visually-hidden">Total time: </span>
          {recipe.total_time}
        </p>
      </div>
      <div className="recipe-body">
        <h2 className="recipe-title">
          {/* Stretched over the whole card (CSS). */}
          <Link
            className="card-link"
            to={to}
            state={{ from } satisfies CameFrom}
            onClick={onOpen}
          >
            {recipe.title}
          </Link>
        </h2>
        {recipe.mine === false && <p className="recipe-owner">From {recipe.owner_name}</p>}
        {recipe.description && <p className="recipe-description">{recipe.description}</p>}
        {recipe.nutrition && (
          <p className="recipe-nutrition">
            <span className="visually-hidden">Estimate per serving: </span>
            <span aria-hidden="true">≈ </span>
            {writeNutrition(recipe.nutrition, ['calories', 'protein'])}
          </p>
        )}
      </div>
    </article>
  )
}
