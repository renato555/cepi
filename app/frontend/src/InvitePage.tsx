import { useEffect, useState, type ReactNode } from 'react'
import { Link, useLocation, useNavigate } from 'react-router'
import { lookAtLink, NotFoundError, SIGN_IN_URL, SignedOutError, takeHouseholdLink, type LinkInfo } from './api'

type Props = {
  /** Called when the API says the session has ended; missing for someone who isn't signed in. */
  onSignedOut?: () => void
  notice?: string | null
}

/** `/invite#token`: what an invite link leads to. Opening it doesn't use it. */
export default function InvitePage(props: Props) {
  // After the #, so that the token is never sent as part of an address.
  const token = useLocation().hash.slice(1)
  return <Invite key={token} token={token} {...props} />
}

type Load = { kind: 'loading' } | { kind: 'gone' } | { kind: 'error'; message: string } | { kind: 'loaded'; info: LinkInfo }

function Invite({ token, onSignedOut, notice }: Props & { token: string }) {
  const [load, setLoad] = useState<Load>(token === '' ? { kind: 'gone' } : { kind: 'loading' })
  const [busy, setBusy] = useState(false)
  const navigate = useNavigate()

  useEffect(() => {
    document.title = 'Invitation · CEPI'
    return () => {
      document.title = 'CEPI'
    }
  }, [])

  useEffect(() => {
    if (token === '') return
    let active = true
    lookAtLink(token)
      .then((info) => {
        if (!active) return
        // CEPI would know someone who is signed in: the session has ended.
        if (onSignedOut && info.state === 'open' && !info.household) onSignedOut()
        else setLoad({ kind: 'loaded', info })
      })
      .catch((error: unknown) => active && setLoad(failed(error)))
    return () => {
      active = false
    }
  }, [token, onSignedOut])

  async function take() {
    setBusy(true)
    try {
      await navigate(await takeHouseholdLink(token), { replace: true })
    } catch (error) {
      if (error instanceof SignedOutError) return onSignedOut?.()
      setLoad(failed(error))
    }
  }

  return (
    <main className="page">
      {/* Only who has the link should find it. */}
      <meta name="robots" content="noindex" />
      {/* When the link is gone, that says it all. */}
      {notice && load.kind !== 'gone' && (
        <p role="alert" className="notice">
          {notice}
        </p>
      )}
      {load.kind === 'loading' && <p className="status">Loading the invitation…</p>}
      {load.kind === 'error' && <p role="alert">Couldn't load this invitation: {load.message}</p>}
      {load.kind === 'gone' && (
        <Message title="This link doesn't work">
          <p>An invite link works for one person and for 7 days. Ask whoever sent it to you for a new one.</p>
        </Message>
      )}
      {load.kind === 'loaded' &&
        (onSignedOut ? (
          <ForMember info={load.info} busy={busy} onTake={() => void take()} />
        ) : (
          <ForVisitor info={load.info} token={token} />
        ))}
    </main>
  )
}

const failed = (error: unknown): Load =>
  error instanceof NotFoundError
    ? { kind: 'gone' }
    : { kind: 'error', message: error instanceof Error ? error.message : String(error) }

function Message({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="empty">
      <h1>{title}</h1>
      {children}
    </section>
  )
}

const nameOf = ({ invited_by }: LinkInfo) => invited_by ?? 'Someone who uses CEPI'

function ForVisitor({ info, token }: { info: LinkInfo; token: string }) {
  return (
    <Message title={`${nameOf(info)} invites you to ${info.household ? 'their household on CEPI' : 'CEPI'}`}>
      <p>CEPI keeps your recipes and what you always buy, and helps you decide what to cook with Claude.</p>
      {info.household && (
        <p>In a household you share one grocery list and see each other's recipes. You are asked before you join.</p>
      )}
      {/* A form, so that the token isn't in an address. */}
      <form method="post" action={SIGN_IN_URL}>
        <input type="hidden" name="invite" value={token} />
        <button type="submit" className="button">
          Sign in with Google
        </button>
      </form>
    </Message>
  )
}

function ForMember({ info, busy, onTake }: { info: LinkInfo; busy: boolean; onTake: () => void }) {
  if (info.state === 'open') {
    return (
      <Message title={`${nameOf(info)} invites you to their household`}>
        <p>See what it means, then accept or decline.</p>
        <button type="button" className="button" disabled={busy} onClick={onTake}>
          See the invitation
        </button>
      </Message>
    )
  }
  const [title, text] = {
    own: ['This is your own link', 'Send it to the person you want to invite. It still works for them.'],
    member: ['You are in this household already', 'The link is still unused, so it works for someone else.'],
    has_access: ['You can use CEPI already', 'The link is still unused, so it works for someone else.'],
  }[info.state]
  return (
    <Message title={title}>
      <p>{text}</p>
      <Link className="button" to={info.household ? '/groceries' : '/recipes'}>
        Go to {info.household ? 'the groceries' : 'your recipes'}
      </Link>
    </Message>
  )
}
