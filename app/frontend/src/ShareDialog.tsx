import { useEffect, useState } from 'react'
import {
  fetchSharing,
  NotFoundError,
  publish,
  SignedOutError,
  turnLinkOff,
  turnLinkOn,
  unpublish,
  type RecipeDetail,
  type Sharing,
} from './api'
import Copyable from './Copyable'
import Modal from './Modal'

type Props = {
  recipe: RecipeDetail
  onClose: () => void
  onSignedOut: () => void
}

function messageOf(error: unknown): string {
  if (error instanceof NotFoundError) return 'This recipe is gone.'
  return error instanceof Error ? error.message : String(error)
}

/** Who can read the recipe: the household always, and anyone with the public link while it is on. */
export default function ShareDialog({ recipe, onClose, onSignedOut }: Props) {
  const [sharing, setSharing] = useState<Sharing | null>(null)
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)

  useEffect(() => {
    let active = true
    fetchSharing(recipe.id)
      .then((loaded) => active && setSharing(loaded))
      .catch((error: unknown) => {
        if (!active) return
        if (error instanceof SignedOutError) onSignedOut()
        else setProblem(messageOf(error))
      })
    return () => {
      active = false
    }
  }, [recipe.id, onSignedOut])

  /** Makes one change and shows what sharing looks like after it. */
  async function run(change: () => Promise<Sharing>) {
    setBusy(true)
    setProblem(null)
    try {
      setSharing(await change())
    } catch (error) {
      if (error instanceof SignedOutError) onSignedOut()
      else setProblem(messageOf(error))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal title={`Share “${recipe.title}”`} className="share-dialog" onClose={onClose}>
      {problem && (
        <p role="alert" className="problem">
          {problem}
        </p>
      )}
      {!sharing && !problem && <p className="status">Loading…</p>}
      {sharing?.link && (
        <>
          <p className="hint">
            Anyone with this link can read the recipe and sees your name. Turned off, it stops working for good.
          </p>
          <Copyable text={sharing.link} what="link" />
          <button type="button" disabled={busy} onClick={() => void run(() => turnLinkOff(recipe.id))}>
            Turn off the link
          </button>
        </>
      )}
      {sharing && !sharing.link && (
        <>
          <p className="hint">
            With a link, anyone can read the recipe without signing in, and sees your name. Whoever uses CEPI can save a
            copy. Your household reads it anyway.
          </p>
          <button type="button" className="primary" disabled={busy} onClick={() => void run(() => turnLinkOn(recipe.id))}>
            Create a link
          </button>
        </>
      )}
      {sharing && sharing.public !== null && (
        <label className="check share-public">
          <input
            type="checkbox"
            checked={sharing.public}
            disabled={busy}
            onChange={({ target }) => void run(() => (target.checked ? publish : unpublish)(recipe.id))}
          />
          <span>
            Make it public
            <span className="hint"> Anyone finds it under Public on the Recipes page, notes included, without your name.</span>
          </span>
        </label>
      )}
      <div className="dialog-actions">
        <button type="button" onClick={onClose}>
          Done
        </button>
      </div>
    </Modal>
  )
}
