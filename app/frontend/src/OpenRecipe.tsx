import { useEffect, useState, type ReactNode } from 'react'
import { NotFoundError, SignedOutError, type MealLabel, type RecipeInFull } from './api'
import { describeProblem } from './problems'
import { RecipeView } from './RecipeDetail'
import { useTexts } from './texts'
import { useTitle } from './use-title'

type Readable = Omit<RecipeInFull, 'owner_name'> & { owner_name?: string | null; meals?: MealLabel[] }

type Load =
  | { kind: 'loading' }
  | { kind: 'not-found' }
  | { kind: 'error'; error: unknown }
  | { kind: 'loaded'; recipe: Readable }

type Props = {
  /** What `fetchIt` finds it by. */
  which: string
  /** Always the same function: the recipe is loaded again when it changes. */
  fetchIt: (which: string) => Promise<Readable>
  ownerLine: (recipe: Readable) => string | null
  /** Why there may be nothing. */
  notFound: string
  /** Called when the API says the session has ended, for a recipe that needs one. */
  onSignedOut?: () => void
  /** Something to say above the recipe, such as why signing in didn't work. */
  notice?: ReactNode
  /** Above everything. */
  top?: ReactNode
  /** What the reader can do with it. */
  children: ReactNode
}

/** The page of a recipe from outside the household: a public one, or one behind its link. */
export default function OpenRecipe({ which, fetchIt, ownerLine, notFound, onSignedOut, notice, top, children }: Props) {
  const t = useTexts()
  const [load, setLoad] = useState<Load>({ kind: 'loading' })

  useEffect(() => {
    window.scrollTo(0, 0)
    let active = true
    fetchIt(which)
      .then((recipe) => active && setLoad({ kind: 'loaded', recipe }))
      .catch((error: unknown) => {
        if (!active) return
        if (error instanceof SignedOutError && onSignedOut) onSignedOut()
        else if (error instanceof NotFoundError) setLoad({ kind: 'not-found' })
        else setLoad({ kind: 'error', error })
      })
    return () => {
      active = false
    }
  }, [which, fetchIt, onSignedOut])

  useTitle(load.kind === 'loaded' ? load.recipe.title : null)

  return (
    <main className="page">
      {top}
      {notice}
      {load.kind === 'loading' && <p className="status">{t.loadingRecipe}</p>}
      {load.kind === 'error' && <p role="alert">{t.couldntLoadRecipe(describeProblem(t, load.error))}</p>}
      {load.kind === 'not-found' && (
        <section className="empty">
          <h2>{t.recipeNotFound}</h2>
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
