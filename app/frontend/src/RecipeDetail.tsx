import { useEffect, useState, type MouseEvent } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router'
import {
  fetchRecipe,
  NotFoundError,
  SignedOutError,
  type IngredientGroup,
  type RecipeDetail as Recipe,
} from './api'
import type { FromGallery } from './Gallery'
import RecipePhoto from './RecipePhoto'

type Load =
  | { kind: 'loading' }
  | { kind: 'not-found' }
  | { kind: 'error'; message: string }
  | { kind: 'loaded'; recipe: Recipe }

type Props = {
  /** Called when the API says the session has ended. */
  onSignedOut: () => void
}

/** `/recipes/:slug`: one recipe, read-only. */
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
      <BackLink />
      {current.kind === 'loading' && <p className="status">Loading the recipe…</p>}
      {current.kind === 'error' && <p role="alert">Couldn't load this recipe: {current.message}</p>}
      {current.kind === 'not-found' && (
        <section className="empty">
          <h2>Recipe not found</h2>
          <p>There is no recipe at this address among yours.</p>
        </section>
      )}
      {current.kind === 'loaded' && <RecipeView recipe={current.recipe} />}
    </main>
  )
}

/**
 * **Back** to the gallery. Opened from a card, it goes back in history, so the gallery's scroll
 * position is as it was; opened from a link or a reload, it goes to `/`.
 */
function BackLink() {
  const location = useLocation()
  const navigate = useNavigate()
  const fromGallery = (location.state as Partial<FromGallery> | null)?.fromGallery === true

  function handleClick(event: MouseEvent<HTMLAnchorElement>) {
    // Leave modified clicks (new tab, new window) to the browser.
    if (!fromGallery || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return
    event.preventDefault()
    navigate(-1)
  }

  return (
    <Link className="back-link" to="/" onClick={handleClick}>
      <span aria-hidden="true">← </span>Back
    </Link>
  )
}

function RecipeView({ recipe }: { recipe: Recipe }) {
  const notes = recipe.notes ?? []
  return (
    <article className="recipe-detail">
      <header className="detail-header">
        <RecipePhoto url={recipe.image_url} className="detail-photo" loading="eager" />
        <div className="detail-intro">
          <h1>{recipe.title}</h1>
          <p className="detail-description">{recipe.description}</p>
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
        </div>
      </header>

      <div className="detail-body">
        <section className="detail-ingredients" aria-labelledby="ingredients-heading">
          <h2 id="ingredients-heading">Ingredients</h2>
          <Ingredients items={recipe.ingredients} />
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

type Block = { group: string | null; items: string[] }

/** Groups keep their heading; plain lines next to each other share one list without a heading. */
function toBlocks(ingredients: (string | IngredientGroup)[]): Block[] {
  const blocks: Block[] = []
  for (const entry of ingredients) {
    if (typeof entry !== 'string') {
      blocks.push({ group: entry.group, items: entry.items })
      continue
    }
    const last = blocks.at(-1)
    if (last && last.group === null) last.items.push(entry)
    else blocks.push({ group: null, items: [entry] })
  }
  return blocks
}

function Ingredients({ items }: { items: (string | IngredientGroup)[] }) {
  return toBlocks(items).map((block, index) => (
    <div className="ingredient-block" key={index}>
      {block.group !== null && <h3>{block.group}</h3>}
      <ul className="ingredients">
        {block.items.map((item, i) => (
          <li key={i}>{item}</li>
        ))}
      </ul>
    </div>
  ))
}
