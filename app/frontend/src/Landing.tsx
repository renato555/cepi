import { SIGN_IN_URL } from './api'

/** What a signed-out visitor sees. A plain link: the backend redirects on to Google. */
export default function Landing({ error }: { error: string | null }) {
  return (
    <main className="landing">
      <h1>CEPI</h1>
      <p className="tagline">Your recipes, meal plans and shopping lists in one place.</p>
      {error && (
        <p role="alert" className="notice">
          {error}
        </p>
      )}
      <a className="button" href={SIGN_IN_URL}>
        Sign in with Google
      </a>
    </main>
  )
}
