import { useState, type FormEvent } from 'react'
import {
  fetchRecipe,
  generatePhoto,
  SignedOutError,
  type RecipeDetail as Recipe,
} from './api'
import PhotoOffer from './PhotoOffer'
import { describeProblem } from './problems'
import { useTexts } from './texts'

type Props = {
  recipe: Recipe
  /** The recipe as it is on the server now. */
  onChange: (recipe: Recipe) => void
  onSignedOut: () => void
}

/**
 * Under the photo's place, as long as the recipe has none: **Generate photo** with a wish, or how the
 * generation stands. The page checks for the finished photo.
 */
export default function GeneratePhoto({ recipe, onChange, onSignedOut }: Props) {
  const t = useTexts()
  const [wish, setWish] = useState('')
  const [busy, setBusy] = useState(false)
  const [refusal, setRefusal] = useState<unknown>(null)
  const generation = recipe.image_url ? null : recipe.photo_generation

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setRefusal(null)
    try {
      onChange(await generatePhoto(recipe.id, wish))
    } catch (error) {
      if (error instanceof SignedOutError) return onSignedOut()
      setRefusal(error)
      // It may have a photo by now, or be getting one; if this fails too, the message is enough.
      await fetchRecipe(recipe.address).then(onChange, () => {})
    } finally {
      setBusy(false)
    }
  }

  // Always there, so that screen readers announce what appears in it.
  const making = generation?.state === 'running'
  const status = (
    <p className="making-photo" role="status">
      {making && t.photo.making}
    </p>
  )
  if (!generation || making) return <div className="generate-photo">{status}</div>

  // Without any left, the text below already says so.
  const failed = generation.problem && t.photoProblems[generation.problem]
  const refused = refusal === null ? null : describeProblem(t, refusal, t.problems.recipeGone)
  const problem = generation.left > 0 ? (refused ?? failed) : null
  return (
    <div className="generate-photo">
      {status}
      {problem && (
        <p className="problem" role="alert">
          {problem}
        </p>
      )}
      <form onSubmit={handleSubmit}>
        <PhotoOffer generation={generation} wish={wish} onWish={setWish}>
          <button type="submit" disabled={busy}>
            {generation.state === 'failed' ? t.photo.tryAgain : t.photo.generate}
          </button>
        </PhotoOffer>
      </form>
    </div>
  )
}
