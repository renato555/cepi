import { useEffect, useState } from 'react'

type Health = { status: string; env: string; database: string }

type State =
  | { kind: 'loading' }
  | { kind: 'ok'; health: Health }
  | { kind: 'error'; message: string }

export default function App() {
  const [state, setState] = useState<State>({ kind: 'loading' })

  useEffect(() => {
    fetch('/api/health')
      .then(async (response) => {
        if (!response.ok) throw new Error(`API answered ${response.status}`)
        setState({ kind: 'ok', health: (await response.json()) as Health })
      })
      .catch((error: unknown) => setState({ kind: 'error', message: String(error) }))
  }, [])

  return (
    <main>
      <h1>CEPI</h1>
      {state.kind === 'loading' && <p>Checking the API…</p>}
      {state.kind === 'ok' && (
        <p>
          API: {state.health.status} · database: {state.health.database} · environment:{' '}
          <code>{state.health.env}</code>
        </p>
      )}
      {state.kind === 'error' && <p role="alert">API unreachable: {state.message}</p>}
    </main>
  )
}
