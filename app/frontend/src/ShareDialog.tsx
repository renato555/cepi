import { useEffect, useState } from 'react'
import {
  fetchSharing,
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
import { describeProblem } from './problems'
import { useTexts } from './texts'

type Props = {
  recipe: RecipeDetail
  onClose: () => void
  onSignedOut: () => void
}

/** Who can read the recipe: the household always, and anyone with the public link while it is on. */
export default function ShareDialog({ recipe, onClose, onSignedOut }: Props) {
  const t = useTexts()
  const [sharing, setSharing] = useState<Sharing | null>(null)
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<unknown>(null)

  useEffect(() => {
    let active = true
    fetchSharing(recipe.id)
      .then((loaded) => active && setSharing(loaded))
      .catch((error: unknown) => {
        if (!active) return
        if (error instanceof SignedOutError) onSignedOut()
        else setProblem(error)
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
      else setProblem(error)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal title={t.share.title(recipe.title)} className="share-dialog" onClose={onClose}>
      {problem !== null && (
        <p role="alert" className="problem">
          {describeProblem(t, problem, t.problems.recipeGone)}
        </p>
      )}
      {!sharing && problem === null && <p className="status">{t.loading}</p>}
      {sharing?.link && (
        <>
          <p className="hint">{t.share.on}</p>
          <Copyable text={sharing.link} what="link" />
          <button type="button" disabled={busy} onClick={() => void run(() => turnLinkOff(recipe.id))}>
            {t.share.turnOff}
          </button>
        </>
      )}
      {sharing && !sharing.link && (
        <>
          <p className="hint">{t.share.off}</p>
          <button type="button" className="primary" disabled={busy} onClick={() => void run(() => turnLinkOn(recipe.id))}>
            {t.share.create}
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
            {t.share.public}
            <span className="hint"> {t.share.publicText}</span>
          </span>
        </label>
      )}
      <div className="dialog-actions">
        <button type="button" onClick={onClose}>
          {t.done}
        </button>
      </div>
    </Modal>
  )
}
