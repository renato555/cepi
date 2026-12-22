import { useEffect, useLayoutEffect, useState } from 'react'
import { useLocation } from 'react-router'
import {
  disconnectApp,
  fetchConnectedApps,
  fetchHousehold,
  fetchInvitations,
  fetchPreferences,
  fetchTargets,
  MAX_PREFERENCES,
  savePreferences,
  SIGN_IN_URL,
  SignedOutError,
  type ConnectedApp,
  type ConnectedApps,
  type Household as HouseholdData,
  type Invitation,
  type SomeNutrition,
} from './api'
import ConfirmDialog from './ConfirmDialog'
import Copyable from './Copyable'
import Household from './Household'
import { useLeaveWarning } from './leave-warning'
import LeaveQuestion from './LeaveQuestion'
import Targets from './Targets'

type Load =
  | { kind: 'loading' }
  | { kind: 'error'; message: string }
  | {
      kind: 'loaded'
      preferences: string
      targets: SomeNutrition
      connected: ConnectedApps
      invitations: Invitation[]
    }

const messageOf = (error: unknown) => (error instanceof Error ? error.message : String(error))

/** `/settings` */
export default function Settings({ onSignedOut }: { onSignedOut: () => void }) {
  const [load, setLoad] = useState<Load>({ kind: 'loading' })
  const [household, setHousehold] = useState<HouseholdData | null>(null)
  const [preferencesDirty, setPreferencesDirty] = useState(false)
  const [targetsDirty, setTargetsDirty] = useState(false)
  const { leaving } = useLeaveWarning(preferencesDirty || targetsDirty)

  // The log's link to the targets: they are there only once everything is loaded.
  const { hash } = useLocation()
  const loaded = load.kind === 'loaded'
  useEffect(() => {
    if (loaded && hash === '#targets') document.getElementById('targets')?.scrollIntoView()
  }, [loaded, hash])

  useEffect(() => {
    window.scrollTo(0, 0)
    document.title = 'Settings · CEPI'
    return () => {
      document.title = 'CEPI'
    }
  }, [])

  useEffect(() => {
    let active = true
    Promise.all([fetchPreferences(), fetchTargets(), fetchConnectedApps(), fetchHousehold(), fetchInvitations()])
      .then(([preferences, targets, connected, home, invitations]) => {
        if (!active) return
        setHousehold(home)
        setLoad({ kind: 'loaded', preferences, targets, connected, invitations })
      })
      .catch((error: unknown) => {
        if (!active) return
        if (error instanceof SignedOutError) onSignedOut()
        else setLoad({ kind: 'error', message: messageOf(error) })
      })
    return () => {
      active = false
    }
  }, [onSignedOut])

  return (
    <main className="page form-page settings">
      <h1>Settings</h1>
      {load.kind === 'loading' && <p className="status">Loading your settings…</p>}
      {load.kind === 'error' && <p role="alert">Couldn't load your settings: {load.message}</p>}
      {load.kind === 'loaded' && household && (
        <>
          <Preferences
            initial={load.preferences}
            othersRead={household.members.length > 1}
            onDirty={setPreferencesDirty}
          />
          <Targets initial={load.targets} onDirty={setTargetsDirty} />
          <Household household={household} onChange={setHousehold} invitations={load.invitations} />
          <ConnectClaude url={load.connected.mcp_url} />
          <Apps initial={load.connected.apps} />
        </>
      )}
      {leaving && <LeaveQuestion {...leaving} />}
    </main>
  )
}

type SaveState = { kind: 'idle' | 'saving' | 'saved' } | { kind: 'failed'; message: string; signedOut: boolean }

type PreferencesProps = {
  initial: string
  /** Whether there is anyone else in the household. */
  othersRead: boolean
  /** Called when there is, or no longer is, something to save. */
  onDirty: (dirty: boolean) => void
}

function Preferences({ initial, othersRead, onDirty }: PreferencesProps) {
  const [text, setText] = useState(initial)
  const [savedText, setSavedText] = useState(initial)
  const [state, setState] = useState<SaveState>({ kind: 'idle' })
  const dirty = text !== savedText
  // Before anything shows, so that leaving right after a save doesn't ask.
  useLayoutEffect(() => onDirty(dirty), [dirty, onDirty])

  async function save() {
    setState({ kind: 'saving' })
    try {
      await savePreferences(text)
      setSavedText(text)
      setState({ kind: 'saved' })
    } catch (error) {
      setState({ kind: 'failed', message: messageOf(error), signedOut: error instanceof SignedOutError })
    }
  }

  return (
    <section aria-labelledby="preferences-heading">
      <h2 id="preferences-heading">Preferences</h2>
      <p className="hint" id="preferences-hint">
        What Claude remembers about you: what you like and don't eat, who you cook for, how you plan your week. It reads
        this before it suggests anything, and adds to it when you ask or say yes.
        {othersRead && ' The Claude of everyone in your household reads it too, so keep private things out.'}
      </p>
      <form
        onSubmit={(event) => {
          event.preventDefault()
          void save()
        }}
      >
        <div className="field">
          <textarea
            aria-labelledby="preferences-heading"
            aria-describedby="preferences-hint"
            rows={8}
            maxLength={MAX_PREFERENCES}
            placeholder={'- No coriander\n- Dinner on weekdays in under 30 minutes\n- We cook double on Sundays and eat leftovers on Mondays'}
            readOnly={state.kind === 'saving'}
            value={text}
            onChange={(event) => {
              setText(event.target.value)
              setState({ kind: 'idle' })
            }}
          />
        </div>
        {state.kind === 'failed' && (
          <div role="alert" className="notice">
            {state.signedOut ? (
              <>
                Not saved: you have been signed out. Nothing you typed is lost.{' '}
                <a href={SIGN_IN_URL} target="_blank" rel="noreferrer">
                  Sign in again in another tab
                </a>
                , then come back here and save again.
              </>
            ) : (
              <>Not saved. {state.message}</>
            )}
          </div>
        )}
        <div className="save-row">
          <button type="submit" className="button" disabled={state.kind === 'saving' || !dirty}>
            {state.kind === 'saving' ? 'Saving…' : 'Save'}
          </button>
          <span role="status">{state.kind === 'saved' && 'Saved'}</span>
        </div>
      </form>
    </section>
  )
}

function ConnectClaude({ url }: { url: string }) {
  return (
    <section aria-labelledby="connect-heading">
      <h2 id="connect-heading">Connect Claude</h2>
      <p>
        With CEPI connected, Claude can save the recipes you agree on, find and change them, use your preferences, read
        and update your household's meal plan and groceries, keep your food log, and work out daily targets with you.
      </p>
      <p>This is CEPI's address for Claude:</p>
      <Copyable text={url} what="address" />
      <p>In Claude Code, add it with this command in a terminal:</p>
      <Copyable text={`claude mcp add --transport http --scope user cepi ${url}`} what="command" />
      <p>
        Then type <code>/mcp</code> in Claude Code, choose <strong>cepi</strong> and sign in.
      </p>
    </section>
  )
}

const DATE = new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium' })
const DATE_TIME = new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium', timeStyle: 'short' })

function Apps({ initial }: { initial: ConnectedApp[] }) {
  const [apps, setApps] = useState(initial)
  const [asking, setAsking] = useState<ConnectedApp | null>(null)
  const [busy, setBusy] = useState(false)
  const [failure, setFailure] = useState<string | null>(null)

  async function disconnect(app: ConnectedApp) {
    setBusy(true)
    setFailure(null)
    try {
      await disconnectApp(app.id)
      setApps((all) => all.filter((a) => a.id !== app.id))
    } catch (error) {
      // Stays on the page even when signed out: the preferences may have unsaved changes.
      const why = error instanceof SignedOutError ? 'You have been signed out.' : messageOf(error)
      setFailure(`${app.name} is still connected. ${why}`)
    } finally {
      setBusy(false)
      setAsking(null)
    }
  }

  return (
    <section aria-labelledby="apps-heading">
      <h2 id="apps-heading">Connected apps</h2>
      {failure && (
        <div role="alert" className="notice">
          {failure}
        </div>
      )}
      {apps.length === 0 ? (
        <p className="hint">No app is connected.</p>
      ) : (
        <ul className="apps">
          {apps.map((app) => (
            <li key={app.id}>
              <div>
                <strong>{app.name}</strong>
                <p className="hint">
                  Connected {DATE.format(new Date(app.connected_at))}, last used{' '}
                  {DATE_TIME.format(new Date(app.last_used_at))}
                </p>
              </div>
              <button type="button" aria-label={`Disconnect ${app.name}`} onClick={() => setAsking(app)}>
                Disconnect
              </button>
            </li>
          ))}
        </ul>
      )}
      <p className="hint">Signing out of CEPI doesn't disconnect them.</p>
      {asking && (
        <ConfirmDialog
          title={`Disconnect ${asking.name}?`}
          confirm="Disconnect"
          cancel="Cancel"
          busy={busy}
          onConfirm={() => void disconnect(asking)}
          onCancel={() => setAsking(null)}
        >
          <p>
            It can't use your recipes, preferences, meal plan, groceries and food log any more, until you connect it
            again.
          </p>
        </ConfirmDialog>
      )}
    </section>
  )
}
