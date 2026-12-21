import { useEffect, useLayoutEffect, useState } from 'react'
import { Link, useNavigationType } from 'react-router'
import { fetchRecipes, SignedOutError, type RecipeCard } from './api'
import type { CameFrom } from './came-from'
import RecipePhoto from './RecipePhoto'

/** Where the gallery was scrolled when a card was opened, so Back can return to the same place. */
const SCROLL_KEY = 'cepi.gallery-scroll'

/** Marks a page opened from the gallery, so its Back can go back in history. */
const FROM_GALLERY = { from: 'gallery' } satisfies CameFrom

type Load =
  | { kind: 'loading' }
  | { kind: 'error'; message: string }
  | { kind: 'loaded'; recipes: RecipeCard[] }

type Props = {
  /** Called when the API says the session has ended. */
  onSignedOut: () => void
}

/** The signed-in user's recipes as a card grid. */
export default function Gallery({ onSignedOut }: Props) {
  const [load, setLoad] = useState<Load>({ kind: 'loading' })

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
  }, [onSignedOut])

  if (load.kind === 'loading') {
    return (
      <main className="page">
        <p className="status">Loading your recipes…</p>
      </main>
    )
  }
  if (load.kind === 'error') {
    return (
      <main className="page">
        <p role="alert">Couldn't load your recipes: {load.message}</p>
      </main>
    )
  }
  if (load.recipes.length === 0) {
    return (
      <main className="page">
        <section className="empty">
          <h2>No recipes yet</h2>
          <p>
            Recipes come in through Claude. <Link to="/settings">Connect Claude</Link>, agree on a dish with it and say
            “save it”: the recipe shows up here.
          </p>
        </section>
      </main>
    )
  }
  return <RecipeGrid recipes={load.recipes} />
}

function RecipeGrid({ recipes }: { recipes: RecipeCard[] }) {
  const navigationType = useNavigationType()

  // Coming back (browser Back or the detail page's Back): return to where the user was. The value
  // is used once; opening the gallery any other way starts at the top.
  useLayoutEffect(() => {
    const saved = sessionStorage.getItem(SCROLL_KEY)
    sessionStorage.removeItem(SCROLL_KEY)
    if (saved !== null && navigationType === 'POP') window.scrollTo(0, Number(saved))
  }, [navigationType])

  return (
    <main className="page">
      <p className="status">{`${recipes.length} ${recipes.length === 1 ? 'recipe' : 'recipes'}`}</p>
      <ul className="recipe-grid">
        {recipes.map((recipe) => (
          <li key={recipe.id}>
            <Card recipe={recipe} />
          </li>
        ))}
      </ul>
    </main>
  )
}

function Card({ recipe }: { recipe: RecipeCard }) {
  return (
    <article className="recipe-card">
      <RecipePhoto url={recipe.image_url} />
      <div className="recipe-body">
        <h2 className="recipe-title">
          {/* Stretched over the whole card (CSS). */}
          <Link
            className="card-link"
            to={`/recipes/${encodeURIComponent(recipe.slug)}`}
            state={FROM_GALLERY}
            onClick={() => sessionStorage.setItem(SCROLL_KEY, String(window.scrollY))}
          >
            {recipe.title}
          </Link>
        </h2>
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
