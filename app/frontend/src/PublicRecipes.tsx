import { useEffect, useState } from 'react'
import { useParams } from 'react-router'
import { copyPublicRecipe, fetchPublic, fetchPublicRecipe, PUBLIC_LIST, publicPage, type PublicCard } from './api'
import BackLink from './BackLink'
import OpenRecipe from './OpenRecipe'
import RecipeGrid from './RecipeGrid'
import SaveCopy, { SignInToSave } from './SaveCopy'

type Load = { kind: 'loading' } | { kind: 'error'; message: string } | { kind: 'loaded'; recipes: PublicCard[] }

/** The public recipes, on the Recipes page of anyone, signed in or not. */
export default function PublicRecipes() {
  const [load, setLoad] = useState<Load>({ kind: 'loading' })

  useEffect(() => {
    let current = true
    fetchPublic()
      .then((recipes) => current && setLoad({ kind: 'loaded', recipes }))
      .catch((error: unknown) => current && setLoad({ kind: 'error', message: String(error) }))
    return () => {
      current = false
    }
  }, [])

  switch (load.kind) {
    case 'loading':
      return <p className="status">Loading the recipes…</p>
    case 'error':
      return <p role="alert">Couldn't load the recipes: {load.message}</p>
    case 'loaded':
      if (load.recipes.length > 0) return <RecipeGrid recipes={load.recipes} pageOf={publicPage} />
      return (
        <section className="empty">
          <h2>No public recipes yet</h2>
          <p>Recipes that anyone can try will show up here.</p>
        </section>
      )
  }
}

type PageProps = {
  /** Called when the API says the session has ended; missing for someone who isn't signed in. */
  onSignedOut?: () => void
  /** Something to say above the recipe, such as why signing in didn't work. */
  notice?: string | null
}

/** `/recipes/public/:address`: one of them. */
export function PublicRecipe({ onSignedOut, notice }: PageProps) {
  const { address = '' } = useParams()
  return (
    <OpenRecipe
      key={address}
      which={address}
      fetchIt={fetchPublicRecipe}
      ownerLine={() => 'From CEPI'}
      notice={notice}
      notFound="It isn't public, or not any more."
      top={
        <BackLink to={PUBLIC_LIST} from="gallery">
          Back
        </BackLink>
      }
    >
      {onSignedOut ? <SaveCopy save={() => copyPublicRecipe(address)} onSignedOut={onSignedOut} /> : <SignInToSave />}
    </OpenRecipe>
  )
}
