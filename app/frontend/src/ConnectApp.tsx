import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router'
import { answerApp, fetchAskingApp, NotFoundError, SignedOutError, type AskingApp, type User } from './api'

type State =
  | { kind: 'loading' }
  | { kind: 'too-old' }
  | { kind: 'error'; message: string }
  | { kind: 'asking'; app: AskingApp; busy: boolean; failure: string | null }
  | { kind: 'answered'; app: AskingApp; allowed: boolean; url: string }

const messageOf = (error: unknown) => (error instanceof Error ? error.message : String(error))

type Props = { user: User; onSignedOut: () => void }

/** `/connect?request=…`: an app such as Claude asks to use what the user keeps in CEPI. */
export default function ConnectApp({ user, onSignedOut }: Props) {
  const [params] = useSearchParams()
  const request = params.get('request') ?? ''
  const [state, setState] = useState<State>({ kind: 'loading' })

  useEffect(() => {
    document.title = 'Connect an app · CEPI'
    return () => {
      document.title = 'CEPI'
    }
  }, [])

  useEffect(() => {
    let active = true
    fetchAskingApp(request)
      .then((app) => active && setState({ kind: 'asking', app, busy: false, failure: null }))
      .catch((error: unknown) => {
        if (!active) return
        if (error instanceof SignedOutError) onSignedOut()
        else if (error instanceof NotFoundError) setState({ kind: 'too-old' })
        else setState({ kind: 'error', message: messageOf(error) })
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
      else setState({ kind: 'asking', app, busy: false, failure: messageOf(error) })
    }
  }

  return (
    <main className="page connect-page">
      {state.kind === 'loading' && <p className="status">Loading…</p>}
      {state.kind === 'error' && <p role="alert">Couldn't load this page: {state.message}</p>}
      {state.kind === 'too-old' && (
        <section className="empty">
          <h2>This request is no longer valid</h2>
          <p>Go back to the app you came from and connect again.</p>
        </section>
      )}
      {state.kind === 'answered' && (
        <section className="empty">
          <h2>{state.allowed ? `${state.app.name} is allowed` : 'Not connected'}</h2>
          <p>
            You are being sent back to it. If nothing happens, <a href={state.url}>continue here</a>.
          </p>
        </section>
      )}
      {state.kind === 'asking' && (
        <section aria-labelledby="connect-question">
          <h1 id="connect-question">Allow “{state.app.name}” to use your CEPI?</h1>
          <p>It will be able to:</p>
          <ul>
            <li>read, add and change your recipes</li>
            <li>read and change your preferences: what you like and how you plan</li>
            <li>read and change your household's meal plan and groceries</li>
            <li>read the recipes and preferences of everyone in your household</li>
            <li>read, add, change and delete what is in your food log, and set your daily targets</li>
          </ul>
          <p>It can't delete recipes. You can disconnect it at any time in Settings.</p>
          <dl className="connect-facts">
            <dt>Your account</dt>
            <dd>{user.email}</dd>
            <dt>You will be sent back to</dt>
            <dd>
              <strong>{state.app.return_host}</strong>
              {state.app.on_this_computer && ' (an app on this computer)'}
            </dd>
          </dl>
          <p className="connect-warning">
            Any app can call itself “{state.app.name}”. Allow it only if you just started connecting it yourself
            {state.app.on_this_computer ? ', on this computer.' : ' and you know this address.'}
          </p>
          {state.failure && (
            <div role="alert" className="notice">
              {state.failure}
            </div>
          )}
          <div className="dialog-actions">
            <button type="button" disabled={state.busy} onClick={() => void answer(state.app, false)}>
              Cancel
            </button>
            <button type="button" className="button" disabled={state.busy} onClick={() => void answer(state.app, true)}>
              Allow
            </button>
          </div>
        </section>
      )}
    </main>
  )
}
