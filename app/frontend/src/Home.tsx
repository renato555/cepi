import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router'
import {
  fetchLog,
  fetchPlan,
  fetchRecipes,
  recipePage,
  SignedOutError,
  type LogPage,
  type Meal,
  type PlannedDay,
  type Grocery,
  type RecipeCard,
} from './api'
import type { CameFrom } from './came-from'
import { addDays, today, writeDay, writeWeekday } from './days'
import { useGroceries } from './groceries-store'
import Icon from './Icon'
import { InvitationNotice } from './Invitations'
import { writeAmounts } from './line'
import MealDialog from './MealDialog'
import { LABEL_NAMES } from './meal-labels'
import { NUTRIENTS, writeNumber, writeNutrition, writeSum } from './nutrition'
import DayPicture from './DayPicture'
import { mainMeal } from './main-meal'
import { dayTint, tintStyle, useAppTint, useTint } from './tint'

const SHOWN_GROCERIES = 5

/** The meal of the day that comes next: breakfast is over at 10, lunch at 15. */
function nextMeal(meals: Meal[], hour = new Date().getHours()): Meal | undefined {
  const over = (meal: Meal) => (meal.label === 'breakfast' && hour >= 10) || (meal.label === 'lunch' && hour >= 15)
  return meals.find((meal) => !over(meal)) ?? meals.at(-1)
}

type Props = { onSignedOut: () => void }

/** `/` for someone who is signed in: what to eat today, the week, what to buy, and the day's targets. */
export default function Home({ onSignedOut }: Props) {
  const [recipes, setRecipes] = useState<RecipeCard[] | null>(null)
  const [days, setDays] = useState<PlannedDay[] | null>(null)
  const [log, setLog] = useState<LogPage | null>(null)
  const [store, { items }] = useGroceries()
  const [planning, setPlanning] = useState<{ day: string; meal?: Meal } | null>(null)
  const [failed, setFailed] = useState(false)
  // One more to read everything again.
  const [round, setRound] = useState(0)
  const reload = useCallback(() => setRound((n) => n + 1), [])

  useEffect(() => {
    let active = true
    const show = <T,>(request: Promise<T>, set: (loaded: T) => void) =>
      request.then(
        (loaded) => active && set(loaded),
        (error: unknown) => {
          if (!active) return
          if (error instanceof SignedOutError) onSignedOut()
          else setFailed(true)
        },
      )
    void show(fetchRecipes(), setRecipes)
    void show(fetchPlan(today(), addDays(today(), 6)), setDays)
    void show(fetchLog(today()), setLog)
    void store.sync()
    return () => {
      active = false
    }
  }, [round, store, onSignedOut])

  const cardOf = (meal?: Meal) => recipes?.find((recipe) => recipe.id === meal?.recipe?.id)
  const todays = days?.[0]?.meals ?? []
  const next = nextMeal(todays)
  const card = cardOf(next)
  // Not before it is known what there is to eat: the colour would change twice.
  const tint = useTint(card?.image_url, dayTint(today()))
  useAppTint(days && recipes ? tint : null, true)
  const empty = days?.find(({ day, meals }) => day > today() && meals.length === 0)?.day

  return (
    <main className="page home">
      <InvitationNotice onJoined={reload} onSignedOut={onSignedOut} />
      {failed && (
        <p role="alert" className="notice">
          Some of this couldn't be loaded. Reload the page to try again.
        </p>
      )}
      {recipes?.length === 0 && <FirstSteps />}
      {days && recipes && (
        <section className="hero tinted" aria-label="Today">
          <DayPicture photo={card?.image_url} planned={next !== undefined} />
          <div className="hero-text">
            <p className="hero-when">
              {next?.label ? `${LABEL_NAMES[next.label]} today` : 'Today'}, {writeDay(today())}
            </p>
            {next ? (
              <NextMeal meal={next} card={card} onChange={() => setPlanning({ day: next.day, meal: next })} />
            ) : (
              <>
                <h1>Nothing planned for today</h1>
                <p>Pick a recipe, or ask Claude what fits what you have at home.</p>
                <div className="hero-actions">
                  <button type="button" className="button" onClick={() => setPlanning({ day: today() })}>
                    Plan a meal
                  </button>
                </div>
              </>
            )}
            {todays.length > 1 && (
              <ul className="also-today" aria-label="Also today">
                {todays
                  .filter((meal) => meal !== next)
                  .map((meal) => (
                    <li key={meal.id}>
                      {meal.label && <span className="also-label">{LABEL_NAMES[meal.label]}</span>} {meal.title}
                    </li>
                  ))}
              </ul>
            )}
          </div>
        </section>
      )}
      <div className="home-cards">
        <ToBuy items={items?.filter((item) => item.to_buy || item.bought !== null) ?? null} />
        {log && <Eaten log={log} />}
        {recipes && recipes.length > 0 && items && days && <AskClaude items={items} day={empty} />}
      </div>
      {days && (
        <section aria-labelledby="home-week-heading">
          <div className="section-head">
            <h2 id="home-week-heading">The next days</h2>
            <Link className="button-quiet" to="/plan">
              See the plan
            </Link>
          </div>
          <ol className="home-week">
            {days.slice(1).map(({ day, meals }) => (
              <WeekDay
                key={day}
                day={day}
                meals={meals}
                photo={cardOf(mainMeal(meals))?.image_url}
                onAdd={() => setPlanning({ day })}
              />
            ))}
          </ol>
        </section>
      )}
      {planning && (
        <MealDialog
          {...planning}
          onClose={() => setPlanning(null)}
          onSaved={() => {
            setPlanning(null)
            reload()
          }}
          onSignedOut={onSignedOut}
        />
      )}
    </main>
  )
}

