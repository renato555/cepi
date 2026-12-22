import Field from './Field'
import Icon from './Icon'
import { formatAmount } from './line'
import { MAX_SERVINGS_EATEN, readServings } from './nutrition'

type Props = { id: string; value: string; problem?: string; onChange: (value: string) => void }

/** How many servings were eaten: typed ("1.5", "1½"), or half a serving more or less. */
export default function ServingsField({ id, value, problem, onChange }: Props) {
  const servings = readServings(value)
  const step = (by: number) => onChange(formatAmount((servings ?? 1) + by, undefined))
  return (
    <Field id={id} label="Servings" problem={problem}>
      <div className="servings-field">
        <button
          type="button"
          aria-label="Half a serving less"
          disabled={servings === null || servings <= 0.5}
          onClick={() => step(-0.5)}
        >
          <Icon name="minus" />
        </button>
        <input
          id={id}
          inputMode="decimal"
          autoComplete="off"
          aria-invalid={problem ? true : undefined}
          aria-describedby={problem ? `${id}-problem` : undefined}
          value={value}
          onChange={(event) => onChange(event.target.value)}
        />
        <button
          type="button"
          aria-label="Half a serving more"
          disabled={servings === null || servings > MAX_SERVINGS_EATEN - 0.5}
          onClick={() => step(0.5)}
        >
          <Icon name="plus" />
        </button>
      </div>
    </Field>
  )
}
