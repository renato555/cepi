import { useCallback, useEffect, useState, type ReactNode } from 'react'
import { useNavigate, useParams } from 'react-router'
import {
  copyRecipe,
  deleteRecipe,
  fetchRecipe,
  NotFoundError,
  recipePage,
  SignedOutError,
  type IngredientGroup,
  type IngredientLine,
  type MealLabel,
  type RecipeDetail as Recipe,
  type RecipeInFull,
} from './api'
import AddToGroceries from './AddToGroceries'
import AddToPlan from './AddToPlan'
import AteThis from './AteThis'
import BackLink from './BackLink'
import { useCameFrom } from './came-from'
import ConfirmDialog from './ConfirmDialog'
import { writeLine } from './line'
import Icon from './Icon'
import GeneratePhoto from './GeneratePhoto'
import { LABEL_NAMES } from './meal-labels'
import Menu from './Menu'
import NutritionFacts from './NutritionFacts'
import RecipePhoto from './RecipePhoto'
import SaveCopy from './SaveCopy'
import ShareDialog from './ShareDialog'
import { recipeTint, useAppTint, useTint } from './tint'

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

/** `/recipes/:address`: one recipe. Its owner can change, share and delete it; the household can save a copy. */
export default function RecipeDetail({ onSignedOut }: Props) {
  const { address = '' } = useParams()
  // Keyed by address, so another recipe's page never shows the previous one while it loads.
  const [load, setLoad] = useState<{ address: string; load: Load } | null>(null)
  const current: Load = load?.address === address ? load.load : { kind: 'loading' }
  const cameFrom = useCameFrom()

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
        <BackLink to={cameFrom === 'home' ? '/' : '/recipes'} from={cameFrom === 'home' ? 'home' : 'gallery'}>
          Back
        </BackLink>
      )}
      {current.kind === 'loading' && <p className="status">Loading the recipe…</p>}
      {current.kind === 'error' && <p role="alert">Couldn't load this recipe: {current.message}</p>}
      {current.kind === 'not-found' && (
        <section className="empty">
          <h2>Recipe not found</h2>
          <p>There is no recipe at this address, or you can't read it.</p>
        </section>
      )}
      {current.kind === 'loaded' && (
        <RecipeView
          recipe={current.recipe}
          ownerLine={current.recipe.mine ? null : `From ${current.recipe.owner_name}`}
          mine={current.recipe.mine}
          meals={current.recipe.meals}
          making={making}
          underPhoto={
            current.recipe.mine && (
              <GeneratePhoto recipe={current.recipe} onChange={showRecipe} onSignedOut={onSignedOut} />
            )
          }
        >
          <AddToPlan recipe={current.recipe} onSignedOut={onSignedOut} />
          <AddToGroceries recipe={current.recipe} onSignedOut={onSignedOut} />
          <AteThis key={current.recipe.id} recipe={current.recipe} onSignedOut={onSignedOut} />
          {current.recipe.mine ? (
            <OwnerActions recipe={current.recipe} onSignedOut={onSignedOut} />
          ) : (
            <SaveCopy save={() => copyRecipe(current.recipe.id)} onSignedOut={onSignedOut} />
          )}
        </RecipeView>
      )}
    </main>
  )
}

function OwnerActions({ recipe, onSignedOut }: { recipe: Recipe } & Props) {
  const [open, setOpen] = useState<'share' | 'delete' | null>(null)
  return (
    <>
      <Menu
        label="More for this recipe"
        items={[
          { label: 'Edit', icon: 'edit', to: `${recipePage(recipe.address)}/edit`, state: { from: 'recipe' } },
          { label: 'Share', icon: 'share', onSelect: () => setOpen('share') },
          { label: 'Delete', icon: 'trash', danger: true, onSelect: () => setOpen('delete') },
        ]}
      />
      {open === 'share' && <ShareDialog recipe={recipe} onClose={() => setOpen(null)} onSignedOut={onSignedOut} />}
      {open === 'delete' && <DeleteRecipe recipe={recipe} onClose={() => setOpen(null)} onSignedOut={onSignedOut} />}
    </>
  )
}

type RecipeViewProps = {
  recipe: RecipeInFull
  /** Whose it is, when it is someone else's and CEPI has their name. */
  ownerLine: string | null
  /** Whether the reader can change it. */
  mine?: boolean
  /** The meals it suits; a public page doesn't say. */
  meals?: MealLabel[]
  /** Whether its photo is being made; only its owner gets to know. */
  making?: boolean
  /** Only for its owner. */
  underPhoto?: ReactNode
  /** What the user can do with it. */
  children: ReactNode
}

/** The recipe as the cook reads it. */
export function RecipeView({
  recipe,
  ownerLine,
  mine = false,
  meals = [],
  making,
  underPhoto,
  children,
}: RecipeViewProps) {
  const notes = recipe.notes ?? []
  // How many the user cooks for; starts at the recipe's own number and isn't saved.
  const [servings, setServings] = useState(recipe.servings)
  useAppTint(useTint(recipe.image_url, recipeTint(recipe.title)))
  return (
    <article className="recipe-detail">
      <header className="detail-panel tinted">
        <h1>{recipe.title}</h1>
        {ownerLine && <p className="detail-owner">{ownerLine}</p>}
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
          {meals.length > 0 && (
            <div>
              <dt>Good for</dt>
              <dd>{meals.map((meal) => LABEL_NAMES[meal]).join(', ')}</dd>
            </div>
          )}
        </dl>
        <RecipePhoto url={recipe.image_url} className="detail-photo" loading="eager" making={making} />
      </header>

      <div className="detail-body">
        <div className="detail-actions">{children}</div>
        {underPhoto}
        {recipe.description && <p className="detail-description">{recipe.description}</p>}
        <NutritionFacts nutrition={recipe.nutrition} mine={mine} />
        <section className="detail-ingredients" aria-labelledby="ingredients-heading">
          <div className="section-head">
            <h2 id="ingredients-heading">Ingredients</h2>
            <ServingsPicker value={servings} original={recipe.servings} onChange={setServings} />
          </div>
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
      </div>
    </article>
  )
}

/** There is no undo, so it always asks. */
function DeleteRecipe({ recipe, onClose, onSignedOut }: { recipe: Recipe; onClose: () => void } & Props) {
  const navigate = useNavigate()
  const cameFrom = useCameFrom()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function handleDelete() {
    setBusy(true)
    setError(null)
    try {
      await deleteRecipe(recipe.id)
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
    if (cameFrom === 'gallery') navigate(-1)
    else navigate('/recipes', { replace: true })
  }

  return (
    <ConfirmDialog
      title={`Delete “${recipe.title}”?`}
      confirm="Delete"
      cancel="Cancel"
      busy={busy}
      onConfirm={() => void handleDelete()}
      onCancel={onClose}
    >
      <p>The recipe and its photo will be gone for good, also for everyone else who can read it.</p>
      {error && <p role="alert">That didn't work: {error}</p>}
    </ConfirmDialog>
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
        <Icon name="minus" />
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
        <Icon name="plus" />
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
