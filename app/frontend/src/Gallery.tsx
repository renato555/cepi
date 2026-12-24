import { useEffect, useId, useLayoutEffect, useRef, useState } from 'react'
import { Link, useNavigationType, useSearchParams } from 'react-router'
import { fetchRecipes, MEAL_LABELS, recipePage, SignedOutError, type RecipeCard } from './api'
import type { CameFrom } from './came-from'
import Icon from './Icon'
import { InvitationNotice } from './Invitations'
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

/** Where the list was scrolled when a card was opened, so Back can return to the same place. */
const SCROLL_KEY = 'cepi.gallery-scroll'

type Load =
  | { kind: 'loading' }
  | { kind: 'error'; message: string }
  | { kind: 'loaded'; recipes: RecipeCard[] }

type Props = {
  /** Called when the API says the session has ended. */
  onSignedOut: () => void
}

/** `/recipes`: the recipes of the user's household, their own included, as a card grid. */
export default function Gallery({ onSignedOut }: Props) {
  const [load, setLoad] = useState<Load>({ kind: 'loading' })
  // One more to load the list again.
  const [round, setRound] = useState(0)

  useEffect(() => {
    let current = true
    fetchRecipes()
      .then((recipes) => current && setLoad({ kind: 'loaded', recipes }))
      .catch((error: unknown) => {
        if (!current) return
        if (error instanceof SignedOutError) onSignedOut()
        else setLoad({ kind: 'error', message: String(error) })
      })
    return () => {
      current = false
    }
  }, [onSignedOut, round])

  return (
    <main className="page gallery">
      <InvitationNotice onJoined={() => setRound((n) => n + 1)} onSignedOut={onSignedOut} />
      <h1>Recipes</h1>
      {load.kind === 'loading' && <p className="status">Loading the recipes…</p>}
      {load.kind === 'error' && <p role="alert">Couldn't load the recipes: {load.message}</p>}
      {load.kind === 'loaded' && load.recipes.length === 0 && (
        <section className="empty">
          <h2>No recipes yet</h2>
          <p>
            Recipes come in through Claude. <Link to="/settings">Connect Claude</Link>, agree on a dish with it and say
            “save it”: the recipe shows up here.
          </p>
        </section>
      )}
      {load.kind === 'loaded' && load.recipes.length > 0 && <RecipeGrid recipes={load.recipes} />}
    </main>
  )
}

/** In the address while the household's list shows only the user's own, so Back finds it again. */
const JUST_MINE = 'mine'

function RecipeGrid({ recipes }: { recipes: RecipeCard[] }) {
  const navigationType = useNavigationType()
  const [params, setParams] = useSearchParams()
  const change = (changed: URLSearchParams) => setParams(changed, { replace: true })
  const filterBar = useRef<HTMLDivElement>(null)
  // Someone whose list has only their own recipes has no use for this one.
  const canFilter = recipes.some((recipe) => !recipe.mine)
  const justMine = canFilter && params.has(JUST_MINE)
  const searchId = useId()
  const [search, setSearch] = useState('')
  const wanted = search.trim().toLowerCase()
  const listed = justMine ? recipes.filter((recipe) => recipe.mine) : recipes
  const found = listed.filter(({ title, description }) => `${title} ${description}`.toLowerCase().includes(wanted))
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
        {canFilter && (
          <div className="filter" role="group" aria-label="Whose recipes">
            <button type="button" aria-pressed={!justMine} onClick={() => change(withSwitch(params, JUST_MINE, false))}>
              Everyone's
            </button>
            <button type="button" aria-pressed={justMine} onClick={() => change(withSwitch(params, JUST_MINE, true))}>
              Just mine
            </button>
          </div>
        )}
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
      {listed.length > 0 && found.length === 0 && (
        <p className="empty">No recipe has “{search.trim()}” in its title or description.</p>
      )}
      {listed.length === 0 && (
        <section className="empty">
          <h2>No recipes of your own yet</h2>
          <p>Recipes you save with Claude show up here, and so do your copies of the others' recipes.</p>
        </section>
      )}
      <ul className="recipe-grid">
        {shown.map((recipe) => (
          <li key={recipe.id}>
            <Card recipe={recipe} />
          </li>
        ))}
      </ul>
    </>
  )
}

/** Says how many recipes the filters can't judge, and what to do about it; empty when there are none. */
function writeLeftOut({ unknown, lacking }: Omit<Filtered, 'shown'>): string {
  if (unknown.length === 0) return ''
  const [count, they] = unknown.length === 1 ? ['1 recipe is', 'it has'] : [`${unknown.length} recipes are`, 'they have']
  // Only the owner of a recipe can have it filled in.
  const ask = unknown.every((recipe) => recipe.mine) ? 'Ask Claude' : "Each recipe's owner can ask Claude"
  return `${count} left out because ${they} no ${lacking.join(' or ')} yet. ${ask} to fill that in.`
}

function Card({ recipe }: { recipe: RecipeCard }) {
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
            to={recipePage(recipe.address)}
            state={{ from: 'gallery' } satisfies CameFrom}
            onClick={() => sessionStorage.setItem(SCROLL_KEY, String(window.scrollY))}
          >
            {recipe.title}
          </Link>
        </h2>
        {!recipe.mine && <p className="recipe-owner">From {recipe.owner_name}</p>}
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
