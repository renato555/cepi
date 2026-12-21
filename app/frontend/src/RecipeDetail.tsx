import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import {
  deleteRecipe,
  fetchRecipe,
  NotFoundError,
  SignedOutError,
  type IngredientGroup,
  type IngredientLine,
  type RecipeDetail as Recipe,
} from './api'
import BackLink from './BackLink'
import { useCameFrom, type CameFrom } from './came-from'
import ConfirmDialog from './ConfirmDialog'
import { writeLine } from './line'
import RecipePhoto from './RecipePhoto'

const MAX_SERVINGS = 100

type Load =
  | { kind: 'loading' }
  | { kind: 'not-found' }
  | { kind: 'error'; message: string }
  | { kind: 'loaded'; recipe: Recipe }

type Props = {
  /** Called when the API says the session has ended. */
  onSignedOut: () => void
}

/** `/recipes/:slug`: one recipe, with **Edit** and **Delete**. */
export default function RecipeDetail({ onSignedOut }: Props) {
  const { slug = '' } = useParams()
  // Keyed by slug, so another recipe's page never shows the previous one while it loads.
  const [load, setLoad] = useState<{ slug: string; load: Load } | null>(null)
  const current: Load = load?.slug === slug ? load.load : { kind: 'loading' }

  useEffect(() => {
    let active = true
    window.scrollTo(0, 0)
    fetchRecipe(slug)
      .then((recipe) => active && setLoad({ slug, load: { kind: 'loaded', recipe } }))
      .catch((error: unknown) => {
        if (!active) return
        if (error instanceof SignedOutError) onSignedOut()
        else if (error instanceof NotFoundError) setLoad({ slug, load: { kind: 'not-found' } })
        else setLoad({ slug, load: { kind: 'error', message: String(error) } })
      })
    return () => {
      active = false
    }
  }, [slug, onSignedOut])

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
      {/* Opened from a card, Back keeps the gallery's scroll position. */}
      <BackLink to="/" from="gallery">
        Back
      </BackLink>
      {current.kind === 'loading' && <p className="status">Loading the recipe…</p>}
      {current.kind === 'error' && <p role="alert">Couldn't load this recipe: {current.message}</p>}
      {current.kind === 'not-found' && (
        <section className="empty">
          <h2>Recipe not found</h2>
          <p>There is no recipe at this address among yours.</p>
        </section>
      )}
      {current.kind === 'loaded' && <RecipeView recipe={current.recipe} onSignedOut={onSignedOut} />}
    </main>
  )
}

function RecipeView({ recipe, onSignedOut }: { recipe: Recipe } & Props) {
  const notes = recipe.notes ?? []
  // How many the user cooks for; starts at the recipe's own number and isn't saved.
  const [servings, setServings] = useState(recipe.servings)
  return (
    <article className="recipe-detail">
      <header className="detail-header">
        <RecipePhoto url={recipe.image_url} className="detail-photo" loading="eager" />
        <div className="detail-intro">
          <h1>{recipe.title}</h1>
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
          <div className="detail-actions">
            <Link
              className="button-quiet"
              to={`/recipes/${encodeURIComponent(recipe.slug)}/edit`}
              state={{ from: 'recipe' } satisfies CameFrom}
            >
              Edit
            </Link>
            <DeleteRecipe recipe={recipe} onSignedOut={onSignedOut} />
          </div>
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

/** The **Delete** button and its question. Deleting is for good, so it always asks. */
function DeleteRecipe({ recipe, onSignedOut }: { recipe: Recipe } & Props) {
  const navigate = useNavigate()
  const cameFrom = useCameFrom()
  const [asking, setAsking] = useState(false)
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
    // Don't leave the deleted recipe's page behind in the history.
    if (cameFrom === 'gallery') navigate(-1)
    else navigate('/', { replace: true })
  }

  return (
    <>
      <button type="button" onClick={() => setAsking(true)}>
        Delete
      </button>
      {asking && (
        <ConfirmDialog
          title={`Delete “${recipe.title}”?`}
          confirm="Delete"
          cancel="Cancel"
          busy={busy}
          onConfirm={handleDelete}
          onCancel={() => {
            setAsking(false)
            setError(null)
          }}
        >
          <p>The recipe and its photo will be gone for good.</p>
          {error && <p role="alert">Couldn't delete it: {error}</p>}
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
