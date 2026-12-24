import { useEffect, useState, type ReactNode } from 'react'
import { useParams } from 'react-router'
import { copyPublicRecipe, fetchPublic, fetchPublicRecipe, PUBLIC_LIST, publicPage, type PublicCard } from './api'
import BackLink from './BackLink'
import { useLanguage } from './language'
import OpenRecipe from './OpenRecipe'
import { describeProblem } from './problems'
import { byLanguage } from './recipe-filters'
import RecipeGrid from './RecipeGrid'
import SaveCopy, { SignInToSave } from './SaveCopy'
import { useTexts } from './texts'

type Load = { kind: 'loading' } | { kind: 'error'; error: unknown } | { kind: 'loaded'; recipes: PublicCard[] }

/** The public recipes, on the Recipes page of anyone, signed in or not. */
export default function PublicRecipes() {
  const t = useTexts()
  const language = useLanguage()
  const [load, setLoad] = useState<Load>({ kind: 'loading' })

  useEffect(() => {
    let current = true
    fetchPublic()
      .then((recipes) => current && setLoad({ kind: 'loaded', recipes }))
      .catch((error: unknown) => current && setLoad({ kind: 'error', error }))
    return () => {
      current = false
    }
  }, [])

  switch (load.kind) {
    case 'loading':
      return <p className="status">{t.loadingRecipes}</p>
    case 'error':
      return <p role="alert">{t.couldntLoadRecipes(describeProblem(t, load.error))}</p>
    case 'loaded':
      if (load.recipes.length > 0) return <RecipeGrid recipes={byLanguage(load.recipes, language)} pageOf={publicPage} />
      return (
        <section className="empty">
          <h2>{t.gallery.noPublic}</h2>
          <p>{t.gallery.noPublicText}</p>
        </section>
      )
  }
}

type PageProps = {
  /** Called when the API says the session has ended; missing for someone who isn't signed in. */
  onSignedOut?: () => void
  /** Something to say above the recipe, such as why signing in didn't work. */
  notice?: ReactNode
}

/** `/recipes/public/:address`: one of them. */
export function PublicRecipe({ onSignedOut, notice }: PageProps) {
  const t = useTexts()
  const { address = '' } = useParams()
  return (
    <OpenRecipe
      key={address}
      which={address}
      fetchIt={fetchPublicRecipe}
      ownerLine={() => t.recipe.from('CEPI')}
      notice={notice}
      notFound={t.recipe.notPublic}
      top={
        <BackLink to={PUBLIC_LIST} from="gallery">
          {t.back}
        </BackLink>
      }
    >
      {onSignedOut ? <SaveCopy save={() => copyPublicRecipe(address)} onSignedOut={onSignedOut} /> : <SignInToSave />}
    </OpenRecipe>
  )
}
