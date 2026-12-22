import { useState } from 'react'
import { Link } from 'react-router'
import type { RecipeDetail } from './api'
import { nearName, today, writeDay } from './days'
import Icon from './Icon'
import MealDialog from './MealDialog'

type Props = { recipe: RecipeDetail; onSignedOut: () => void }

/** On a recipe's page: puts it in the household's meal plan. */
export default function AddToPlan({ recipe, onSignedOut }: Props) {
  const [open, setOpen] = useState(false)
  const [planned, setPlanned] = useState<string | null>(null)
  return (
    <>
      <button
        type="button"
        className="primary"
        onClick={() => {
          setPlanned(null)
          setOpen(true)
        }}
      >
        <Icon name="plan" />
        Add to plan
      </button>
      {open && (
        <MealDialog
          day={today()}
          recipe={recipe}
          onClose={() => setOpen(false)}
          onSaved={(day) => {
            setOpen(false)
            setPlanned(day)
          }}
          onSignedOut={onSignedOut}
        />
      )}
      <p className="logged" role="status">
        {planned && (
          <>
            Planned for {nearName(planned)?.toLowerCase() ?? writeDay(planned)}.{' '}
            <Link to={`/plan/${planned}`}>See the plan</Link>
          </>
        )}
      </p>
    </>
  )
}
