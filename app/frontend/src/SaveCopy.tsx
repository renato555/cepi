import { useState } from 'react'
import { useNavigate } from 'react-router'
import { NotFoundError, recipePage, SignedOutError, type RecipeDetail } from './api'

type Props = {
  save: () => Promise<RecipeDetail>
  onSignedOut: () => void
}

/** Makes someone else's recipe the user's own, and opens the copy. */
export default function SaveCopy({ save, onSignedOut }: Props) {
  const navigate = useNavigate()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function handleSave() {
    setBusy(true)
    setError(null)
    try {
      navigate(recipePage((await save()).address))
    } catch (failure) {
      if (failure instanceof SignedOutError) return onSignedOut()
      setBusy(false)
      if (failure instanceof NotFoundError) setError("This recipe is gone, or you can't read it any more.")
      else setError(failure instanceof Error ? failure.message : String(failure))
    }
  }

  return (
    <>
      <button type="button" disabled={busy} onClick={() => void handleSave()}>
        {busy ? 'Saving…' : 'Save a copy'}
      </button>
      {error && <p role="alert">Not saved: {error}</p>}
    </>
  )
}
