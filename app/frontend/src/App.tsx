import { useCallback, useEffect, useRef, useState } from 'react'
import { createBrowserRouter, Link, Outlet } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { authErrorMessage, fetchMe, signInUrl, signOut, type User } from './api'
import ConnectApp from './ConnectApp'
import Gallery, { SharedWithYou } from './Gallery'
import Header from './Header'
import Landing from './Landing'
import { UnsavedChanges } from './leave-warning'
import LeaveQuestion from './LeaveQuestion'
import Log from './Log'
import Pantry from './Pantry'
import Plan from './Plan'
import PublicRecipe, { PublicRecipePage } from './PublicRecipe'
import RecipeDetail from './RecipeDetail'
import { EditRecipe } from './RecipeForm'
import Settings from './Settings'
import Shopping from './Shopping'
import { ShoppingContext, ShoppingStore } from './shopping-store'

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

  // Stable, because the pages reload their data when it changes.
  const handleSignedOut = useCallback(() => setState({ kind: 'signed-out' }), [])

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
    case 'signed-out': {
      const token = publicToken()
      return token === null ? <Landing error={authError} /> : <SignedOutReader token={token} authError={authError} />
    }
    case 'signed-in':
      return <SignedIn user={state.user} onSignOut={handleSignOut} onSignedOut={handleSignedOut} />
    case 'error':
      return (
        <main className="page">
          <h1>CEPI</h1>
          <p role="alert">Can't reach CEPI right now: {state.message}</p>
        </main>
      )
  }
}

/** The token when the page that is open is a recipe's public link, which needs no signing in. */
function publicToken(): string | null {
  return /^\/shared\/([\w-]+)\/?$/.exec(window.location.pathname)?.[1] ?? null
}

function SignedOutReader({ token, authError }: { token: string; authError: string | null }) {
  return (
    <>
      <header className="site-header">
        <a className="brand" href="/">
          CEPI
        </a>
      </header>
      <PublicRecipe token={token} notice={authError}>
        <a className="button-quiet" href={signInUrl()}>
          Sign in to save a copy
        </a>
      </PublicRecipe>
    </>
  )
}

type SignedInProps = {
  user: User
  onSignOut: () => void
  /** Called when the API says the session has ended. */
  onSignedOut: () => void
}

/** The header and the pages. */
function SignedIn({ user, onSignOut, onSignedOut }: SignedInProps) {
  // A data router, which the form's warning before leaving needs. Made once: it holds the location.
  const [router] = useState(() =>
    createBrowserRouter([
      {
        element: <Layout user={user} onSignOut={onSignOut} />,
        children: [
          { path: '/', element: <Gallery onSignedOut={onSignedOut} /> },
          { path: '/recipes/:address', element: <RecipeDetail onSignedOut={onSignedOut} /> },
          { path: '/recipes/:address/edit', element: <EditRecipe onSignedOut={onSignedOut} /> },
          { path: '/shared-with-you', element: <SharedWithYou onSignedOut={onSignedOut} /> },
          { path: '/shared/:token', element: <PublicRecipePage onSignedOut={onSignedOut} /> },
          { path: '/log/:day?', element: <Log onSignedOut={onSignedOut} notFound={<PageNotFound />} /> },
          { path: '/plan/:day?', element: <Plan onSignedOut={onSignedOut} notFound={<PageNotFound />} /> },
          { path: '/shopping', element: <Shopping onSignedOut={onSignedOut} /> },
          { path: '/pantry', element: <Pantry onSignedOut={onSignedOut} /> },
          { path: '/settings', element: <Settings onSignedOut={onSignedOut} /> },
          { path: '/connect', element: <ConnectApp user={user} onSignedOut={onSignedOut} /> },
          { path: '*', element: <PageNotFound /> },
        ],
      },
    ]),
  )
  // Here, so that ticks that couldn't be sent from the list are sent from any page.
  const [shopping] = useState(() => new ShoppingStore(user.id))
  useEffect(() => shopping.start(onSignedOut), [shopping, onSignedOut])
  return (
    <ShoppingContext value={shopping}>
      <RouterProvider router={router} />
    </ShoppingContext>
  )
}

function Layout({ user, onSignOut }: Omit<SignedInProps, 'onSignedOut'>) {
  const unsaved = useRef(false)
  const [asking, setAsking] = useState(false)
  return (
    <UnsavedChanges value={unsaved}>
      <Header user={user} onSignOut={() => (unsaved.current ? setAsking(true) : onSignOut())} />
      <Outlet />
      {asking && <LeaveQuestion onLeave={onSignOut} onStay={() => setAsking(false)} />}
    </UnsavedChanges>
  )
}

function PageNotFound() {
  return (
    <main className="page">
      <section className="empty">
        <h2>Page not found</h2>
        <p>
          <Link to="/">Go to your recipes</Link>
        </p>
      </section>
    </main>
  )
}
