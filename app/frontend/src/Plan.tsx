import { useCallback, useEffect, useRef, useState, type ReactNode, type Ref } from 'react'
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
import { addDays, isDay, mondayOf, nearName, today, writeDay, writeWeek, writeWeekday } from './days'
import DayPicture from './DayPicture'
import { mainMeal } from './main-meal'
import EntryDialog from './EntryDialog'
import GroceryDock from './GroceryDock'
import { useGroceries } from './groceries-store'
import Icon from './Icon'
import MealDialog from './MealDialog'
import MealTag from './MealTag'
import Menu from './Menu'
import { writeNutrition } from './nutrition'
import { useRecipePhotos } from './recipe-photos'
import { dayTint, tintStyle, useAppTint, useTint } from './tint'
import { useNeeded } from './week-needs'

type Props = {
  onSignedOut: () => void
  /** What to show for an address that isn't a day. */
  notFound: ReactNode
}

/** `/plan` is this week, `/plan/2026-12-22` the week with that day. */
export default function Plan({ onSignedOut, notFound }: Props) {
  const { day = today() } = useParams()
  return isDay(day) ? <WeekPlan day={day} onSignedOut={onSignedOut} /> : notFound
}

/** The dialog that is open. */
type Open = { kind: 'add'; day: string } | { kind: 'change' | 'ate'; meal: Meal }

type Load = { monday: string; days: PlannedDay[] | null; error: string | null }

