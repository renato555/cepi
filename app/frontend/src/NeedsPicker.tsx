import type { Need } from './api'
import { writeAmounts } from './line'
import { isPicked, keyOf, type Picked } from './needs'
import { useTexts } from './texts'

type Props = {
  needs: Need[]
  picked: Picked
  onChange: (picked: Picked) => void
}

/** What a recipe needs, to select what is to buy. What was left out last time or is optional isn't at first. */
export default function NeedsPicker({ needs, picked, onChange }: Props) {
  const { shopFor } = useTexts()
  const groups = [
    {
      key: 'buy',
      title: shopFor.toBuy,
      hint: shopFor.toBuyHint,
      needs: needs.filter((need) => !need.left_out && !need.optional),
    },
    { key: 'had', title: shopFor.had, hint: shopFor.hadHint, needs: needs.filter((need) => need.left_out) },
    { key: 'optional', title: shopFor.optional, hint: null, needs: needs.filter((need) => need.optional) },
  ]
  return groups.map(
    (group) =>
      group.needs.length > 0 && (
        <fieldset key={group.key} className="needs">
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
              </span>
            </label>
          ))}
        </fieldset>
      ),
  )
}

