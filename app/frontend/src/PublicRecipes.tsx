import { useEffect, useState } from 'react'
import { useParams } from 'react-router'
import { copyPublicRecipe, fetchPublic, fetchPublicRecipe, PUBLIC_LIST, publicPage, SignedOutError, type PublicCard } from './api'
import BackLink from './BackLink'
import { useLanguage } from './language'
import OpenRecipe from './OpenRecipe'
import { describeProblem } from './problems'
import { byLanguage } from './recipe-filters'
import RecipeGrid from './RecipeGrid'
import SaveCopy from './SaveCopy'
import { useTexts } from './texts'

type Load = { kind: 'loading' } | { kind: 'error'; error: unknown } | { kind: 'loaded'; recipes: PublicCard[] }

type Props = {
  /** Called when the API says the session has ended. */
  onSignedOut: () => void
}

/** The public recipes, on the Recipes page. */
export default function PublicRecipes({ onSignedOut }: Props) {
  const t = useTexts()
  const language = useLanguage()
  const [load, setLoad] = useState<Load>({ kind: 'loading' })

  useEffect(() => {
    let current = true
    fetchPublic()
      .then((recipes) => current && setLoad({ kind: 'loaded', recipes }))
      .catch((error: unknown) => {
        if (!current) return
        if (error instanceof SignedOutError) onSignedOut()
        else setLoad({ kind: 'error', error })
      })
    return () => {
      current = false
    }
  }, [onSignedOut])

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

/** `/recipes/public/:address`: one of them. */
export function PublicRecipe({ onSignedOut }: Props) {
  const t = useTexts()
  const { address = '' } = useParams()
  return (
    <OpenRecipe
      key={address}
      which={address}
      fetchIt={fetchPublicRecipe}
      onSignedOut={onSignedOut}
      ownerLine={() => t.recipe.from('CEPI')}
      notFound={t.recipe.notPublic}
      top={
        <BackLink to={PUBLIC_LIST} from="gallery">
          {t.back}
        </BackLink>
      }
    >
      <SaveCopy save={() => copyPublicRecipe(address)} onSignedOut={onSignedOut} />
    </OpenRecipe>
  )
}
