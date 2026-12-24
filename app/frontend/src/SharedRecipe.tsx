import { useParams } from 'react-router'
import { copySharedRecipe, fetchSharedRecipe } from './api'
import OpenRecipe from './OpenRecipe'
import SaveCopy, { SignInToSave } from './SaveCopy'

type Props = {
  /** Called when the API says the session has ended; missing for someone who isn't signed in. */
  onSignedOut?: () => void
  notice?: string | null
}

/** `/shared/:token`: a recipe behind its link, for anyone. */
export default function SharedRecipe({ onSignedOut, notice }: Props) {
  const { token = '' } = useParams()
  return (
    <OpenRecipe
      key={token}
      which={token}
      fetchIt={fetchSharedRecipe}
      ownerLine={({ owner_name }) => (owner_name ? `Shared by ${owner_name}` : null)}
      notFound="This link doesn't work, or it has been turned off."
      notice={notice}
      // Only who has the link should find it.
      top={<meta name="robots" content="noindex" />}
    >
      {onSignedOut ? <SaveCopy save={() => copySharedRecipe(token)} onSignedOut={onSignedOut} /> : <SignInToSave />}
    </OpenRecipe>
  )
}
