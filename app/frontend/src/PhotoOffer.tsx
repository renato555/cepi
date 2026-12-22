import { useId, type ReactNode } from 'react'
import { MAX_WISH, type PhotoGeneration } from './api'

type Props = {
  generation: PhotoGeneration
  wish: string
  onWish: (wish: string) => void
  /** The button that starts it. */
  children: ReactNode
}

/** "2027-01-01" → "1 January". */
function readDay(day: string): string {
  return new Date(`${day}T00:00:00`).toLocaleDateString('en-GB', { day: 'numeric', month: 'long' })
}

/** The wish and the button for generating a photo, or when there are new ones if none are left. */
export default function PhotoOffer({ generation, wish, onWish, children }: Props) {
  const id = useId()
  if (generation.left === 0) {
    return (
      <p className="hint">
        This month's {generation.per_month} generated photos are used up. There are new ones from{' '}
        {readDay(generation.new_on)}. You can still add a photo of your own.
      </p>
    )
  }
  return (
    <>
      <div className="field">
        <label htmlFor={id}>
          A wish for the photo <span className="hint">(optional)</span>
        </label>
        <input
          id={id}
          value={wish}
          maxLength={MAX_WISH}
          placeholder="in a blue bowl, seen from above"
          autoComplete="off"
          onChange={(event) => onWish(event.target.value)}
        />
      </div>
      <div className="generate-row">
        {children}
        <span className="hint">
          {generation.left} of {generation.per_month} left this month
        </span>
      </div>
    </>
  )
}
