import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import {
  changePlan,
  fetchPlan,
  recipePage,
  restoreMeal,
  SignedOutError,
  type Meal,
  type PlannedDay,
} from './api'
import { AteDialog, Logged } from './AteThis'
import type { CameFrom } from './came-from'
import { addDays, isDay, mondayOf, nearName, today, writeDay, writeWeek } from './days'
import EntryDialog from './EntryDialog'
import { LABEL_NAMES } from './meal-labels'
import MealDialog from './MealDialog'
import { writeNutrition } from './nutrition'

type Props = {
  onSignedOut: () => void
  /** What to show for an address that isn't a day. */
  notFound: ReactNode
}

/** `/plan` is this week, `/plan/2026-12-22` the week with that day. */
export default function Plan({ onSignedOut, notFound }: Props) {
  const { day = today() } = useParams()
  return isDay(day) ? <WeekPlan monday={mondayOf(day)} onSignedOut={onSignedOut} /> : notFound
}

/** The dialog that is open. */
type Open = { kind: 'add'; day: string } | { kind: 'change' | 'ate'; meal: Meal }

type Load = { monday: string; days: PlannedDay[] | null; error: string | null }

function WeekPlan({ monday, onSignedOut }: { monday: string; onSignedOut: () => void }) {
  const navigate = useNavigate()
  const [load, setLoad] = useState<Load | null>(null)
  // One more after every change, to read the week again.
  const [changes, setChanges] = useState(0)
  const [open, setOpen] = useState<Open | null>(null)
  const [removed, setRemoved] = useState<Meal | null>(null)
  const [logged, setLogged] = useState<string | null>(null)
  const [problem, setProblem] = useState<string | null>(null)
  // Another week never shows this one's meals while it loads.
  const days = load?.monday === monday ? load.days : null
  const error = load?.monday === monday ? load.error : null
  const thisWeek = monday === mondayOf(today())

  useEffect(() => {
    document.title = 'Meal plan · CEPI'
    return () => {
      document.title = 'CEPI'
    }
  }, [])

  useEffect(() => {
    let active = true
    fetchPlan(monday, addDays(monday, 6))
      .then((loaded) => active && setLoad({ monday, days: loaded, error: null }))
      .catch((failure: unknown) => {
        if (!active) return
        if (failure instanceof SignedOutError) onSignedOut()
        // What is on the page stays there.
        else setLoad((last) => ({ monday, days: last?.monday === monday ? last.days : null, error: String(failure) }))
      })
    return () => {
      active = false
    }
  }, [monday, changes, onSignedOut])

  const reload = useCallback(() => setChanges((n) => n + 1), [])

  // Again whenever the user comes back to the page: the others change the plan too.
  useEffect(() => {
    const refresh = () => {
      if (document.visibilityState === 'visible') reload()
    }
    document.addEventListener('visibilitychange', refresh)
    return () => document.removeEventListener('visibilitychange', refresh)
  }, [reload])

  // On a phone, today can be below the fold.
  const todayRow = useRef<HTMLElement>(null)
  const loaded = days !== null
  useEffect(() => {
    if (loaded) todayRow.current?.scrollIntoView?.({ block: 'nearest' })
  }, [loaded, monday])

  function show(dialog: Open) {
    setProblem(null)
    setLogged(null)
    setOpen(dialog)
  }

  /** Makes a change that needs no dialog; the week is read again also when it fails. */
  async function run(change: () => Promise<void>) {
    setProblem(null)
    setLogged(null)
    try {
      await change()
    } catch (failure) {
      if (failure instanceof SignedOutError) return onSignedOut()
      setProblem(failure instanceof Error ? failure.message : String(failure))
    }
    reload()
  }

  const remove = (meal: Meal) =>
    run(async () => {
      setRemoved(null)
      const answer = await changePlan({ remove: [meal.id] })
      if (answer.removed.length > 0) setRemoved(answer.removed[0])
    })

  const undo = (meal: Meal) =>
    run(async () => {
      await restoreMeal(meal.id)
      setRemoved(null)
    })

  function handleSaved(day: string) {
    setOpen(null)
    setRemoved(null)
    reload()
    // Follow a meal that went to another week.
    if (mondayOf(day) !== monday) navigate(`/plan/${day}`)
  }

  return (
    <main className="page plan-page">
      <h1>Meal plan</h1>
      <nav className="day-nav" aria-label="Week">
        <Link className="button-quiet" to={`/plan/${addDays(monday, -7)}`} aria-label="Previous week">
          ←
        </Link>
        <h2>
          {thisWeek && <>This week, </>}
          <span>{writeWeek(monday)}</span>
        </h2>
        <Link className="button-quiet" to={`/plan/${addDays(monday, 7)}`} aria-label="Next week">
          →
        </Link>
        {!thisWeek && <Link to="/plan">Go to this week</Link>}
      </nav>
      {!days && !error && <p className="status">Loading the plan…</p>}
      {error && <p role="alert">Couldn't load the plan: {error}</p>}
      {problem && (
        <p role="alert" className="notice">
          {problem}
        </p>
      )}
      {days?.every(({ meals }) => meals.length === 0) && (
        <p className="hint">Nothing planned in this week yet. Add meals here, or plan the week with Claude.</p>
      )}
      {days?.map(({ day, meals }) => {
        const near = nearName(day)
        return (
          <section
            key={day}
            ref={day === today() ? todayRow : undefined}
            className="plan-day"
            aria-labelledby={`day-${day}`}
            aria-current={day === today() ? 'date' : undefined}
          >
            <div className="plan-day-head">
              <h2 id={`day-${day}`}>
                {near && <>{near}, </>}
                <span>{writeDay(day)}</span>
              </h2>
              <button type="button" aria-label={`Add a meal on ${writeDay(day)}`} onClick={() => show({ kind: 'add', day })}>
                Add
              </button>
            </div>
            <ul className="meals">
              {meals.map((meal) => (
                <MealRow
                  key={meal.id}
                  meal={meal}
                  onAte={() => show({ kind: 'ate', meal })}
                  onChange={() => show({ kind: 'change', meal })}
                  onRemove={() => void remove(meal)}
                />
              ))}
            </ul>
          </section>
        )
      })}
      {open?.kind === 'add' && (
        <MealDialog day={open.day} onClose={() => setOpen(null)} onSaved={handleSaved} onSignedOut={onSignedOut} />
      )}
      {open?.kind === 'change' && (
        <MealDialog
          day={open.meal.day}
          meal={open.meal}
          onClose={() => {
            setOpen(null)
            reload()
          }}
          onSaved={handleSaved}
          onSignedOut={onSignedOut}
        />
      )}
      {open?.kind === 'ate' && (
        <LogMeal
          meal={open.meal}
          onClose={() => setOpen(null)}
          onLogged={(day) => {
            setOpen(null)
            setRemoved(null)
            setLogged(day)
          }}
          onSignedOut={onSignedOut}
        />
      )}
      <div role="status">
        {removed && (
          <div className="undo">
            <span>Removed “{removed.title}”.</span>
            <button type="button" onClick={() => void undo(removed)}>
              Undo
            </button>
          </div>
        )}
        {logged && (
          <div className="undo">
            <span>
              <Logged day={logged} />
            </span>
            <button type="button" onClick={() => setLogged(null)}>
              Close
            </button>
          </div>
        )}
      </div>
    </main>
  )
}

type LogProps = { meal: Meal; onClose: () => void; onLogged: (day: string) => void; onSignedOut: () => void }

/** The user logs their own portion: by servings, or by what they know when the meal has no nutrition. */
function LogMeal({ meal, onClose, onLogged, onSignedOut }: LogProps) {
  const { recipe, title, day } = meal
  if (recipe?.nutrition) {
    return (
      <AteDialog
        recipe={{ id: recipe.id, title, nutrition: recipe.nutrition }}
        day={day}
        onClose={onClose}
        onLogged={onLogged}
        onSignedOut={onSignedOut}
      />
    )
  }
  return <EntryDialog name={title} day={day} onClose={onClose} onSaved={onLogged} onSignedOut={onSignedOut} />
}

type RowProps = { meal: Meal; onAte: () => void; onChange: () => void; onRemove: () => void }

function MealRow({ meal, onAte, onChange, onRemove }: RowProps) {
  const { title, label, recipe, servings, leftovers } = meal
  return (
    <li>
      <div>
        {label && <p className="meal-label">{LABEL_NAMES[label]}</p>}
        <strong>
          {recipe ? (
            <Link to={recipePage(recipe.address)} state={{ from: 'plan' } satisfies CameFrom}>
              {title}
            </Link>
          ) : (
            title
          )}
        </strong>
        {leftovers && <span> · leftovers</span>}
        {servings !== null && (
          <span>
            {' '}
            · {servings} {servings === 1 ? 'serving' : 'servings'}
          </span>
        )}
        {recipe?.nutrition && <p className="hint">{writeNutrition(recipe.nutrition)} per serving</p>}
        {meal.from_recipe && !recipe && <p className="hint">The recipe isn't available any more.</p>}
      </div>
      <div className="row-actions">
        <button type="button" aria-label={`Ate this: ${title}`} onClick={onAte}>
          Ate this
        </button>
        <button type="button" aria-label={`Change ${title}`} onClick={onChange}>
          Change
        </button>
        <button type="button" aria-label={`Remove ${title}`} onClick={onRemove}>
          Remove
        </button>
      </div>
    </li>
  )
}
