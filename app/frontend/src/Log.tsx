import { useCallback, useEffect, useState, type ReactNode } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import {
  deleteLogEntry,
  fetchLog,
  NotFoundError,
  recipePage,
  SignedOutError,
  type LogEntry,
  type LogPage,
  type Nutrient,
  type Sum,
} from './api'
import ConfirmDialog from './ConfirmDialog'
import { addDays, isDay, nearName, today, writeDay, writeShortDay } from './days'
import EntryDialog from './EntryDialog'
import Icon from './Icon'
import { formatAmount } from './line'
import Menu from './Menu'
import { NUTRIENTS, writeNumber, writeNutrition, writeSum } from './nutrition'

type Props = {
  onSignedOut: () => void
  /** What to show for an address that isn't a day. */
  notFound: ReactNode
}

/** `/log` is today, `/log/2026-12-22` any other day. */
export default function Log({ onSignedOut, notFound }: Props) {
  const { day = today() } = useParams()
  return isDay(day) ? <DayLog day={day} onSignedOut={onSignedOut} /> : notFound
}

type Load = { day: string; page: LogPage | null; error: string | null }

function DayLog({ day, onSignedOut }: { day: string; onSignedOut: () => void }) {
  const navigate = useNavigate()
  const [load, setLoad] = useState<Load | null>(null)
  // One more after every change, to read the day again.
  const [changes, setChanges] = useState(0)
  const [editing, setEditing] = useState<LogEntry | 'new' | null>(null)
  // Another day never shows this one's entries while it loads.
  const page = load?.day === day ? load.page : null
  const error = load?.day === day ? load.error : null

  useEffect(() => {
    document.title = 'Food log · CEPI'
    return () => {
      document.title = 'CEPI'
    }
  }, [])

  useEffect(() => {
    let active = true
    fetchLog(day)
      .then((loaded) => active && setLoad({ day, page: loaded, error: null }))
      .catch((failure: unknown) => {
        if (!active) return
        if (failure instanceof SignedOutError) onSignedOut()
        else setLoad({ day, page: null, error: String(failure) })
      })
    return () => {
      active = false
    }
  }, [day, changes, onSignedOut])

  const reload = useCallback(() => setChanges((n) => n + 1), [])
  const near = nearName(day)

  return (
    <main className="page log-page">
      <h1>Food log</h1>
      <nav className="day-nav" aria-label="Day">
        <Link className="button-quiet" to={`/log/${addDays(day, -1)}`} aria-label="Previous day">
          <Icon name="left" />
        </Link>
        <h2>
          {near && <>{near}, </>}
          <span>{writeDay(day)}</span>
        </h2>
        <Link className="button-quiet" to={`/log/${addDays(day, 1)}`} aria-label="Next day">
          <Icon name="right" />
        </Link>
        {near !== 'Today' && <Link to="/log">Go to today</Link>}
      </nav>
      {!page && !error && <p className="status">Loading the log…</p>}
      {error && <p role="alert">Couldn't load the log: {error}</p>}
      {page && (
        <>
          <Totals page={page} />
          <section aria-labelledby="entries-heading">
            <h2 id="entries-heading">Eaten</h2>
            {page.entries.length === 0 && <p className="hint">Nothing logged on this day.</p>}
            <ul className="entries">
              {page.entries.map((entry) => (
                <Entry
                  key={entry.id}
                  entry={entry}
                  onEdit={() => setEditing(entry)}
                  onDeleted={reload}
                  onSignedOut={onSignedOut}
                />
              ))}
            </ul>
            <button type="button" className="button" onClick={() => setEditing('new')}>
              <Icon name="plus" />
              Add entry
            </button>
          </section>
          <Week page={page} />
        </>
      )}
      {editing && (
        <EntryDialog
          entry={editing === 'new' ? undefined : editing}
          day={day}
          onClose={() => setEditing(null)}
          onSaved={(savedDay) => {
            setEditing(null)
            reload()
            if (savedDay !== day) navigate(`/log/${savedDay}`)
          }}
          onSignedOut={onSignedOut}
        />
      )}
    </main>
  )
}

/** The day's total against the targets. */
function Totals({ page: { total, targets } }: { page: LogPage }) {
  const hasTargets = NUTRIENTS.some(({ key }) => targets[key] !== null)
  return (
    <section className="log-total tinted" aria-labelledby="total-heading">
      <h2 id="total-heading">Total</h2>
      <dl className="totals">
        {NUTRIENTS.map(({ key, label, unit }) => {
          const target = targets[key]
          const eaten = total.nutrition[key]
          return (
            <div key={key} className={`total-${key}`}>
              <dt>{label}</dt>
              <dd>
                <strong>{writeSum(total, key, unit)}</strong>
                <span className="of">
                  {target === null ? eaten !== null && ` ${unit}` : ` of ${writeNumber(target, unit)} ${unit}`}
                </span>
                {target !== null && (
                  <span className="bar" aria-hidden="true">
                    <span style={{ width: `${Math.min(100, ((eaten ?? 0) / target) * 100)}%` }} />
                  </span>
                )}
              </dd>
            </div>
          )
        })}
      </dl>
      {total.incomplete.length > 0 && (
        <p className="hint">This total is incomplete: some entries don't say {listOf(total.incomplete)}.</p>
      )}
      <p className="hint">
        {hasTargets ? (
          <Link to="/settings#targets">Change your targets</Link>
        ) : (
          <>
            You have no daily targets. <Link to="/settings#targets">Set them in Settings</Link>
          </>
        )}
      </p>
    </section>
  )
}

/** "protein, carbs or fat" */
function listOf(nutrients: Nutrient[]): string {
  const names = NUTRIENTS.filter(({ key }) => nutrients.includes(key)).map(({ label }) => label.toLowerCase())
  return names.length < 2 ? names.join() : `${names.slice(0, -1).join(', ')} or ${names.at(-1)}`
}

type EntryProps = { entry: LogEntry; onEdit: () => void; onDeleted: () => void; onSignedOut: () => void }

function Entry({ entry, onEdit, onDeleted, onSignedOut }: EntryProps) {
  const [asking, setAsking] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const { name, servings, recipe } = entry

  async function handleDelete() {
    setBusy(true)
    setError(null)
    try {
      await deleteLogEntry(entry.id)
    } catch (failure) {
      if (failure instanceof SignedOutError) return onSignedOut()
      // Not found: it is gone already.
      if (!(failure instanceof NotFoundError)) {
        setBusy(false)
        setError(failure instanceof Error ? failure.message : String(failure))
        return
      }
    }
    onDeleted()
  }

  return (
    <li>
      <div>
        <strong>{recipe ? <Link to={recipePage(recipe.address)}>{name}</Link> : name}</strong>
        {servings !== null && (
          <span>
            {' '}
            · {formatAmount(servings, undefined)} {servings > 1 ? 'servings' : 'serving'}
          </span>
        )}
        <p className="hint">{writeNutrition(entry.nutrition)}</p>
      </div>
      <div className="row-actions">
        <Menu
          label={`More for ${name}`}
          items={[
            { label: 'Change', name: `Change ${name}`, icon: 'edit', onSelect: onEdit },
            { label: 'Delete', name: `Delete ${name}`, icon: 'trash', danger: true, onSelect: () => setAsking(true) },
          ]}
        />
      </div>
      {asking && (
        <ConfirmDialog
          title={`Delete “${name}” from the log?`}
          confirm="Delete"
          cancel="Cancel"
          busy={busy}
          onConfirm={() => void handleDelete()}
          onCancel={() => {
            setAsking(false)
            setError(null)
          }}
        >
          {error && <p role="alert">That didn't work: {error}</p>}
        </ConfirmDialog>
      )}
    </li>
  )
}

/** The 7 days up to the day, and their average. */
function Week({ page: { week, average } }: { page: LogPage }) {
  const logged = week.filter(({ total }) => total).length
  const incomplete = average !== null && average.incomplete.length > 0
  return (
    <section aria-labelledby="week-heading">
      <h2 id="week-heading">Last 7 days</h2>
      <table className="week">
        <thead>
          <tr>
            <th scope="col">Day</th>
            {NUTRIENTS.map(({ key, label, unit }) => (
              <th scope="col" key={key}>
                {label} <span className="hint">{unit}</span>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {week.map(({ day, total }) => (
            <tr key={day}>
              <th scope="row">
                <Link to={`/log/${day}`}>{writeShortDay(day)}</Link>
              </th>
              <SumCells sum={total} />
            </tr>
          ))}
        </tbody>
        {average && (
          <tfoot>
            <tr>
              <th scope="row">Average</th>
              <SumCells sum={average} />
            </tr>
          </tfoot>
        )}
      </table>
      <p className="hint">
        {average
          ? `The average is over the ${logged === 1 ? 'one day that has' : `${logged} days that have`} entries.`
          : 'Nothing logged in these days.'}
        {incomplete && ' ≥ means at least: some entries don’t say that value.'}
      </p>
    </section>
  )
}

function SumCells({ sum }: { sum: Sum | null }) {
  return NUTRIENTS.map(({ key, unit }) => {
    const value = sum?.nutrition[key] ?? null
    if (sum && value === null) return <td key={key}>?</td>
    return (
      <td key={key}>
        {value === null ? '–' : `${sum!.incomplete.includes(key) ? '≥ ' : ''}${writeNumber(value, unit)}`}
      </td>
    )
  })
}
