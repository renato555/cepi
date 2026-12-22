import { useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { addPlannedDays, fetchPlan, fetchPlanNeeds, SignedOutError, type PlannedDay, type PlanNeeds } from './api'
import { addDays, nearName, today, writeDay, writeShortDay } from './days'
import Dialog from './Dialog'
import { useGroceries } from './groceries-store'
import { toPicks, type Picked } from './needs'
import NeedsPicker from './NeedsPicker'

/** How far ahead the user can shop: what can be read of the plan at once. */
const DAYS = 14

type Props = { onClose: () => void; onAdded: () => void; onSignedOut: () => void }

/** Picks days of the meal plan, shows what their meals need, and adds it to the groceries. */
export default function AddPlannedDays({ onClose, onAdded, onSignedOut }: Props) {
  const [store] = useGroceries()
  const [planned, setPlanned] = useState<PlannedDay[] | null>(null)
  const [days, setDays] = useState<string[]>([])
  const [loaded, setLoaded] = useState<{ days: string; needs: PlanNeeds } | null>(null)
  const [picked, setPicked] = useState<Picked>({})
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const chosen = days.join()
  // What is shown is what is added: never for other days.
  const needs = loaded?.days === chosen ? loaded.needs : null

  useEffect(() => {
    let active = true
    fetchPlan(today(), addDays(today(), DAYS - 1))
      .then((all) => {
        if (!active) return
        const withMeals = all.filter(({ meals }) => meals.length > 0)
        setPlanned(withMeals)
        setDays(withMeals.map(({ day }) => day).filter((day) => day < addDays(today(), 7)))
      })
      .catch((failure: unknown) => {
        if (!active) return
        if (failure instanceof SignedOutError) onSignedOut()
        else setError(`Couldn't load the plan: ${failure instanceof Error ? failure.message : String(failure)}`)
      })
    return () => {
      active = false
    }
  }, [onSignedOut])

  useEffect(() => {
    if (chosen === '') return
    let active = true
    fetchPlanNeeds(chosen.split(','))
      .then((found) => {
        if (!active) return
        setLoaded({ days: chosen, needs: found })
        setError(null)
      })
      .catch((failure: unknown) => {
        if (!active) return
        if (failure instanceof SignedOutError) onSignedOut()
        else setError(failure instanceof Error ? failure.message : String(failure))
      })
    return () => {
      active = false
    }
  }, [chosen, onSignedOut])

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    if (!needs || needs.meals.length === 0 || busy) return
    setBusy(true)
    setError(null)
    try {
      await store.change(async () => ({ items: await addPlannedDays(days, toPicks(needs.needs, picked)) }))
      onAdded()
    } catch (failure) {
      if (failure instanceof SignedOutError) return onSignedOut()
      setBusy(false)
      setError(failure instanceof Error ? failure.message : String(failure))
    }
  }

  const names = (meals: { day: string; title: string }[]) =>
    meals.map(({ day, title }) => `${title} (${writeShortDay(day)})`).join(', ')

  return (
    <Dialog title="Add planned meals" busy={busy} onClose={onClose}>
      <form noValidate onSubmit={(event) => void handleSubmit(event)}>
        {planned?.length === 0 && (
          <p>
            Nothing is planned for the next two weeks. <Link to="/plan">Go to the meal plan</Link>
          </p>
        )}
        {planned && planned.length > 0 && (
          <fieldset className="needs">
            <legend>Days to shop for</legend>
            {planned.map(({ day, meals }) => (
              <label key={day} className="check">
                <input
                  type="checkbox"
                  checked={days.includes(day)}
                  onChange={(event) =>
                    setDays(event.target.checked ? [...days, day].sort() : days.filter((each) => each !== day))
                  }
                />
                <span>
                  <strong>{nearName(day) ?? writeDay(day)}</strong>
                  <span className="hint"> {meals.map((meal) => meal.title).join(', ')}</span>
                </span>
              </label>
            ))}
          </fieldset>
        )}
        {needs && days.length > 0 && (
          <>
            {needs.already_added.length > 0 && (
              <p className="hint">
                Added before: {names(needs.already_added)}. If one changed since, correct the groceries yourself.
              </p>
            )}
            {needs.unknown.length > 0 && (
              <p className="needs-unknown">
                CEPI doesn't know what these need, so add it yourself: {names(needs.unknown)}.
              </p>
            )}
            {needs.meals.length === 0 && <p>There is nothing to add for these days.</p>}
            <NeedsPicker needs={needs.needs} picked={picked} onChange={setPicked} showMeals />
          </>
        )}
        {error && <p role="alert">{error}</p>}
        <div className="dialog-actions">
          <button type="button" disabled={busy} onClick={onClose}>
            Cancel
          </button>
          <button
            type="submit"
            className="primary"
            disabled={busy || days.length === 0 || !needs || needs.meals.length === 0}
          >
            Add to groceries
          </button>
        </div>
      </form>
    </Dialog>
  )
}
