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
import BackLink from './BackLink'
import { useCameFrom } from './came-from'
import ConfirmDialog from './ConfirmDialog'
import type { Language } from './language'
import { lineParts } from './line'
import Icon from './Icon'
import GeneratePhoto from './GeneratePhoto'
import Menu from './Menu'
import NutritionFacts from './NutritionFacts'
import { describeProblem } from './problems'
import RecipePhoto from './RecipePhoto'
import SaveCopy from './SaveCopy'
import ShareDialog from './ShareDialog'
import { useTexts } from './texts'
import { recipeTint, useAppTint, useTint } from './tint'
import { useTitle } from './use-title'

const MAX_SERVINGS = 100
/** How often the page looks whether a photo that is being made is there. */
const PHOTO_CHECK_MS = 2500

type Load =
  | { kind: 'loading' }
  | { kind: 'not-found' }
  | { kind: 'error'; error: unknown }
  | { kind: 'loaded'; recipe: Recipe }

type Props = {
  /** Called when the API says the session has ended. */
  onSignedOut: () => void
}

/** `/recipes/:address`: one recipe. Its owner can change, share and delete it; the household can save a copy. */
export default function RecipeDetail({ onSignedOut }: Props) {
  const t = useTexts()
  const { address = '' } = useParams()
  // Keyed by address, so another recipe's page never shows the previous one while it loads.
  const [load, setLoad] = useState<{ address: string; load: Load } | null>(null)
  const current: Load = load?.address === address ? load.load : { kind: 'loading' }

  useEffect(() => {
    let active = true
    window.scrollTo(0, 0)
    fetchRecipe(address)
      .then((recipe) => active && setLoad({ address, load: { kind: 'loaded', recipe } }))
      .catch((error: unknown) => {
        if (!active) return
        if (error instanceof SignedOutError) onSignedOut()
        else if (error instanceof NotFoundError) setLoad({ address, load: { kind: 'not-found' } })
        else setLoad({ address, load: { kind: 'error', error } })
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

  useTitle(current.kind === 'loaded' ? current.recipe.title : null)

  return (
    <main className="page">
      {/* Opened from a card, Back keeps the list's scroll position. */}
      <BackLink to="/recipes" from="gallery">
        {t.back}
      </BackLink>
      {current.kind === 'loading' && <p className="status">{t.loadingRecipe}</p>}
      {current.kind === 'error' && <p role="alert">{t.couldntLoadRecipe(describeProblem(t, current.error))}</p>}
      {current.kind === 'not-found' && (
        <section className="empty">
          <h2>{t.recipeNotFound}</h2>
          <p>{t.recipe.notFound}</p>
        </section>
      )}
      {current.kind === 'loaded' && (
        <RecipeView
          recipe={current.recipe}
          ownerLine={current.recipe.mine ? null : t.recipe.from(current.recipe.owner_name)}
          mine={current.recipe.mine}
          meals={current.recipe.meals}
          making={making}
          underPhoto={
            current.recipe.mine && (
              <GeneratePhoto recipe={current.recipe} onChange={showRecipe} onSignedOut={onSignedOut} />
            )
          }
        >
          <AddToGroceries recipe={current.recipe} onSignedOut={onSignedOut} />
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
  const t = useTexts()
  const [open, setOpen] = useState<'share' | 'delete' | null>(null)
  return (
    <>
      <Menu
        label={t.recipe.more}
        items={[
          { label: t.edit, icon: 'edit', to: `${recipePage(recipe.address)}/edit`, state: { from: 'recipe' } },
          { label: t.recipe.share, icon: 'share', onSelect: () => setOpen('share') },
          { label: t.recipe.delete, icon: 'trash', danger: true, onSelect: () => setOpen('delete') },
        ]}
      />
      {open === 'share' && <ShareDialog recipe={recipe} onClose={() => setOpen(null)} onSignedOut={onSignedOut} />}
      {open === 'delete' && <DeleteRecipe recipe={recipe} onClose={() => setOpen(null)} onSignedOut={onSignedOut} />}
    </>
  )
}

type RecipeViewProps = {
  recipe: Omit<RecipeInFull, 'owner_name'>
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
  const t = useTexts()
  const notes = recipe.notes ?? []
  // How many the user cooks for; starts at the recipe's own number and isn't saved.
  const [servings, setServings] = useState(recipe.servings)
  useAppTint(useTint(recipe.image_url, recipeTint(recipe.title)))
  return (
    <article className="recipe-detail">
      <header className="detail-panel tinted">
        <h1 lang={recipe.language}>{recipe.title}</h1>
        {ownerLine && <p className="detail-owner">{ownerLine}</p>}
        <dl className="detail-facts">
          <div>
            <dt>
              <Icon name="people" />
              {t.recipe.servings}
            </dt>
            <dd>{recipe.servings}</dd>
          </div>
          <div>
            <dt>
              <Icon name="knife" />
              {t.recipe.prep}
            </dt>
            <dd>{t.minutes(recipe.prep_minutes)}</dd>
          </div>
          <div>
            <dt>
              <Icon name="pot" />
              {t.recipe.cook}
            </dt>
            <dd>{t.minutes(recipe.cook_minutes)}</dd>
          </div>
          {meals.length > 0 && (
            <div>
              <dt>
                <Icon name="sun" />
                {t.recipe.goodFor}
              </dt>
              <dd>{meals.map((meal) => t.meals[meal]).join(', ')}</dd>
            </div>
          )}
        </dl>
        <RecipePhoto url={recipe.image_url} className="detail-photo" loading="eager" making={making} />
      </header>

      <div className="detail-body">
        <div className="detail-actions">{children}</div>
        {underPhoto}
        {recipe.description && (
          <p className="detail-description" lang={recipe.language}>
            {recipe.description}
          </p>
        )}
        <NutritionFacts nutrition={recipe.nutrition} mine={mine} />
        <section className="detail-ingredients" aria-labelledby="ingredients-heading">
          <div className="section-head">
            <h2 id="ingredients-heading">{t.recipe.ingredients}</h2>
            <ServingsPicker value={servings} original={recipe.servings} onChange={setServings} />
          </div>
          <Ingredients items={recipe.ingredients} factor={servings / recipe.servings} language={recipe.language} />
        </section>
        <section className="detail-steps" aria-labelledby="steps-heading">
          <h2 id="steps-heading">{t.recipe.steps}</h2>
          <ol className="steps" lang={recipe.language}>
            {recipe.instructions.map((step, index) => (
              <li key={index}>{step}</li>
            ))}
          </ol>
        </section>
        {notes.length > 0 && (
          <section className="detail-notes" aria-labelledby="notes-heading">
            <h2 id="notes-heading">{t.recipe.notes}</h2>
            <ul lang={recipe.language}>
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
  const t = useTexts()
  const navigate = useNavigate()
  const cameFrom = useCameFrom()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>(null)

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
        setError(failure)
        return
      }
    }
    // Don't leave the page of a recipe that is gone behind in the history.
    if (cameFrom === 'gallery') navigate(-1)
    else navigate('/recipes', { replace: true })
  }

  return (
    <ConfirmDialog
      title={t.recipe.deleteTitle(recipe.title)}
      confirm={t.recipe.delete}
      cancel={t.cancel}
      busy={busy}
      onConfirm={() => void handleDelete()}
      onCancel={onClose}
    >
      <p>{t.recipe.deleteText}</p>
      {error !== null && <p role="alert">{t.recipe.deleteFailed(describeProblem(t, error))}</p>}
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
  const t = useTexts()
  return (
    <div className="servings-picker" role="group" aria-label={t.recipe.servings}>
      <button type="button" aria-label={t.recipe.fewerServings} disabled={value <= 1} onClick={() => onChange(value - 1)}>
        <Icon name="minus" />
      </button>
      <output>{t.recipe.servingCount(value)}</output>
      <button
        type="button"
        aria-label={t.recipe.moreServings}
        disabled={value >= MAX_SERVINGS}
        onClick={() => onChange(value + 1)}
      >
        <Icon name="plus" />
      </button>
      {value !== original && (
        <button type="button" className="servings-reset" onClick={() => onChange(original)}>
          {t.recipe.resetTo(original)}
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
  /** The recipe's. */
  language: Language
}

function Ingredients({ items, factor, language }: IngredientsProps) {
  return toBlocks(items).map((block, index) => (
    <div className="ingredient-block" key={index} lang={language}>
      {block.group !== null && <h3>{block.group}</h3>}
      <ul className="ingredients">
        {block.items.map((item, i) => (
          <li key={i}>
            {lineParts(item, factor, language).map(({ text, amount }, part) =>
              amount ? (
                <strong key={part} className="line-amount">
                  {text}
                </strong>
              ) : (
                text
              ),
            )}
          </li>
        ))}
      </ul>
    </div>
  ))
}
