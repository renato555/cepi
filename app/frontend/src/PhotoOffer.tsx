import { useId, type ReactNode } from 'react'
import { MAX_WISH, type PhotoGeneration } from './api'
import { useTexts } from './texts'

type Props = {
  generation: PhotoGeneration
  wish: string
  onWish: (wish: string) => void
  /** The button that starts it. */
  children: ReactNode
}

/** The wish and the button for generating a photo, or when there are new ones if none are left. */
export default function PhotoOffer({ generation, wish, onWish, children }: Props) {
  const { photo, optional } = useTexts()
  const id = useId()
  if (generation.left === 0) {
    return <p className="hint">{photo.noneLeft(generation.per_month, generation.new_on)}</p>
  }
  return (
    <>
      <div className="field">
        <label htmlFor={id}>
          {photo.wish} <span className="hint">{optional}</span>
        </label>
        <input
          id={id}
          value={wish}
          maxLength={MAX_WISH}
          placeholder={photo.wishExample}
          autoComplete="off"
          onChange={(event) => onWish(event.target.value)}
        />
      </div>
      <div className="generate-row">
        {children}
        <span className="hint">{photo.left(generation.left, generation.per_month)}</span>
      </div>
    </>
  )
}
