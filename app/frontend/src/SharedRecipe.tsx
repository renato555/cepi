import type { ReactNode } from 'react'
import { useParams } from 'react-router'
import { copySharedRecipe, fetchSharedRecipe } from './api'
import OpenRecipe from './OpenRecipe'
import SaveCopy, { SignInToSave } from './SaveCopy'
import { useTexts } from './texts'

type Props = {
  /** Called when the API says the session has ended; missing for someone who isn't signed in. */
  onSignedOut?: () => void
  notice?: ReactNode
}

/** `/shared/:token`: a recipe behind its link, for anyone. */
export default function SharedRecipe({ onSignedOut, notice }: Props) {
  const t = useTexts()
  const { token = '' } = useParams()
  return (
    <OpenRecipe
      key={token}
      which={token}
      fetchIt={fetchSharedRecipe}
      ownerLine={({ owner_name }) => (owner_name ? t.recipe.sharedBy(owner_name) : null)}
      notFound={t.recipe.linkOff}
      notice={notice}
      // Only who has the link should find it.
      top={<meta name="robots" content="noindex" />}
    >
      {onSignedOut ? <SaveCopy save={() => copySharedRecipe(token)} onSignedOut={onSignedOut} /> : <SignInToSave />}
    </OpenRecipe>
  )
}
