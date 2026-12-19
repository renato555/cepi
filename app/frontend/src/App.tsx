import { useEffect, useState } from 'react'
import { authErrorMessage, fetchMe, signOut, type User } from './api'
import Gallery from './Gallery'
import Header from './Header'
import Landing from './Landing'

type State =
  | { kind: 'loading' }
  | { kind: 'signed-out' }
  | { kind: 'signed-in'; user: User }
  | { kind: 'error'; message: string }

/** The message for `?auth_error=…`, which the backend sets when it refuses a sign-in. */
function authErrorFromUrl(): string | null {
  const code = new URLSearchParams(window.location.search).get('auth_error')
  return code === null ? null : authErrorMessage(code)
}

/** Takes `?auth_error` off the URL, so a reload doesn't show the message again. */
function removeAuthErrorFromUrl() {
  const url = new URL(window.location.href)
  if (!url.searchParams.has('auth_error')) return
  url.searchParams.delete('auth_error')
  window.history.replaceState(window.history.state, '', url.pathname + url.search + url.hash)
}

export default function App() {
  const [state, setState] = useState<State>({ kind: 'loading' })
  const [authError, setAuthError] = useState(authErrorFromUrl)

  useEffect(() => {
    removeAuthErrorFromUrl()
    fetchMe()
      .then((user) => setState(user ? { kind: 'signed-in', user } : { kind: 'signed-out' }))
      .catch((error: unknown) => setState({ kind: 'error', message: String(error) }))
  }, [])

  async function handleSignOut() {
    try {
      await signOut()
      setAuthError(null)
      setState({ kind: 'signed-out' })
    } catch (error) {
      setState({ kind: 'error', message: String(error) })
    }
  }

  switch (state.kind) {
    case 'loading':
      return null
    case 'signed-out':
      return <Landing error={authError} />
    case 'signed-in':
      return (
        <>
          <Header user={state.user} onSignOut={handleSignOut} />
          <Gallery />
        </>
      )
    case 'error':
      return (
        <main className="page">
          <h1>CEPI</h1>
          <p role="alert">Can't reach CEPI right now: {state.message}</p>
        </main>
      )
  }
}
