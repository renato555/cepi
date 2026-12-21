import { useEffect, useLayoutEffect, useState, type ReactNode } from 'react'
import { Link, NavLink, useNavigationType } from 'react-router'
import {
  fetchRecipes,
  fetchSharedWithMe,
  recipePage,
  SignedOutError,
  type RecipeCard,
  type SharedCard,
} from './api'
import type { CameFrom } from './came-from'
import RecipePhoto from './RecipePhoto'

/** Which list a page shows; also what its cards tell the recipe's page, so Back returns here. */
type List = Exclude<CameFrom['from'], 'recipe'>

/** Where the list was scrolled when a card was opened, so Back can return to the same place. */
const scrollKey = (list: List) => `cepi.${list}-scroll`

type Load =
  | { kind: 'loading' }
  | { kind: 'error'; message: string }
  | { kind: 'loaded'; recipes: (RecipeCard | SharedCard)[] }

type Props = {
  /** Called when the API says the session has ended. */
  onSignedOut: () => void
}

/** `/`: the signed-in user's recipes as a card grid. */
export default function Gallery({ onSignedOut }: Props) {
  return (
    <RecipeList list="gallery" fetchList={fetchRecipes} onSignedOut={onSignedOut}>
      <h2>No recipes yet</h2>
      <p>
        Recipes come in through Claude. <Link to="/settings">Connect Claude</Link>, agree on a dish with it and say
        “save it”: the recipe shows up here.
      </p>
    </RecipeList>
  )
}

/** `/shared-with-you`: other people's recipes that the user may read. */
export function SharedWithYou({ onSignedOut }: Props) {
  return (
    <RecipeList list="shared" fetchList={fetchSharedWithMe} onSignedOut={onSignedOut}>
      <h2>Nothing shared with you</h2>
      <p>When someone shares a recipe with your email address, it shows up here.</p>
    </RecipeList>
  )
}

type RecipeListProps = Props & {
  list: List
  fetchList: () => Promise<(RecipeCard | SharedCard)[]>
  /** What to say when there is nothing. */
  children: ReactNode
}

function RecipeList({ list, fetchList, onSignedOut, children }: RecipeListProps) {
  const [load, setLoad] = useState<Load>({ kind: 'loading' })

  useEffect(() => {
    let current = true
    fetchList()
      .then((recipes) => current && setLoad({ kind: 'loaded', recipes }))
      .catch((error: unknown) => {
        if (!current) return
        if (error instanceof SignedOutError) onSignedOut()
        else setLoad({ kind: 'error', message: String(error) })
      })
    return () => {
      current = false
    }
  }, [fetchList, onSignedOut])

  return (
    <main className="page">
      <nav className="tabs" aria-label="Recipes">
        <NavLink to="/" end>
          Your recipes
        </NavLink>
        <NavLink to="/shared-with-you">Shared with you</NavLink>
      </nav>
      {load.kind === 'loading' && <p className="status">Loading the recipes…</p>}
      {load.kind === 'error' && <p role="alert">Couldn't load the recipes: {load.message}</p>}
      {load.kind === 'loaded' && load.recipes.length === 0 && <section className="empty">{children}</section>}
      {load.kind === 'loaded' && load.recipes.length > 0 && <RecipeGrid list={list} recipes={load.recipes} />}
    </main>
  )
}

function RecipeGrid({ list, recipes }: { list: List; recipes: (RecipeCard | SharedCard)[] }) {
  const navigationType = useNavigationType()

  // Coming back (browser Back or the detail page's Back): return to where the user was. The value
  // is used once; opening the list any other way starts at the top.
  useLayoutEffect(() => {
    const saved = sessionStorage.getItem(scrollKey(list))
    sessionStorage.removeItem(scrollKey(list))
    if (saved !== null && navigationType === 'POP') window.scrollTo(0, Number(saved))
  }, [list, navigationType])

  return (
    <>
      <p className="status">{`${recipes.length} ${recipes.length === 1 ? 'recipe' : 'recipes'}`}</p>
      <ul className="recipe-grid">
        {recipes.map((recipe) => (
          <li key={recipe.id}>
            <Card list={list} recipe={recipe} />
          </li>
        ))}
      </ul>
    </>
  )
}

function Card({ list, recipe }: { list: List; recipe: RecipeCard | SharedCard }) {
  return (
    <article className="recipe-card">
      <RecipePhoto url={recipe.image_url} />
      <div className="recipe-body">
        <h2 className="recipe-title">
          {/* Stretched over the whole card (CSS). */}
          <Link
            className="card-link"
            to={recipePage(recipe.address)}
            state={{ from: list } satisfies CameFrom}
            onClick={() => sessionStorage.setItem(scrollKey(list), String(window.scrollY))}
          >
            {recipe.title}
          </Link>
        </h2>
        {'owner_name' in recipe && recipe.owner_name && <p className="recipe-owner">From {recipe.owner_name}</p>}
        {recipe.description && <p className="recipe-description">{recipe.description}</p>}
        <p className="recipe-time">
          <span className="visually-hidden">Total time: </span>
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <circle cx="12" cy="12" r="9" />
            <path d="M12 7v5l3 2" />
          </svg>
          {recipe.total_time}
        </p>
      </div>
    </article>
  )
}