function NextMeal({ meal, card, onChange }: { meal: Meal; card?: RecipeCard; onChange: () => void }) {
  const { recipe } = meal
  return (
    <>
      <h1>{meal.title}</h1>
      {meal.leftovers && <p>Leftovers: nothing to cook.</p>}
      <p className="facts">
        {card && !meal.leftovers && (
          <span>
            <Icon name="clock" />
            {card.total_time}
          </span>
        )}
        {recipe?.nutrition && <span>{writeNutrition(recipe.nutrition, ['protein'])} per serving</span>}
        {meal.servings !== null && <span>Serves {meal.servings}</span>}
      </p>
      <div className="hero-actions">
        {recipe && (
          <Link className="button" to={recipePage(recipe.address)} state={{ from: 'home' } satisfies CameFrom}>
            Open the recipe
          </Link>
        )}
        <button type="button" className="on-photo" onClick={onChange}>
          Change
        </button>
      </div>
    </>
  )
}

type WeekDayProps = { day: string; meals: Meal[]; photo: string | null | undefined; onAdd: () => void }

/** A day in its colour. The whole panel is one link or button. */
function WeekDay({ day, meals, photo, onAdd }: WeekDayProps) {
  const main = mainMeal(meals)
  const tint = useTint(photo, dayTint(day))
  return (
    <li className="plan-day tinted" style={tintStyle(tint)}>
      <h3>
        <span className="visually-hidden">{writeDay(day)}</span>
        <span className="day-number" aria-hidden="true">
          {Number(day.slice(8))}
        </span>
        <span className="day-name" aria-hidden="true">
          {writeWeekday(day)}
        </span>
      </h3>
      {main ? (
        <Link className="day-select" to={`/plan/${day}`} aria-label={`${main.title}, ${writeDay(day)}`} />
      ) : (
        <button type="button" className="day-select" aria-label={`Plan a meal on ${writeDay(day)}`} onClick={onAdd} />
      )}
      <p className="day-short" aria-hidden="true">
        {main?.title ?? 'Plan a meal'}
        {meals.length > 1 && <span> and {meals.length - 1} more</span>}
      </p>
      <DayPicture photo={photo} planned={meals.length > 0} />
    </li>
  )
}

