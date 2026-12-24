import { useEffect, useState, type ReactNode } from 'react'
import { Link, useLocation, useNavigate } from 'react-router'
import { lookAtLink, NotFoundError, SIGN_IN_URL, SignedOutError, takeHouseholdLink, type LinkInfo } from './api'
import { useLanguage } from './language'
import { describeProblem } from './problems'
import { useTexts, type Texts } from './texts'
import { useTitle } from './use-title'

type Props = {
  /** Called when the API says the session has ended; missing for someone who isn't signed in. */
  onSignedOut?: () => void
  notice?: ReactNode
}

/** `/invite#token`: what an invite link leads to. Opening it doesn't use it. */
export default function InvitePage(props: Props) {
  // After the #, so that the token is never sent as part of an address.
  const token = useLocation().hash.slice(1)
  return <Invite key={token} token={token} {...props} />
}

type Load = { kind: 'loading' } | { kind: 'gone' } | { kind: 'error'; error: unknown } | { kind: 'loaded'; info: LinkInfo }

function Invite({ token, onSignedOut, notice }: Props & { token: string }) {
  const t = useTexts()
  const { invite } = t
  const [load, setLoad] = useState<Load>(token === '' ? { kind: 'gone' } : { kind: 'loading' })
  const [busy, setBusy] = useState(false)
  const navigate = useNavigate()

  useTitle(invite.page)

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
      {load.kind !== 'gone' && notice}
      {load.kind === 'loading' && <p className="status">{invite.loading}</p>}
      {load.kind === 'error' && <p role="alert">{invite.couldntLoad(describeProblem(t, load.error))}</p>}
      {load.kind === 'gone' && (
        <Message title={invite.gone}>
          <p>{invite.goneText}</p>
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
  error instanceof NotFoundError ? { kind: 'gone' } : { kind: 'error', error }

function Message({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="empty">
      <h1>{title}</h1>
      {children}
    </section>
  )
}

const nameOf = (t: Texts, { invited_by }: LinkInfo) => invited_by ?? t.invite.someone

function ForVisitor({ info, token }: { info: LinkInfo; token: string }) {
  const t = useTexts()
  const { invite } = t
  const language = useLanguage()
  return (
    <Message title={info.household ? invite.toHousehold(nameOf(t, info)) : invite.toCepi(nameOf(t, info))}>
      <p>{invite.whatIsCepi}</p>
      {info.household && <p>{invite.whatIsAHousehold}</p>}
      {/* A form, so that the token isn't in an address. */}
      <form method="post" action={SIGN_IN_URL}>
        <input type="hidden" name="invite" value={token} />
        <input type="hidden" name="language" value={language} />
        <button type="submit" className="button">
          {t.landing.signIn}
        </button>
      </form>
    </Message>
  )
}

function ForMember({ info, busy, onTake }: { info: LinkInfo; busy: boolean; onTake: () => void }) {
  const t = useTexts()
  const { invite } = t
  if (info.state === 'open') {
    return (
      <Message title={invite.toTheirHousehold(nameOf(t, info))}>
        <p>{invite.seeFirst}</p>
        <button type="button" className="button" disabled={busy} onClick={onTake}>
          {t.invitation.see}
        </button>
      </Message>
    )
  }
  const { title, text } = invite.notForYou[info.state]
  return (
    <Message title={title}>
      <p>{text}</p>
      <Link className="button" to={info.household ? '/groceries' : '/recipes'}>
        {info.household ? invite.goToGroceries : t.goToRecipes}
      </Link>
    </Message>
  )
}
