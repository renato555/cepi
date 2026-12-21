import { useEffect, useId, useRef, useState } from 'react'
import {
  fetchSharing,
  NotFoundError,
  shareWithPerson,
  SignedOutError,
  stopSharingWithPerson,
  turnLinkOff,
  turnLinkOn,
  type RecipeDetail,
  type Sharing,
} from './api'
import Copyable from './Copyable'

type Props = {
  recipe: RecipeDetail
  onClose: () => void
  onSignedOut: () => void
}

function messageOf(error: unknown): string {
  if (error instanceof NotFoundError) return 'This recipe is gone.'
  return error instanceof Error ? error.message : String(error)
}

/** Who can read the recipe: people by email address, and anyone with the public link. */
export default function ShareDialog({ recipe, onClose, onSignedOut }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  const id = useId()
  const [sharing, setSharing] = useState<Sharing | null>(null)
  const [email, setEmail] = useState('')
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)

  useEffect(() => {
    const element = dialog.current
    if (element && !element.open) element.showModal()
  }, [])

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

  /** Makes one change and shows what sharing looks like after it. Returns whether it worked. */
  async function run(change: () => Promise<Sharing>): Promise<boolean> {
    setBusy(true)
    setProblem(null)
    try {
      setSharing(await change())
      return true
    } catch (error) {
      if (error instanceof SignedOutError) onSignedOut()
      else setProblem(messageOf(error))
      return false
    } finally {
      setBusy(false)
    }
  }

  return (
    <dialog
      ref={dialog}
      className="confirm-dialog share-dialog"
      aria-labelledby={`${id}-title`}
      onCancel={(event) => {
        event.preventDefault()
        onClose()
      }}
    >
      <h2 id={`${id}-title`}>Share “{recipe.title}”</h2>
      {problem && (
        <p role="alert" className="problem">
          {problem}
        </p>
      )}
      {!sharing && !problem && <p className="status">Loading…</p>}
      {sharing && (
        <>
          <section aria-labelledby={`${id}-people`}>
            <h3 id={`${id}-people`}>With a person</h3>
            <p className="hint">
              They find it under “Shared with you” when they sign in to CEPI with this Google address. CEPI doesn't
              write to them, so tell them yourself.
            </p>
            <form
              className="share-person"
              noValidate
              onSubmit={async (event) => {
                event.preventDefault()
                if (await run(() => shareWithPerson(recipe.id, email))) setEmail('')
              }}
            >
              <div className="field">
                <label htmlFor={`${id}-email`}>Email address</label>
                <input
                  id={`${id}-email`}
                  type="email"
                  autoComplete="off"
                  value={email}
                  onChange={(event) => setEmail(event.target.value)}
                />
              </div>
              <button type="submit" disabled={busy || email.trim() === ''}>
                Share
              </button>
            </form>
            {sharing.people.length > 0 && (
              <ul className="apps" aria-label="Shared with">
                {sharing.people.map((person) => (
                  <li key={person.id}>
                    <div>{person.email}</div>
                    <button
                      type="button"
                      aria-label={`Stop sharing with ${person.email}`}
                      disabled={busy}
                      onClick={() => void run(() => stopSharingWithPerson(recipe.id, person.id))}
                    >
                      Remove
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </section>
          <section aria-labelledby={`${id}-link`}>
            <h3 id={`${id}-link`}>With a link</h3>
            {sharing.link ? (
              <>
                <p className="hint">
                  Anyone with this link can read the recipe and sees your name. Turned off, it stops working for good.
                </p>
                <Copyable text={sharing.link} what="link" />
                <button type="button" disabled={busy} onClick={() => void run(() => turnLinkOff(recipe.id))}>
                  Turn off the link
                </button>
              </>
            ) : (
              <>
                <p className="hint">Anyone with the link can read the recipe, without signing in, and sees your name.</p>
                <button type="button" disabled={busy} onClick={() => void run(() => turnLinkOn(recipe.id))}>
                  Create a link
                </button>
              </>
            )}
          </section>
        </>
      )}
      <div className="dialog-actions">
        <button type="button" onClick={onClose}>
          Done
        </button>
      </div>
    </dialog>
  )
}