/** Something to say to Claude, made from what is at home and which day is still free. */
function AskClaude({ items, day }: { items: Grocery[]; day: string | undefined }) {
  const [copied, setCopied] = useState(false)
  const when = day ? `on ${writeDay(day).split(' ')[0]}` : 'next week'
  // What has been at home longest wants to be used up.
  const oldest = items
    .filter((item) => !item.to_buy && ['produce', 'dairy and eggs', 'meat and fish'].includes(item.section))
    .sort((a, b) => a.changed_at.localeCompare(b.changed_at))[0]
  const question = oldest
    ? `We still have ${oldest.name} at home. What could we make with it ${when}?`
    : `What could we cook ${when} with what we have at home?`
  return (
    <section className="card card-ask" aria-label="Ask Claude">
      <p>“{question}”</p>
      <button
        type="button"
        className="button"
        onClick={() => void navigator.clipboard.writeText(question).then(() => setCopied(true), () => {})}
      >
        <Icon name={copied ? 'check' : 'copy'} />
        {copied ? 'Copied. Paste it to Claude' : 'Copy for Claude'}
      </button>
    </section>
  )
}

/** What is to buy, with what was just bought still in sight. */
function ToBuy({ items }: { items: Grocery[] | null }) {
  const [store] = useGroceries()
  if (items === null) return null
  const left = items.filter((item) => item.to_buy).length
  const shown = items.slice(0, SHOWN_GROCERIES)
  return (
    <section className="card" aria-labelledby="home-groceries-heading">
      <h2 id="home-groceries-heading">
        {left === 0 ? 'Nothing to buy' : `${left} ${left === 1 ? 'thing' : 'things'} to buy`}
      </h2>
      {items.length === 0 ? (
        <p>What your planned meals need and what you use up comes here.</p>
      ) : (
        <ul className="card-list">
          {shown.map((item) => {
            const amounts = item.bought ?? item.amounts
            return (
              <li key={item.id}>
                <label className="tick">
                  <input
                    type="checkbox"
                    checked={!item.to_buy}
                    onChange={(event) => store.tick(item, event.target.checked)}
                  />
                  <span>
                    <strong>{item.name}</strong>
                  </span>
                  {amounts.length > 0 && <span className="tick-amount">{writeAmounts(amounts)}</span>}
                </label>
              </li>
            )
          })}
        </ul>
      )}
      <Link className="button-quiet" to="/groceries">
        {items.length === 0
          ? 'Fill the list'
          : items.length > shown.length
            ? `Open the list, ${items.length - shown.length} more`
            : 'Open the list'}
      </Link>
    </section>
  )
}

/** Today against the targets; only for someone who has any. Protein is the big one, or else the first. */
function Eaten({ log: { total, targets } }: { log: LogPage }) {
  const watched = NUTRIENTS.filter(({ key }) => targets[key] !== null)
  if (watched.length === 0) return null
  const main = watched.find(({ key }) => key === 'protein') ?? watched[0]
  const eaten = (key: (typeof main)['key'], unit: 'g' | 'kcal') =>
    total.nutrition[key] === null ? '0' : writeSum(total, key, unit)
  return (
    <section className="card card-eaten" aria-labelledby="home-eaten-heading">
      <h2 id="home-eaten-heading">Eaten today</h2>
      <dl>
        {[main, ...watched.filter((each) => each !== main)].map(({ key, label, unit }) => (
          <div key={key} className={key === main.key ? 'eaten-main' : undefined}>
            <dt>{label}</dt>
            <dd>
              <strong>{eaten(key, unit)}</strong>{' '}
              <span className="of">
                of {writeNumber(targets[key]!, unit)} {unit}
              </span>
            </dd>
            <span className="bar" aria-hidden="true">
              <span style={{ width: `${Math.min(100, ((total.nutrition[key] ?? 0) / targets[key]!) * 100)}%` }} />
            </span>
          </div>
        ))}
      </dl>
      <Link className="button-quiet" to="/log">
        See the log
      </Link>
    </section>
  )
}

/** For someone without recipes: how to begin. */
function FirstSteps() {
  return (
    <section className="first-steps" aria-labelledby="first-steps-heading">
      <h2 id="first-steps-heading">Three steps to your first week</h2>
      <ol>
        <li>
          <h3>Connect Claude</h3>
          <p>
            Recipes come in through Claude. <Link to="/settings">Settings</Link> has the command that connects it.
          </p>
        </li>
        <li>
          <h3>Agree on a dish</h3>
          <p>Say what you feel like and who eats. When it sounds right, say “save it”.</p>
        </li>
        <li>
          <h3>Plan and shop</h3>
          <p>Put it on a day of the meal plan and add what it needs to the groceries.</p>
        </li>
      </ol>
    </section>
  )
}
