import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router'
import { answerApp, fetchAskingApp, NotFoundError, SignedOutError, type AskingApp, type User } from './api'
import { describeProblem } from './problems'
import { useTexts } from './texts'
import { useTitle } from './use-title'

type State =
  | { kind: 'loading' }
  | { kind: 'too-old' }
  | { kind: 'error'; error: unknown }
  | { kind: 'asking'; app: AskingApp; busy: boolean; failure: unknown }
  | { kind: 'answered'; app: AskingApp; allowed: boolean; url: string }

type Props = { user: User; onSignedOut: () => void }

/** `/connect?request=…`: an app such as Claude or ChatGPT asks to use what the user keeps in CEPI. */
export default function ConnectApp({ user, onSignedOut }: Props) {
  const t = useTexts()
  const { connect } = t
  const [params] = useSearchParams()
  const request = params.get('request') ?? ''
  const [state, setState] = useState<State>({ kind: 'loading' })

  useTitle(connect.page)

  useEffect(() => {
    let active = true
    fetchAskingApp(request)
      .then((app) => active && setState({ kind: 'asking', app, busy: false, failure: null }))
      .catch((error: unknown) => {
        if (!active) return
        if (error instanceof SignedOutError) onSignedOut()
        else if (error instanceof NotFoundError) setState({ kind: 'too-old' })
        else setState({ kind: 'error', error })
      })
    return () => {
      active = false
    }
  }, [request, onSignedOut])

  async function answer(app: AskingApp, allowed: boolean) {
    setState({ kind: 'asking', app, busy: true, failure: null })
    try {
      const url = await answerApp(request, allowed)
      setState({ kind: 'answered', app, allowed, url })
      window.location.assign(url)
    } catch (error) {
      if (error instanceof SignedOutError) onSignedOut()
      else if (error instanceof NotFoundError) setState({ kind: 'too-old' })
      else setState({ kind: 'asking', app, busy: false, failure: error })
    }
  }

  const nameOf = (app: AskingApp) => app.name || connect.nameless

  return (
    <main className="page connect-page">
      {state.kind === 'loading' && <p className="status">{t.loading}</p>}
      {state.kind === 'error' && <p role="alert">{connect.couldntLoad(describeProblem(t, state.error))}</p>}
      {state.kind === 'too-old' && (
        <section className="empty">
          <h2>{connect.tooOld}</h2>
          <p>{connect.tooOldText}</p>
        </section>
      )}
      {state.kind === 'answered' && (
        <section className="empty">
          <h2>{state.allowed ? connect.allowed(nameOf(state.app)) : connect.notConnected}</h2>
          <p>{connect.sentBack((text) => <a href={state.url}>{text}</a>)}</p>
        </section>
      )}
      {state.kind === 'asking' && (
        <section aria-labelledby="connect-question">
          <h1 id="connect-question">{connect.question(nameOf(state.app))}</h1>
          <p>{connect.ableTo}</p>
          <ul>
            {connect.abilities.map((ability) => (
              <li key={ability}>{ability}</li>
            ))}
          </ul>
          <p>{connect.unable}</p>
          <dl className="connect-facts">
            <dt>{connect.account}</dt>
            <dd>{user.email}</dd>
            <dt>{connect.returnsTo}</dt>
            <dd>
              <strong>{state.app.return_host}</strong>
              {state.app.on_this_computer && ` ${connect.thisComputer}`}
            </dd>
          </dl>
          <p className="connect-warning">
            {connect.warning(nameOf(state.app), state.app.on_this_computer)}
          </p>
          {state.failure !== null && (
            <div role="alert" className="notice">
              {describeProblem(t, state.failure)}
            </div>
          )}
          <div className="dialog-actions">
            <button type="button" disabled={state.busy} onClick={() => void answer(state.app, false)}>
              {t.cancel}
            </button>
            <button type="button" className="button" disabled={state.busy} onClick={() => void answer(state.app, true)}>
              {connect.allow}
            </button>
          </div>
        </section>
      )}
    </main>
  )
}
