import { useContext, useEffect, useLayoutEffect, useState } from 'react'
import { Link } from 'react-router'
import {
  deleteAccount,
  disconnectApp,
  fetchConnectedApps,
  fetchHousehold,
  fetchInviteLinks,
  fetchPreferences,
  MAX_PREFERENCES,
  saveLanguage,
  savePreferences,
  SIGN_IN_URL,
  SignedOutError,
  type ConnectedApp,
  type ConnectedApps,
  type OpenLink,
} from './api'
import ConfirmDialog from './ConfirmDialog'
import ConnectAssistant from './ConnectAssistant'
import { GroceriesContext } from './groceries-store'
import InviteSomeone from './InviteSomeone'
import { LANGUAGE_NAMES, LANGUAGES, setLanguage, useLanguage, type Language } from './language'
import { useLeaveWarning } from './leave-warning'
import LeaveQuestion from './LeaveQuestion'
import { describeProblem } from './problems'
import { useTexts } from './texts'
import { useTitle } from './use-title'

type Load =
  | { kind: 'loading' }
  | { kind: 'error'; error: unknown }
  | {
      kind: 'loaded'
      preferences: string
      connected: ConnectedApps
      /** Whether there is anyone else in the household: their AI assistants read the preferences too. */
      othersRead: boolean
      inviteLinks: OpenLink[]
    }

/** `/settings` */
export default function Settings({ onSignedOut }: { onSignedOut: () => void }) {
  const t = useTexts()
  const [load, setLoad] = useState<Load>({ kind: 'loading' })
  const [preferencesDirty, setPreferencesDirty] = useState(false)
  const { leaving } = useLeaveWarning(preferencesDirty)

  useEffect(() => {
    window.scrollTo(0, 0)
  }, [])
  useTitle(t.settingsPage)

  useEffect(() => {
    let active = true
    Promise.all([fetchPreferences(), fetchConnectedApps(), fetchHousehold(), fetchInviteLinks()])
      .then(([preferences, connected, { members }, inviteLinks]) => {
        if (!active) return
        setLoad({ kind: 'loaded', preferences, connected, othersRead: members.length > 1, inviteLinks })
      })
      .catch((error: unknown) => {
        if (!active) return
        if (error instanceof SignedOutError) onSignedOut()
        else setLoad({ kind: 'error', error })
      })
    return () => {
      active = false
    }
  }, [onSignedOut])

  return (
    <main className="page settings-page">
      <div className="settings-head">
        <h1>{t.settingsPage}</h1>
        <LanguageChoice onSignedOut={onSignedOut} />
      </div>
      {load.kind === 'loading' && <p className="status">{t.settings.loading}</p>}
      {load.kind === 'error' && <p role="alert">{t.settings.couldntLoad(describeProblem(t, load.error))}</p>}
      {load.kind === 'loaded' && (
        <div className="settings-cards">
          <Assistant url={load.connected.mcp_url} initial={load.connected.apps} />
          <Preferences initial={load.preferences} othersRead={load.othersRead} onDirty={setPreferencesDirty} />
          <div className="settings-side">
            <InviteSomeone initial={load.inviteLinks} />
            <Account othersStay={load.othersRead} onDeleted={onSignedOut} />
          </div>
        </div>
      )}
      {leaving && <LeaveQuestion {...leaving} />}
    </main>
  )
}

/** Saved at once. It asks nothing to load, so that whoever can't read the page finds it. */
function LanguageChoice({ onSignedOut }: { onSignedOut: () => void }) {
  const t = useTexts()
  const language = useLanguage()
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<unknown>(null)

  async function choose(next: Language) {
    if (busy || next === language) return
    setBusy(true)
    setProblem(null)
    try {
      await saveLanguage(next)
      setLanguage(next)
    } catch (error) {
      if (error instanceof SignedOutError) return onSignedOut()
      setProblem(error)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="settings-language">
      <div className="filter" role="group" aria-label={t.settings.language} aria-describedby="language-hint">
        {LANGUAGES.map((each) => (
          <button key={each} type="button" lang={each} aria-pressed={each === language} onClick={() => void choose(each)}>
            {LANGUAGE_NAMES[each]}
          </button>
        ))}
      </div>
      <p className="hint" id="language-hint">
        {t.settings.languageHint}
      </p>
      {problem !== null && (
        <p role="alert" className="problem">
          {t.form.notSaved(describeProblem(t, problem))}
        </p>
      )}
    </div>
  )
}

type SaveState = { kind: 'idle' | 'saving' | 'saved' } | { kind: 'failed'; error: unknown }

type PreferencesProps = {
  initial: string
  /** Whether there is anyone else in the household. */
  othersRead: boolean
  /** Called when there is, or no longer is, something to save. */
  onDirty: (dirty: boolean) => void
}

function Preferences({ initial, othersRead, onDirty }: PreferencesProps) {
  const t = useTexts()
  const { settings } = t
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
      setState({ kind: 'failed', error })
    }
  }

  return (
    <section className="settings-card settings-preferences" aria-labelledby="preferences-heading">
      <h2 id="preferences-heading">{settings.preferences}</h2>
      <p className="hint" id="preferences-hint">
        {settings.preferencesHint}
        {othersRead && ` ${settings.preferencesOthers}`}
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
            placeholder={settings.preferencesExample}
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
            {state.error instanceof SignedOutError ? (
              <>
                {t.form.notSavedSignedOut}{' '}
                {t.form.signInAgain((text) => (
                  <a href={SIGN_IN_URL} target="_blank" rel="noreferrer">
                    {text}
                  </a>
                ))}
              </>
            ) : (
              t.form.notSaved(describeProblem(t, state.error))
            )}
          </div>
        )}
        <div className="save-row">
          <button type="submit" className="button" disabled={state.kind === 'saving' || !dirty}>
            {state.kind === 'saving' ? t.saving : t.save}
          </button>
          <span role="status">{state.kind === 'saved' && settings.saved}</span>
        </div>
      </form>
    </section>
  )
}