/** `day`: the one that is open at first. */
function WeekPlan({ day: first, onSignedOut }: { day: string; onSignedOut: () => void }) {
  const monday = mondayOf(first)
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
  const photos = useRecipePhotos()
  const thisWeek = monday === mondayOf(today())
  const needed = useNeeded(days)
  // Of another week, it doesn't count.
  const [chosen, setChosen] = useState(first)
  const shownDay = mondayOf(chosen) === monday ? chosen : first
  const main = mainMeal(days?.find(({ day }) => day === shownDay)?.meals ?? [])
  useAppTint(useTint(photos[main?.recipe?.id ?? ''], dayTint(shownDay)))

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

  // Where the days are below each other, today can be below the fold.
  const todayRow = useRef<HTMLElement>(null)
  const loaded = days !== null
  useEffect(() => {
    const below = window.matchMedia?.('(max-width: 60rem)').matches
    if (loaded && below) todayRow.current?.scrollIntoView?.({ block: 'start' })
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
    setChosen(day)
    reload()
    // Follow a meal that went to another week.
    if (mondayOf(day) !== monday) navigate(`/plan/${day}`)
  }

  return (
    <main className="page plan-page">
      <div className="plan-head">
        <h1>Meal plan</h1>
        <nav className="day-nav" aria-label="Week">
          <Link className="button-quiet" to={`/plan/${addDays(monday, -7)}`} aria-label="Previous week">
            <Icon name="left" />
          </Link>
          <h2>
            {thisWeek && <>This week, </>}
            <span>{writeWeek(monday)}</span>
          </h2>
          <Link className="button-quiet" to={`/plan/${addDays(monday, 7)}`} aria-label="Next week">
            <Icon name="right" />
          </Link>
          {!thisWeek && <Link to="/plan">Go to this week</Link>}
        </nav>
      </div>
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
      {days && (
        <div className="plan-board">
          <div className="plan-week">
            {days.map((planned) => (
              <DayPanel
                key={planned.day}
                {...planned}
                ref={planned.day === today() ? todayRow : undefined}
                open={planned.day === shownDay}
                photos={photos}
                needs={[...needed].filter(([, on]) => on.includes(planned.day)).map(([name]) => name)}
                onOpen={() => setChosen(planned.day)}
                onAdd={() => show({ kind: 'add', day: planned.day })}
                onAte={(meal) => show({ kind: 'ate', meal })}
                onChange={(meal) => show({ kind: 'change', meal })}
                onRemove={(meal) => void remove(meal)}
              />
            ))}
          </div>
          <GroceryDock day={shownDay} needed={needed} />
        </div>
      )}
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
              <Icon name="undo" />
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

type DayProps = PlannedDay & {
  ref?: Ref<HTMLElement>
  /** Whether it shows its meals; the others are narrow (CSS). */
  open: boolean
  photos: Record<string, string>
  /** The names of what its recipes need. */
  needs: string[]
  onOpen: () => void
  onAdd: () => void
  onAte: (meal: Meal) => void
  onChange: (meal: Meal) => void
  onRemove: (meal: Meal) => void
}

function DayPanel({ ref, day, meals, open, photos, needs, onOpen, onAdd, onAte, onChange, onRemove }: DayProps) {
  const near = nearName(day)
  const main = mainMeal(meals)
  const photo = photos[main?.recipe?.id ?? '']
  const tint = useTint(photo, dayTint(day))
  const [, { items }] = useGroceries()
  const heading = useRef<HTMLHeadingElement>(null)
  const toBuy = needs.filter((name) => items?.some((item) => item.name === name && item.to_buy))
  return (
    <section
      ref={ref}
      className={open ? 'plan-day tinted open' : 'plan-day tinted'}
      style={tintStyle(tint)}
      aria-labelledby={`day-${day}`}
      aria-current={day === today() ? 'date' : undefined}
    >
      <DayPicture photo={photo} planned={meals.length > 0} />
      {!open && (
        <button
          type="button"
          className="day-select"
          aria-label={`Show ${writeDay(day)}`}
          onClick={() => {
            onOpen()
            // The button goes, and days above may close: stay with this one.
            requestAnimationFrame(() => {
              heading.current?.focus({ preventScroll: true })
              heading.current?.scrollIntoView?.({ block: 'nearest' })
            })
          }}
        />
      )}
      <h2 id={`day-${day}`} ref={heading} tabIndex={-1}>
        <span className="visually-hidden">
          {near && `${near}, `}
          {writeDay(day)}
        </span>
        <span className="day-number" aria-hidden="true">
          {Number(day.slice(8))}
        </span>
        <span className="day-name" aria-hidden="true">
          {near === 'Today' ? near : writeWeekday(day)}
        </span>
      </h2>
      {!open && (
        <p className="day-short" aria-hidden="true">
          {main?.title ?? 'Nothing yet'}
          {meals.length > 1 && <span> and {meals.length - 1} more</span>}
        </p>
      )}
      <div className="day-open">
        <ul className="meals">
          {meals.map((meal) => (
            <MealRow
              key={meal.id}
              meal={meal}
              onAte={() => onAte(meal)}
              onChange={() => onChange(meal)}
              onRemove={() => onRemove(meal)}
            />
          ))}
        </ul>
        {toBuy.length > 0 && <p className="day-needs">To buy: {toBuy.join(', ')}</p>}
        <button type="button" className="add-meal" aria-label={`Add a meal on ${writeDay(day)}`} onClick={onAdd}>
          <Icon name="plus" />
          Add a meal
        </button>
      </div>
    </section>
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
    <li className="meal">
      <div className="meal-text">
        {label && <MealTag label={label} />}
        <strong>
          {recipe ? (
            <Link to={recipePage(recipe.address)} state={{ from: 'plan' } satisfies CameFrom}>
              {title}
            </Link>
          ) : (
            title
          )}
        </strong>
        {leftovers && <p className="hint">Leftovers</p>}
        {servings !== null && (
          <p className="hint">
            {servings} {servings === 1 ? 'serving' : 'servings'}
          </p>
        )}
        {recipe?.nutrition && (
          <p className="hint">{writeNutrition(recipe.nutrition, ['calories', 'protein'])} per serving</p>
        )}
        {meal.from_recipe && !recipe && <p className="hint">The recipe isn't available any more.</p>}
      </div>
      <div className="row-actions">
        {recipe && (
          <Link
            className="button"
            aria-label={`Open recipe: ${title}`}
            to={recipePage(recipe.address)}
            state={{ from: 'plan' } satisfies CameFrom}
          >
            Open recipe
          </Link>
        )}
        <button type="button" aria-label={`Ate this: ${title}`} onClick={onAte}>
          Ate this
        </button>
        <Menu
          label={`More for ${title}`}
          items={[
            { label: 'Change', name: `Change ${title}`, icon: 'edit', onSelect: onChange },
            { label: 'Remove', name: `Remove ${title}`, icon: 'trash', onSelect: onRemove },
          ]}
        />
      </div>
    </li>
  )
}
