import { useState } from 'react'
import { Link } from 'react-router'
import { cancelInviteLink, makeInviteLink, SignedOutError, type OpenLink } from './api'
import InviteLink from './InviteLink'
import { describeProblem } from './problems'
import { useTexts } from './texts'

/** In Settings: links that let someone into CEPI, and not into the household. */
export default function InviteSomeone({ initial }: { initial: OpenLink[] }) {
  const t = useTexts()
  const { invite } = t
  const [links, setLinks] = useState(initial)
  /** The one that was just made, and which of `links` it is. */
  const [made, setMade] = useState<{ link: string; id: string } | null>(null)
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<unknown>(null)

  async function run(change: () => Promise<void>) {
    setBusy(true)
    setProblem(null)
    try {
      await change()
    } catch (error) {
      // Stays on the page even when signed out: the preferences may have unsaved changes.
      setProblem(error)
    } finally {
      setBusy(false)
    }
  }

  const make = () =>
    void run(async () => {
      const answer = await makeInviteLink()
      setLinks(answer.links)
      setMade({ link: answer.link, id: answer.links[0].id })
    })

  return (
    <section className="settings-card" aria-labelledby="invite-heading">
      <h2 id="invite-heading">{invite.title}</h2>
      <p>
        {invite.text(
          (text) => <strong>{text}</strong>,
          (text) => <Link to="/groceries">{text}</Link>,
        )}
      </p>
      {problem !== null && (
        <p role="alert" className="notice">
          {problem instanceof SignedOutError ? invite.signedOut : describeProblem(t, problem)}
        </p>
      )}
      {made ? (
        <InviteLink link={made.link} text={invite.message} busy={busy} onAnother={make} />
      ) : (
        <button type="button" className="button" disabled={busy} onClick={make}>
          {invite.create}
        </button>
      )}
      {links.length > 0 && (
        <>
          <h3>{invite.unused}</h3>
          <ul className="apps" aria-label={invite.unusedLabel}>
            {links.map((link) => (
              <li key={link.id}>
                <div>
                  {invite.madeOn(link.created_at)}
                  <p className="hint">{invite.worksUntil(link.expires_at)}</p>
                </div>
                <button
                  type="button"
                  aria-label={invite.cancelLabel(link.created_at)}
                  disabled={busy}
                  onClick={() =>
                    void run(async () => {
                      setLinks(await cancelInviteLink(link.id))
                      if (made?.id === link.id) setMade(null)
                    })
                  }
                >
                  {invite.cancel}
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  )
}
