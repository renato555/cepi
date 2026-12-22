import { useCallback, useEffect, useState, type ReactNode } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import {
  copyRecipe,
  deleteRecipe,
  fetchRecipe,
  NotFoundError,
  recipePage,
  removeFromMyList,
  SignedOutError,
  type IngredientGroup,
  type IngredientLine,
  type RecipeDetail as Recipe,
  type RecipeInFull,
} from './api'
import AddToList from './AddToList'
import AddToPlan from './AddToPlan'
import AteThis from './AteThis'
import BackLink from './BackLink'
import { useCameFrom, type CameFrom } from './came-from'
import ConfirmDialog from './ConfirmDialog'
import { writeLine } from './line'
import GeneratePhoto from './GeneratePhoto'
import NutritionFacts from './NutritionFacts'
import RecipePhoto from './RecipePhoto'
import SaveCopy from './SaveCopy'
import ShareDialog from './ShareDialog'

const MAX_SERVINGS = 100
/** How often the page looks whether a photo that is being made is there. */
const PHOTO_CHECK_MS = 2500

type Load =
  | { kind: 'loading' }
  | { kind: 'not-found' }
  | { kind: 'error'; message: string }
  | { kind: 'loaded'; recipe: Recipe }

type Props = {
  /** Called when the API says the session has ended. */
  onSignedOut: () => void
}

