import { useState } from 'react'
import { useNavigate } from 'react-router'
import { recipePage, SignedOutError, signInUrl, type RecipeDetail } from './api'
import { describeProblem } from './problems'
import { useTexts } from './texts'

type Props = {
  save: () => Promise<RecipeDetail>
  onSignedOut: () => void
}

/** Makes someone else's recipe the user's own, and opens the copy. */
export default function SaveCopy({ save, onSignedOut }: Props) {
  const t = useTexts()
  const navigate = useNavigate()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>(null)

  async function handleSave() {
    setBusy(true)
    setError(null)
    try {
      navigate(recipePage((await save()).address))
    } catch (failure) {
      if (failure instanceof SignedOutError) return onSignedOut()
      setBusy(false)
      setError(failure)
    }
  }

  return (
    <>
      <button type="button" disabled={busy} onClick={() => void handleSave()}>
        {busy ? t.saving : t.recipe.saveCopy}
      </button>
      {error !== null && (
        <p role="alert">{t.recipe.notSaved(describeProblem(t, error, t.problems.recipeGoneOrClosed))}</p>
      )}
    </>
  )
}

/** For someone who isn't signed in: it comes back to the recipe. */
export function SignInToSave() {
  const t = useTexts()
  return (
    <a className="button-quiet" href={signInUrl()}>
      {t.recipe.signInToSave}
    </a>
  )
}
