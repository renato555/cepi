import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { fetchRecipes, recipePage, SignedOutError, type RecipeCard } from './api'
import { InvitationNotice } from './Invitations'
import PublicRecipes from './PublicRecipes'
import PublicSample from './PublicSample'
import { withSwitch } from './recipe-filters'
import RecipeGrid from './RecipeGrid'

type Load =
  | { kind: 'loading' }
  | { kind: 'error'; message: string }
  | { kind: 'loaded'; recipes: RecipeCard[] }

/** Whose recipes the page shows. In the address, so that Back finds them again; without either, the household's. */
const MINE = 'mine'
const PUBLIC = 'public'

type Props = {
  /** Called when the API says the session has ended. */
  onSignedOut: () => void
}

/** `/recipes`: the recipes of the user's household, their own included, or the public ones, as a card grid. */
export default function Gallery({ onSignedOut }: Props) {
  const [params, setParams] = useSearchParams()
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

  const recipes = load.kind === 'loaded' ? load.recipes : []
  // Without anyone else's, the household's are the user's own.
  const shared = recipes.some((recipe) => !recipe.mine)
  const showing = params.has(PUBLIC) ? PUBLIC : !shared || params.has(MINE) ? MINE : null
  const listed = showing === MINE ? recipes.filter((recipe) => recipe.mine) : recipes
  const choices = [
    ...(shared ? [{ name: 'Household', key: null }] : []),
    { name: 'Mine', key: MINE },
    { name: 'Public', key: PUBLIC },
  ]
  const show = (key: string | null) =>
    setParams(withSwitch(withSwitch(params, MINE, shared && key === MINE), PUBLIC, key === PUBLIC), { replace: true })

  function own() {
    if (load.kind === 'loading') return <p className="status">Loading the recipes…</p>
    if (load.kind === 'error') return <p role="alert">Couldn't load the recipes: {load.message}</p>
    if (listed.length > 0) return <RecipeGrid recipes={listed} pageOf={recipePage} />
    if (recipes.length > 0) {
      return (
        <section className="empty">
          <h2>No recipes of your own yet</h2>
          <p>Recipes you save with Claude show up here, and so do your copies of other recipes.</p>
        </section>
      )
    }
    return (
      <>
        <section className="empty">
          <h2>No recipes yet</h2>
          <p>
            Recipes come in through Claude. <Link to="/settings">Connect Claude</Link>, agree on a dish with it and say
            “save it”: the recipe shows up here.
          </p>
        </section>
        <PublicSample title="Or start with one of these" />
      </>
    )
  }

  return (
    <main className="page gallery">
      <InvitationNotice onJoined={() => setRound((n) => n + 1)} onSignedOut={onSignedOut} />
      <div className="gallery-head">
        <h1>Recipes</h1>
        {/* Until the list is there, nobody knows whether a household is among the choices. */}
        <div
          className="filter"
          role="group"
          aria-label="Whose recipes"
          style={{ visibility: load.kind === 'loading' ? 'hidden' : undefined }}
        >
          {choices.map(({ name, key }) => (
            <button key={name} type="button" aria-pressed={showing === key} onClick={() => show(key)}>
              {name}
            </button>
          ))}
        </div>
      </div>
      {showing === PUBLIC ? <PublicRecipes /> : own()}
    </main>
  )
}
