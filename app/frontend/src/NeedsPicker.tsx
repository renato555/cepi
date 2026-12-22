import type { Need } from './api'
import { writeAmounts } from './line'
import { isPicked, keyOf, type Picked } from './needs'

type Props = {
  needs: Need[]
  picked: Picked
  onChange: (picked: Picked) => void
  /** Whether to say which meals need an item. */
  showMeals?: boolean
}

/** What meals or a recipe need, to select what goes on the list. What is at home or optional isn't at first. */
export default function NeedsPicker({ needs, picked, onChange, showMeals }: Props) {
  const groups = [
    { title: 'To buy', hint: null, needs: needs.filter((need) => !need.in_stock && !need.optional) },
    {
      title: 'At home',
      hint: 'In stock in the pantry, which doesn’t know how much. Select what isn’t enough.',
      needs: needs.filter((need) => need.in_stock),
    },
    { title: 'Optional', hint: null, needs: needs.filter((need) => need.optional && !need.in_stock) },
  ]
  return groups.map(
    (group) =>
      group.needs.length > 0 && (
        <fieldset key={group.title} className="needs">
          <legend>{group.title}</legend>
          {group.hint && <p className="hint">{group.hint}</p>}
          {group.needs.map((need) => (
            <label key={keyOf(need)} className="check">
              <input
                type="checkbox"
                checked={isPicked(need, picked)}
                onChange={(event) => onChange({ ...picked, [keyOf(need)]: event.target.checked })}
              />
              <span>
                <strong>{need.name}</strong>
                {need.amounts.length > 0 && ` · ${writeAmounts(need.amounts)}`}
                {need.in_stock && need.optional && ' (optional)'}
                {showMeals && <span className="hint"> for {need.meals.join(', ')}</span>}
              </span>
            </label>
          ))}
        </fieldset>
      ),
  )
}