/** `/recipes/:address`: one recipe. Its owner can change, share and delete it; others can save a copy. */
export default function RecipeDetail({ onSignedOut }: Props) {
  const { address = '' } = useParams()
  // Keyed by address, so another recipe's page never shows the previous one while it loads.
  const [load, setLoad] = useState<{ address: string; load: Load } | null>(null)
  const current: Load = load?.address === address ? load.load : { kind: 'loading' }
  const cameFrom = useCameFrom()
  const inShared = current.kind === 'loaded' ? !current.recipe.in_household : cameFrom === 'shared'

  useEffect(() => {
    let active = true
    window.scrollTo(0, 0)
    fetchRecipe(address)
      .then((recipe) => active && setLoad({ address, load: { kind: 'loaded', recipe } }))
      .catch((error: unknown) => {
        if (!active) return
        if (error instanceof SignedOutError) onSignedOut()
        else if (error instanceof NotFoundError) setLoad({ address, load: { kind: 'not-found' } })
        else setLoad({ address, load: { kind: 'error', message: String(error) } })
      })
    return () => {
      active = false
    }
  }, [address, onSignedOut])

  const showRecipe = useCallback(
    (recipe: Recipe) => setLoad({ address, load: { kind: 'loaded', recipe } }),
    [address],
  )

  const making =
    current.kind === 'loaded' &&
    !current.recipe.image_url &&
    current.recipe.photo_generation?.state === 'running'
  useEffect(() => {
    if (!making) return
    let timer: ReturnType<typeof setTimeout>
    let active = true
    const check = async () => {
      try {
        const recipe = await fetchRecipe(address)
        if (active) showRecipe(recipe)
      } catch (error) {
        if (active && error instanceof SignedOutError) return onSignedOut()
        if (active && error instanceof NotFoundError) return setLoad({ address, load: { kind: 'not-found' } })
        // Anything else may be over by the next time.
      }
      if (active) timer = setTimeout(check, PHOTO_CHECK_MS)
    }
    timer = setTimeout(check, PHOTO_CHECK_MS)
    return () => {
      active = false
      clearTimeout(timer)
    }
  }, [making, address, showRecipe, onSignedOut])

  const title = current.kind === 'loaded' ? current.recipe.title : null
  useEffect(() => {
    if (title === null) return
    document.title = `${title} · CEPI`
    return () => {
      document.title = 'CEPI'
    }
  }, [title])

  return (
    <main className="page">
      {/* Opened from a card, Back keeps the list's scroll position. */}
      {cameFrom === 'plan' ? (
        <BackLink to="/plan" from="plan">
          Back
        </BackLink>
      ) : (
        <BackLink to={inShared ? '/shared-with-you' : '/'} from={inShared ? 'shared' : 'gallery'}>
          Back
        </BackLink>
      )}
      {current.kind === 'loading' && <p className="status">Loading the recipe…</p>}
      {current.kind === 'error' && <p role="alert">Couldn't load this recipe: {current.message}</p>}
      {current.kind === 'not-found' && (
        <section className="empty">
          <h2>Recipe not found</h2>
          <p>There is no recipe at this address, or it isn't shared with you.</p>
        </section>
      )}
      {current.kind === 'loaded' && (
        <RecipeView
          recipe={current.recipe}
          ownerLine={ownerLine(current.recipe)}
          mine={current.recipe.mine}
          making={making}
          underPhoto={
            current.recipe.mine && (
              <GeneratePhoto recipe={current.recipe} onChange={showRecipe} onSignedOut={onSignedOut} />
            )
          }
        >
          <AteThis key={current.recipe.id} recipe={current.recipe} onSignedOut={onSignedOut} />
          {/* Others have to save a copy first, so that everyone in the household can open it. */}
          {current.recipe.in_household && <AddToPlan recipe={current.recipe} onSignedOut={onSignedOut} />}
          <AddToList recipe={current.recipe} onSignedOut={onSignedOut} />
          {current.recipe.mine ? (
            <OwnerActions recipe={current.recipe} onSignedOut={onSignedOut} />
          ) : (
            <ReaderActions recipe={current.recipe} onSignedOut={onSignedOut} />
          )}
        </RecipeView>
      )}
    </main>
  )
}

/** Says whose recipe it is when it isn't the user's own. */
function ownerLine(recipe: Recipe): string | null {
  if (recipe.mine || !recipe.owner_name) return null
  return `${recipe.in_household ? 'From' : 'Shared by'} ${recipe.owner_name}`
}

function OwnerActions({ recipe, onSignedOut }: { recipe: Recipe } & Props) {
  const [sharing, setSharing] = useState(false)
  return (
    <>
      <Link
        className="button-quiet"
        to={`${recipePage(recipe.address)}/edit`}
        state={{ from: 'recipe' } satisfies CameFrom}
      >
        Edit
      </Link>
      <button type="button" onClick={() => setSharing(true)}>
        Share
      </button>
      <RemoveRecipe
        label="Delete"
        question={`Delete “${recipe.title}”?`}
        remove={() => deleteRecipe(recipe.id)}
        list="gallery"
        onSignedOut={onSignedOut}
      >
        <p>The recipe and its photo will be gone for good, also for everyone else who can read it.</p>
      </RemoveRecipe>
      {sharing && <ShareDialog recipe={recipe} onClose={() => setSharing(false)} onSignedOut={onSignedOut} />}
    </>
  )
}

function ReaderActions({ recipe, onSignedOut }: { recipe: Recipe } & Props) {
  return (
    <>
      <SaveCopy save={() => copyRecipe(recipe.id)} onSignedOut={onSignedOut} />
      {/* What the household has stays in its list. */}
      {!recipe.in_household && (
        <RemoveRecipe
          label="Remove"
          question={`Remove “${recipe.title}” from your list?`}
          remove={() => removeFromMyList(recipe.id)}
          list="shared"
          onSignedOut={onSignedOut}
        >
          <p>You can't open it any more, unless it is shared with you again. A copy you saved stays.</p>
        </RemoveRecipe>
      )}
    </>
  )
}

type RecipeViewProps = {
  recipe: RecipeInFull
  /** Whose it is, when it is someone else's and CEPI has their name. */
  ownerLine: string | null
  /** Whether the reader can change it. */
  mine?: boolean
  /** Whether its photo is being made; only its owner gets to know. */
  making?: boolean
  /** Only for its owner. */
  underPhoto?: ReactNode
  /** What the user can do with it. */
  children: ReactNode
}

/** The recipe as the cook reads it. */
export function RecipeView({ recipe, ownerLine, mine = false, making, underPhoto, children }: RecipeViewProps) {
  const notes = recipe.notes ?? []
  // How many the user cooks for; starts at the recipe's own number and isn't saved.
  const [servings, setServings] = useState(recipe.servings)
  return (
    <article className="recipe-detail">
      <header className="detail-header">
        <div>
          <RecipePhoto url={recipe.image_url} className="detail-photo" loading="eager" making={making} />
          {underPhoto}
        </div>
        <div className="detail-intro">
          <h1>{recipe.title}</h1>
          {ownerLine && <p className="detail-owner">{ownerLine}</p>}
          {recipe.description && <p className="detail-description">{recipe.description}</p>}
          <dl className="detail-facts">
            <div>
              <dt>Servings</dt>
              <dd>{recipe.servings}</dd>
            </div>
            <div>
              <dt>Prep</dt>
              <dd>{recipe.prep_time}</dd>
            </div>
            <div>
              <dt>Cook</dt>
              <dd>{recipe.cook_time}</dd>
            </div>
          </dl>
          <NutritionFacts nutrition={recipe.nutrition} mine={mine} />
          <div className="detail-actions">{children}</div>
        </div>
      </header>

      <div className="detail-body">
        <section className="detail-ingredients" aria-labelledby="ingredients-heading">
          <h2 id="ingredients-heading">Ingredients</h2>
          <ServingsPicker value={servings} original={recipe.servings} onChange={setServings} />
          <Ingredients items={recipe.ingredients} factor={servings / recipe.servings} />
        </section>
        <section className="detail-steps" aria-labelledby="steps-heading">
          <h2 id="steps-heading">Steps</h2>
          <ol className="steps">
            {recipe.instructions.map((step, index) => (
              <li key={index}>{step}</li>
            ))}
          </ol>
        </section>
      </div>

      {notes.length > 0 && (
        <section className="detail-notes" aria-labelledby="notes-heading">
          <h2 id="notes-heading">Notes</h2>
          <ul>
            {notes.map((note, index) => (
              <li key={index}>{note}</li>
            ))}
          </ul>
        </section>
      )}
    </article>
  )
}

type RemoveRecipeProps = Props & {
  label: string
  question: string
  remove: () => Promise<void>
  /** The list the recipe is in, which is where to go afterwards. */
  list: 'gallery' | 'shared'
  children: ReactNode
}

/** A button that takes the recipe away from the user. There is no undo, so it always asks. */
function RemoveRecipe({ label, question, remove, list, onSignedOut, children }: RemoveRecipeProps) {
  const navigate = useNavigate()
  const cameFrom = useCameFrom()
  const [asking, setAsking] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function handleRemove() {
    setBusy(true)
    setError(null)
    try {
      await remove()
    } catch (failure) {
      if (failure instanceof SignedOutError) return onSignedOut()
      // Not found: it is gone already, e.g. deleted in another tab.
      if (!(failure instanceof NotFoundError)) {
        setBusy(false)
        setError(failure instanceof Error ? failure.message : String(failure))
        return
      }
    }
    // Don't leave the page of a recipe that is gone behind in the history.
    if (cameFrom === list) navigate(-1)
    else navigate(list === 'shared' ? '/shared-with-you' : '/', { replace: true })
  }

  return (
    <>
      <button type="button" onClick={() => setAsking(true)}>
        {label}
      </button>
      {asking && (
        <ConfirmDialog
          title={question}
          confirm={label}
          cancel="Cancel"
          busy={busy}
          onConfirm={handleRemove}
          onCancel={() => {
            setAsking(false)
            setError(null)
          }}
        >
          {children}
          {error && <p role="alert">That didn't work: {error}</p>}
        </ConfirmDialog>
      )}
    </>
  )
}

type ServingsPickerProps = {
  value: number
  /** The recipe's own servings, which **Reset** goes back to. */
  original: number
  onChange: (servings: number) => void
}

function ServingsPicker({ value, original, onChange }: ServingsPickerProps) {
  return (
    <div className="servings-picker" role="group" aria-label="Servings">
      <button type="button" aria-label="Fewer servings" disabled={value <= 1} onClick={() => onChange(value - 1)}>
        −
      </button>
      <output>
        {value} {value === 1 ? 'serving' : 'servings'}
      </output>
      <button
        type="button"
        aria-label="More servings"
        disabled={value >= MAX_SERVINGS}
        onClick={() => onChange(value + 1)}
      >
        +
      </button>
      {value !== original && (
        <button type="button" className="servings-reset" onClick={() => onChange(original)}>
          Reset to {original}
        </button>
      )}
    </div>
  )
}

type Block = { group: string | null; items: IngredientLine[] }

/** Groups keep their heading; plain lines next to each other share one list without a heading. */
function toBlocks(ingredients: (IngredientLine | IngredientGroup)[]): Block[] {
  const blocks: Block[] = []
  for (const entry of ingredients) {
    if ('group' in entry) {
      blocks.push({ group: entry.group, items: entry.items })
      continue
    }
    const last = blocks.at(-1)
    if (last && last.group === null) last.items.push(entry)
    else blocks.push({ group: null, items: [entry] })
  }
  return blocks
}

type IngredientsProps = {
  items: (IngredientLine | IngredientGroup)[]
  /** Wanted servings over the recipe's own. */
  factor: number
}

function Ingredients({ items, factor }: IngredientsProps) {
  return toBlocks(items).map((block, index) => (
    <div className="ingredient-block" key={index}>
      {block.group !== null && <h3>{block.group}</h3>}
      <ul className="ingredients">
        {block.items.map((item, i) => (
          <li key={i}>{writeLine(item, factor)}</li>
        ))}
      </ul>
    </div>
  ))
}
