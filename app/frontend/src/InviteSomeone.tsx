import { useState } from 'react'
import { Link } from 'react-router'
import { cancelInviteLink, makeInviteLink, SignedOutError, type OpenLink } from './api'
import { shortDate } from './dates'
import InviteLink from './InviteLink'

/** In Settings: links that let someone into CEPI, and not into the household. */
export default function InviteSomeone({ initial }: { initial: OpenLink[] }) {
  const [links, setLinks] = useState(initial)
  /** The one that was just made, and which of `links` it is. */
  const [made, setMade] = useState<{ link: string; id: string } | null>(null)
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)

  async function run(change: () => Promise<void>) {
    setBusy(true)
    setProblem(null)
    try {
      await change()
    } catch (error) {
      // Stays on the page even when signed out: the preferences may have unsaved changes.
      if (error instanceof SignedOutError) setProblem('You have been signed out. Sign in again and try once more.')
      else setProblem(error instanceof Error ? error.message : String(error))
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
    <section aria-labelledby="invite-heading">
      <h2 id="invite-heading">Invite someone to CEPI</h2>
      <p>
        CEPI is by invitation. A link lets one person in, with recipes and groceries of their own. It doesn't add them
        to your household: for that, use <strong>Add member</strong> on <Link to="/groceries">Groceries</Link>.
      </p>
      {problem && (
        <p role="alert" className="notice">
          {problem}
        </p>
      )}
      {made ? (
        <InviteLink link={made.link} text="Join me on CEPI:" busy={busy} onAnother={make} />
      ) : (
        <button type="button" className="button" disabled={busy} onClick={make}>
          Create invite link
        </button>
      )}
      {links.length > 0 && (
        <>
          <h3>Links nobody has used yet</h3>
          <ul className="apps" aria-label="Unused invite links">
            {links.map((link) => (
              <li key={link.id}>
                <div>
                  Made on {shortDate(link.created_at)}
                  <p className="hint">Works until {shortDate(link.expires_at)}</p>
                </div>
                <button
                  type="button"
                  aria-label={`Cancel the link made on ${shortDate(link.created_at)}`}
                  disabled={busy}
                  onClick={() =>
                    void run(async () => {
                      setLinks(await cancelInviteLink(link.id))
                      if (made?.id === link.id) setMade(null)
                    })
                  }
                >
                  Cancel
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  )
}
