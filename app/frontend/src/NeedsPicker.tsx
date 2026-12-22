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

/** What meals or a recipe need, to select what is to buy. What is at home or optional isn't at first. */
export default function NeedsPicker({ needs, picked, onChange, showMeals }: Props) {
  const groups = [
    { title: 'To buy', hint: null, needs: needs.filter((need) => !need.at_home && !need.optional) },
    {
      title: 'At home',
      hint: 'CEPI doesn’t know how much there is. Select what isn’t enough.',
      needs: needs.filter((need) => need.at_home),
    },
    { title: 'Optional', hint: null, needs: needs.filter((need) => need.optional && !need.at_home) },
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
                {need.at_home && need.optional && ' (optional)'}
                {showMeals && <span className="hint"> for {need.meals.join(', ')}</span>}
              </span>
            </label>
          ))}
        </fieldset>
      ),
  )
}

