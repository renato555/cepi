import { useEffect, useState, type ReactNode } from 'react'
import { NotFoundError, type MealLabel, type RecipeInFull } from './api'
import { RecipeView } from './RecipeDetail'

type Readable = Omit<RecipeInFull, 'owner_name'> & { owner_name?: string | null; meals?: MealLabel[] }

type Load =
  | { kind: 'loading' }
  | { kind: 'not-found' }
  | { kind: 'error'; message: string }
  | { kind: 'loaded'; recipe: Readable }

type Props = {
  /** What `fetchIt` finds it by. */
  which: string
  /** Always the same function: the recipe is loaded again when it changes. */
  fetchIt: (which: string) => Promise<Readable>
  ownerLine: (recipe: Readable) => string | null
  /** Why there may be nothing. */
  notFound: string
  /** Something to say above the recipe, such as why signing in didn't work. */
  notice?: string | null
  /** Above everything. */
  top?: ReactNode
  /** What the reader can do with it. */
  children: ReactNode
}

/** The page of a recipe that anyone can read. */
export default function OpenRecipe({ which, fetchIt, ownerLine, notFound, notice, top, children }: Props) {
  const [load, setLoad] = useState<Load>({ kind: 'loading' })

  useEffect(() => {
    window.scrollTo(0, 0)
    let active = true
    fetchIt(which)
      .then((recipe) => active && setLoad({ kind: 'loaded', recipe }))
      .catch((error: unknown) => {
        if (!active) return
        if (error instanceof NotFoundError) setLoad({ kind: 'not-found' })
        else setLoad({ kind: 'error', message: String(error) })
      })
    return () => {
      active = false
    }
  }, [which, fetchIt])

  const title = load.kind === 'loaded' ? load.recipe.title : null
  useEffect(() => {
    if (title === null) return
    document.title = `${title} · CEPI`
    return () => {
      document.title = 'CEPI'
    }
  }, [title])

  return (
    <main className="page">
      {top}
      {notice && (
        <p role="alert" className="notice">
          {notice}
        </p>
      )}
      {load.kind === 'loading' && <p className="status">Loading the recipe…</p>}
      {load.kind === 'error' && <p role="alert">Couldn't load this recipe: {load.message}</p>}
      {load.kind === 'not-found' && (
        <section className="empty">
          <h2>Recipe not found</h2>
          <p>{notFound}</p>
        </section>
      )}
      {load.kind === 'loaded' && (
        <RecipeView recipe={load.recipe} ownerLine={ownerLine(load.recipe)} meals={load.recipe.meals}>
          {children}
        </RecipeView>
      )}
    </main>
  )
}