/** The apps that are connected, or how to connect the first one. */
function Assistant({ url, initial }: { url: string; initial: ConnectedApp[] }) {
  const t = useTexts()
  const { settings } = t
  const [apps, setApps] = useState(initial)
  const [asking, setAsking] = useState<ConnectedApp | null>(null)
  const [busy, setBusy] = useState(false)
  const [failure, setFailure] = useState<{ app: ConnectedApp; error: unknown } | null>(null)

  async function disconnect(app: ConnectedApp) {
    setBusy(true)
    setFailure(null)
    try {
      await disconnectApp(app.id)
      setApps((all) => all.filter((a) => a.id !== app.id))
    } catch (error) {
      // Stays on the page even when signed out: the preferences may have unsaved changes.
      setFailure({ app, error })
    } finally {
      setBusy(false)
      setAsking(null)
    }
  }

  const nameOf = (app: ConnectedApp) => app.name || t.connect.nameless

  return (
    <>
      <section className="settings-card settings-assistant tinted" aria-labelledby="assistant-heading">
        <div>
          <h2 id="assistant-heading">{apps.length > 0 ? settings.connected : settings.connect}</h2>
          <p>{apps.length > 0 ? `${settings.connectedText} ${settings.appsHint}` : settings.connectText}</p>
        </div>
        <div>
          {failure && (
            <div role="alert" className="notice">
              {settings.stillConnected(nameOf(failure.app), describeProblem(t, failure.error))}
            </div>
          )}
          {apps.length === 0 ? (
            <ConnectAssistant url={url} />
          ) : (
            <>
              <ul className="apps" aria-label={settings.apps}>
                {apps.map((app) => (
                  <li key={app.id}>
                    <div>
                      <strong>{nameOf(app)}</strong>
                      <p className="hint">{settings.connectedOn(app.connected_at, app.last_used_at)}</p>
                    </div>
                    <button type="button" aria-label={settings.disconnectLabel(nameOf(app))} onClick={() => setAsking(app)}>
                      {settings.disconnect}
                    </button>
                  </li>
                ))}
              </ul>
              <details>
                <summary>{settings.connectAnother}</summary>
                <ConnectAssistant url={url} />
              </details>
            </>
          )}
        </div>
      </section>
      {/* Not in the card, whose colours it would take. */}
      {asking && (
        <ConfirmDialog
          title={settings.disconnectTitle(nameOf(asking))}
          confirm={settings.disconnect}
          cancel={t.cancel}
          busy={busy}
          onConfirm={() => void disconnect(asking)}
          onCancel={() => setAsking(null)}
        >
          <p>{settings.disconnectText}</p>
        </ConfirmDialog>
      )}
    </>
  )
}

/** What CEPI keeps, and deleting it all. */
function Account({ othersStay, onDeleted }: { othersStay: boolean; onDeleted: () => void }) {
  const t = useTexts()
  const { settings } = t
  const groceries = useContext(GroceriesContext)
  const [asking, setAsking] = useState(false)
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<unknown>(null)

  async function deleteIt() {
    setBusy(true)
    setProblem(null)
    try {
      await deleteAccount()
      groceries?.forgetTicks()
      // Not a page to come back to after signing in.
      window.history.replaceState(null, '', '/')
      onDeleted()
    } catch (error) {
      setProblem(error)
      setBusy(false)
      setAsking(false)
    }
  }

  return (
    <section className="settings-card" aria-labelledby="account-heading">
      <h2 id="account-heading">{settings.account}</h2>
      <p>{settings.privacy((text) => <Link to="/privacy">{text}</Link>)}</p>
      {problem !== null && (
        <div role="alert" className="notice">
          {settings.notDeleted(describeProblem(t, problem))}
        </div>
      )}
      <button type="button" className="settings-delete" onClick={() => setAsking(true)}>
        {settings.deleteAccount}
      </button>
      {asking && (
        <ConfirmDialog
          title={settings.deleteTitle}
          confirm={settings.deleteAccount}
          cancel={t.cancel}
          busy={busy}
          onConfirm={() => void deleteIt()}
          onCancel={() => setAsking(false)}
        >
          <p>{settings.deleteText}</p>
          <p>{othersStay ? settings.deleteShared : settings.deleteAlone}</p>
          <p>{settings.deleteAgain}</p>
        </ConfirmDialog>
      )}
    </section>
  )
}
