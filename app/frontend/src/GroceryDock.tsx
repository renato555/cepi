import { useEffect } from 'react'
import { Link } from 'react-router'
import { SECTIONS, type Grocery } from './api'
import { nearName, writeDay } from './days'
import { useGroceries } from './groceries-store'
import { writeAmounts } from './line'
import { SECTION_NAMES } from './section-names'
import type { Needed } from './week-needs'

/** "3 are on this list, 2 at home, 1 isn't here yet." */
function whereTheyAre(names: string[], items: Grocery[]): string {
  const toBuy = names.filter((name) => items.some((item) => item.name === name && item.to_buy)).length
  const home = names.filter((name) => items.some((item) => item.name === name && !item.to_buy)).length
  const missing = names.length - toBuy - home
  return [
    toBuy > 0 && `${toBuy} on this list`,
    home > 0 && `${home} at home`,
    missing > 0 && `${missing} not added yet`,
  ]
    .filter(Boolean)
    .join(', ')
}

type Props = { day: string; needed: Needed }

/** Next to the plan on a wide screen: what is to buy, with what the chosen day needs lit up. */
export default function GroceryDock({ day, needed }: Props) {
  const [store, { items }] = useGroceries()
  useEffect(() => void store.sync(), [store])
  if (items === null) return null

  const names = [...needed].filter(([, days]) => days.includes(day)).map(([name]) => name)
  // What was just bought stays in sight, so that a tick can be taken back.
  const shown = items.filter((item) => item.to_buy || item.bought !== null)
  const toBuy = items.filter((item) => item.to_buy).length
  const lit = shown.some((item) => names.includes(item.name))

  return (
    <aside className="dock" aria-labelledby="dock-heading">
      <div className="section-head">
        <h2 id="dock-heading">{toBuy === 0 ? 'Nothing to buy' : `${toBuy} to buy`}</h2>
        <Link to="/groceries">Open</Link>
      </div>
      <p className="dock-day" role="status">
        <strong>{nearName(day) ?? writeDay(day).split(' ')[0].replace(',', '')}</strong>{' '}
        {names.length === 0
          ? 'needs nothing that CEPI knows of.'
          : `needs ${names.length} ${names.length === 1 ? 'thing' : 'things'}: ${whereTheyAre(names, items)}.`}
      </p>
      {shown.length === 0 && <p className="hint">Add what your planned meals need on the groceries page.</p>}
      <div className={lit ? 'dock-list lit' : 'dock-list'}>
        {SECTIONS.map((section) => {
          const here = shown.filter((item) => item.section === section)
          if (here.length === 0) return null
          return (
            <section key={section} aria-label={SECTION_NAMES[section]}>
              <h3>{SECTION_NAMES[section]}</h3>
              <ul>
                {here.map((item) => {
                  const amounts = item.bought ?? item.amounts
                  return (
                    <li key={item.id} className={names.includes(item.name) ? 'needed' : undefined}>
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
            </section>
          )
        })}
      </div>
    </aside>
  )
}
