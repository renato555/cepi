import { useEffect, useState, type ReactNode } from 'react'
import { useParams } from 'react-router'
import { copyPublicRecipe, fetchPublicRecipe, NotFoundError, type RecipeInFull } from './api'
import { RecipeView } from './RecipeDetail'
import SaveCopy from './SaveCopy'

type Load =
  | { kind: 'loading' }
  | { kind: 'not-found' }
  | { kind: 'error'; message: string }
  | { kind: 'loaded'; recipe: RecipeInFull }

type Props = {
  token: string
  /** Something to say above the recipe, such as why signing in didn't work. */
  notice?: string | null
  /** What the reader can do with it. */
  children: ReactNode
}

/** `/shared/:token`: a recipe behind its public link, for anyone. Works outside the router too. */
export default function PublicRecipe({ token, notice, children }: Props) {
  const [load, setLoad] = useState<Load>({ kind: 'loading' })

  useEffect(() => {
    let active = true
    fetchPublicRecipe(token)
      .then((recipe) => active && setLoad({ kind: 'loaded', recipe }))
      .catch((error: unknown) => {
        if (!active) return
        if (error instanceof NotFoundError) setLoad({ kind: 'not-found' })
        else setLoad({ kind: 'error', message: String(error) })
      })
    return () => {
      active = false
    }
  }, [token])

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
      <meta name="robots" content="noindex" />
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
          <p>This link doesn't work, or it has been turned off.</p>
        </section>
      )}
      {load.kind === 'loaded' && (
        <RecipeView recipe={load.recipe} ownerLine={load.recipe.owner_name && `Shared by ${load.recipe.owner_name}`}>
          {children}
        </RecipeView>
      )}
    </main>
  )
}

/** The same page for someone who is signed in: they can save a copy at once. */
export function PublicRecipePage({ onSignedOut }: { onSignedOut: () => void }) {
  const { token = '' } = useParams()
  return (
    <PublicRecipe key={token} token={token}>
      <SaveCopy save={() => copyPublicRecipe(token)} onSignedOut={onSignedOut} />
    </PublicRecipe>
  )
}
