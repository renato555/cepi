import { useCallback, useEffect, useRef, useState } from 'react'
import { createBrowserRouter, Link, Navigate, Outlet, useLocation } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { fetchMe, HOME_PAGE, signInUrl, signOut, type User } from './api'
import Brand from './Brand'
import ConnectApp from './ConnectApp'
import Gallery from './Gallery'
import Groceries from './Groceries'
import { GroceriesContext, GroceriesStore } from './groceries-store'
import Header from './Header'
import InvitePage from './InvitePage'
import Landing from './Landing'
import { setLanguage } from './language'
import LanguageSwitch from './LanguageSwitch'
import { UnsavedChanges } from './leave-warning'
import LeaveQuestion from './LeaveQuestion'
import { describeAuthError, describeProblem } from './problems'
import Privacy from './Privacy'
import { PublicRecipe } from './PublicRecipes'
import RecipeDetail from './RecipeDetail'
import { EditRecipe } from './RecipeForm'
import Settings from './Settings'
import SharedRecipe from './SharedRecipe'
import { useTexts } from './texts'

type State =
  | { kind: 'loading' }
  | { kind: 'signed-out' }
  | { kind: 'signed-in'; user: User }
  | { kind: 'error'; error: unknown }

/** The code in `?auth_error=…`, which the backend sets when it refuses a sign-in. */
const authErrorFromUrl = () => new URLSearchParams(window.location.search).get('auth_error')

/** Takes `?auth_error` off the URL, so a reload doesn't show the message again. */
function removeAuthErrorFromUrl() {
  const url = new URL(window.location.href)
  if (!url.searchParams.has('auth_error')) return
  url.searchParams.delete('auth_error')
  window.history.replaceState(window.history.state, '', url.pathname + url.search + url.hash)
}

export default function App() {
  const t = useTexts()
  const [state, setState] = useState<State>({ kind: 'loading' })
  const [authError, setAuthError] = useState(authErrorFromUrl)

  useEffect(() => {
    removeAuthErrorFromUrl()
    fetchMe()
      .then((user) => {
        if (user) setLanguage(user.language)
        setState(user ? { kind: 'signed-in', user } : { kind: 'signed-out' })
      })
      .catch((error: unknown) => setState({ kind: 'error', error }))
  }, [])

  // Stable, because the pages reload their data when it changes.
  const handleSignedOut = useCallback(() => setState({ kind: 'signed-out' }), [])

  async function handleSignOut() {
    try {
      await signOut()
      setAuthError(null)
      setState({ kind: 'signed-out' })
    } catch (error) {
      setState({ kind: 'error', error })
    }
  }

  switch (state.kind) {
    case 'loading':
      return null
    case 'signed-out':
      return <Visitor authError={authError} />
    case 'signed-in':
      return <SignedIn user={state.user} onSignOut={handleSignOut} onSignedOut={handleSignedOut} />
    case 'error':
      return (
        <main className="page empty">
          <Brand />
          <p role="alert">{t.problems.cantReach(describeProblem(t, state.error))}</p>
        </main>
      )
  }
}

/** Why signing in didn't work, for the visitor's pages. */
function AuthError({ code }: { code: string | null }) {
  const text = describeAuthError(useTexts(), code)
  return (
    text && (
      <p role="alert" className="notice">
        {text}
      </p>
    )
  )
}

/** Someone who isn't signed in sees only the home page, at any address, and signing in leads to that address. The
    exceptions are links that someone sent them, and the privacy page. */
function Visitor({ authError }: { authError: string | null }) {
  const notice = <AuthError code={authError} />
  const [router] = useState(() =>
    createBrowserRouter([
      {
        element: <VisitorLayout />,
        children: [
          { path: '/shared/:token', element: <SharedRecipe notice={notice} /> },
          { path: '/invite', element: <InvitePage notice={notice} /> },
          { path: '/privacy', element: <Privacy /> },
        ],
      },
      { element: <VisitorLayout home />, children: [{ path: '*', element: <Landing notice={notice} /> }] },
    ]),
  )
  return <RouterProvider router={router} />
}

/** `home` has only the logo and the languages at the top: its own buttons sign in. */
function VisitorLayout({ home = false }: { home?: boolean }) {
  const t = useTexts()
  // Read on every page, also so that signing in comes back to the one that is open.
  const { pathname } = useLocation()
  return (
    <>
      <header className={home ? 'home-header' : 'site-header visitor'}>
        <Link className="brand" to="/">
          <Brand />
        </Link>
        <LanguageSwitch />
        {/* On an invite link's page, only its own button brings the link along. */}
        {!home && pathname !== '/invite' && (
          <a className="button" href={signInUrl()}>
            {t.signIn}
          </a>
        )}
      </header>
      <Outlet />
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
          { path: '/', element: <Navigate to="/recipes" replace /> },
          { path: HOME_PAGE, element: <Landing signedIn /> },
          { path: '/recipes', element: <Gallery onSignedOut={onSignedOut} /> },
          { path: '/recipes/:address', element: <RecipeDetail onSignedOut={onSignedOut} /> },
          { path: '/recipes/:address/edit', element: <EditRecipe onSignedOut={onSignedOut} /> },
          { path: '/shared/:token', element: <SharedRecipe onSignedOut={onSignedOut} /> },
          { path: '/recipes/public/:address', element: <PublicRecipe onSignedOut={onSignedOut} /> },
          { path: '/groceries', element: <Groceries onSignedOut={onSignedOut} /> },
          { path: '/invite', element: <InvitePage onSignedOut={onSignedOut} /> },
          { path: '/settings', element: <Settings onSignedOut={onSignedOut} /> },
          { path: '/privacy', element: <Privacy /> },
          { path: '/connect', element: <ConnectApp user={user} onSignedOut={onSignedOut} /> },
          { path: '*', element: <PageNotFound /> },
        ],
      },
    ]),
  )
  // Here, so that ticks that couldn't be sent from their page are sent from any page.
  const [groceries] = useState(() => new GroceriesStore(user.id))
  useEffect(() => groceries.start(onSignedOut), [groceries, onSignedOut])
  return (
    <GroceriesContext value={groceries}>
      <RouterProvider router={router} />
    </GroceriesContext>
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
  const t = useTexts()
  return (
    <main className="page">
      <section className="empty">
        <h2>{t.pageNotFound}</h2>
        <p>
          <Link className="button" to="/recipes">
            {t.goToRecipes}
          </Link>
        </p>
      </section>
    </main>
  )
}
