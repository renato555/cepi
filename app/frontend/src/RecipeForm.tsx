import { useEffect, useRef, useState, type KeyboardEvent } from 'react'
import { useNavigate, useParams } from 'react-router'
import {
  fetchIngredientItems,
  fetchRecipe,
  generatePhoto,
  InvalidFormError,
  MEAL_LABELS,
  NotFoundError,
  recipePage,
  RefusedError,
  removePhoto,
  setPhoto,
  SIGN_IN_URL,
  SignedOutError,
  updateRecipe,
  type RecipeContent,
  type RecipeDetail,
} from './api'
import BackLink from './BackLink'
import { useCameFrom } from './came-from'
import Combobox from './Combobox'
import Field, { ProblemText } from './Field'
import Icon from './Icon'
import { useLeaveWarning } from './leave-warning'
import LeaveQuestion from './LeaveQuestion'
import { writeLine, UNITS } from './line'
import { LABEL_NAMES } from './meal-labels'
import NutritionFields from './NutritionFields'
import {
  fieldId,
  mayNotMatch,
  move,
  moveLine,
  moveSection,
  newLine,
  newSection,
  newText,
  placeProblems,
  removeHeading,
  toContent,
  toForm,
  toLine,
  toNutritionChange,
  withoutProblem,
  type Direction,
  type Form,
  type LineRow,
  type Problems,
  type Section,
  type TextRow,
} from './recipe-form'
import PhotoOffer from './PhotoOffer'
import RecipePhoto from './RecipePhoto'
import { shrinkPhoto } from './shrink-photo'

const PHOTO_TYPES = 'image/jpeg,image/png,image/webp'
const MAX_PHOTO_BYTES = 20 * 1024 * 1024

type Load =
  | { kind: 'loading' }
  | { kind: 'not-found' }
  | { kind: 'error'; message: string }
  | { kind: 'loaded'; recipe: RecipeDetail }

/** `/recipes/:address/edit` */
export function EditRecipe({ onSignedOut }: { onSignedOut: () => void }) {
  const { address = '' } = useParams()
  const [load, setLoad] = useState<Load>({ kind: 'loading' })

  useEffect(() => {
    let active = true
    fetchRecipe(address)
      .then((recipe) => active && setLoad(recipe.mine ? { kind: 'loaded', recipe } : { kind: 'not-found' }))
      .catch((error: unknown) => {
        if (!active) return
        if (error instanceof SignedOutError) onSignedOut()
        else if (error instanceof NotFoundError) setLoad({ kind: 'not-found' })
        else setLoad({ kind: 'error', message: String(error) })
      })
    return () => {
      active = false
    }
  }, [address, onSignedOut])

  if (load.kind === 'loaded') return <RecipeForm key={load.recipe.id} recipe={load.recipe} />
  return (
    <main className="page">
      <BackLink to="/recipes" from="gallery">
        Back
      </BackLink>
      {load.kind === 'loading' && <p className="status">Loading the recipe…</p>}
      {load.kind === 'error' && <p role="alert">Couldn't load this recipe: {load.message}</p>}
      {load.kind === 'not-found' && (
        <section className="empty">
          <h2>Recipe not found</h2>
          <p>There is no recipe at this address among yours.</p>
        </section>
      )}
    </main>
  )
}

/** The photo as it is on the server, or what saving will do to it. `url` is what to show. */
type Photo = { kind: 'saved'; url: string | null } | { kind: 'new'; url: string; file: File } | { kind: 'removed'; url: null }

type Failure = { message: string; signedOut?: boolean }

function RecipeForm({ recipe }: { recipe: RecipeDetail }) {
  const navigate = useNavigate()
  const cameFrom = useCameFrom()
  const [form, setForm] = useState<Form>(() => toForm(recipe))
  const [photo, setPhotoState] = useState<Photo>({ kind: 'saved', url: recipe.image_url })
  const [wish, setWish] = useState('')
  // What the form said when the recipe was last saved, to notice changes.
  const [savedContent, setSavedContent] = useState(() => JSON.stringify(toContent(form)))

  const [savedNutrition, setSavedNutrition] = useState(recipe.nutrition)

  const [saving, setSaving] = useState(false)
  const [problems, setProblems] = useState<Problems>({})
  const [failure, setFailure] = useState<Failure | null>(null)
  const [failures, setFailures] = useState(0)

  const [knownItems, setKnownItems] = useState<string[]>([])
  const element = useRef<HTMLFormElement>(null)
  const focusNext = useRef<string | null>(null)

  const saved = JSON.parse(savedContent) as RecipeContent
  const nutritionChange = toNutritionChange(form, saved, savedNutrition)
  const unconfirmed = mayNotMatch(form, saved, savedNutrition)
  const dirty =
    photo.kind !== 'saved' ||
    JSON.stringify(toContent(form)) !== savedContent ||
    Object.keys(nutritionChange).length > 0
  const { leaving, allowLeaving } = useLeaveWarning(dirty)

  useEffect(() => {
    window.scrollTo(0, 0)
    document.title = 'Edit recipe · CEPI'
    return () => {
      document.title = 'CEPI'
    }
  }, [])

  useEffect(() => {
    // Only suggestions: without them the form works the same.
    fetchIngredientItems().then(setKnownItems, () => {})
  }, [])

  // The preview of a chosen file is held in memory until it is let go.
  const preview = photo.kind === 'new' ? photo.url : null
  useEffect(() => {
    if (preview) return () => URL.revokeObjectURL(preview)
  }, [preview])

  // After a failed save, go to the first problem.
  useEffect(() => {
    if (!failures) return
    const field = element.current?.querySelector<HTMLElement>('[aria-invalid="true"]')
    if (field) field.focus()
    else element.current?.querySelector('.problem')?.scrollIntoView({ block: 'center' })
  }, [failures])

  // After adding, moving or removing a row, keep the keyboard where the user was working.
  useEffect(() => {
    if (!focusNext.current) return
    const target = document.getElementById(focusNext.current)
    focusNext.current = null
    if (target instanceof HTMLButtonElement && target.disabled) {
      // At the end of the list: the button for the other direction.
      target.parentElement?.querySelector<HTMLButtonElement>('button:not(:disabled)')?.focus()
    } else {
      target?.focus()
    }
  })

  /** Changes the form. `id` is the field that was edited: its problem no longer holds. */
  function change(update: (form: Form) => Form, id?: string) {
    setForm(update)
    if (id && problems[id]) setProblems((all) => withoutProblem(all, id))
  }
  const changeSections = (update: (sections: Section[]) => Section[], id?: string) =>
    change((f) => ({ ...f, sections: update(f.sections) }), id)

  /** Saves the form and leaves it; `generate` also starts a photo, which the recipe's page then shows. */
  async function save({ generate = false } = {}) {
    if (saving) return
    setSaving(true)
    setProblems({})
    setFailure(null)

    const fail = (why: Failure, found: Problems = {}) => {
      setProblems(found)
      setFailure(why)
      setFailures((n) => n + 1)
      setSaving(false)
    }

    const content = toContent(form)
    // Like the nutrition: when the user left them alone, ones that Claude saved in the meantime stay.
    const meals = String(content.meals) === String(saved.meals) ? undefined : content.meals
    try {
      setSavedNutrition((await updateRecipe(recipe.id, { ...content, meals, ...nutritionChange })).nutrition)
    } catch (error) {
      if (error instanceof InvalidFormError) {
        const found = placeProblems(form, error.problems)
        return fail({ message: found.form ?? 'Not saved yet: some fields need another look.' }, found)
      }
      if (error instanceof SignedOutError) {
        return fail({ message: 'Not saved: you have been signed out. Nothing you typed is lost.', signedOut: true })
      }
      if (error instanceof NotFoundError) {
        return fail({ message: 'Not saved: this recipe no longer exists. It may have been deleted in another tab.' })
      }
      return fail({ message: `Not saved. ${messageOf(error)}` })
    }
    setSavedContent(JSON.stringify(content))

    try {
      if (photo.kind === 'new') await setPhoto(recipe.id, await shrinkPhoto(photo.file))
      if (photo.kind === 'removed') await removePhoto(recipe.id)
    } catch (error) {
      const message = "The recipe is saved, but the change to its photo isn't."
      if (error instanceof SignedOutError) return fail({ message: `${message} You have been signed out.`, signedOut: true })
      if (error instanceof RefusedError) return fail({ message }, { photo: error.message })
      return fail({ message: `${message} ${messageOf(error)}` })
    }

    if (generate) {
      try {
        await generatePhoto(recipe.id, wish)
      } catch (error) {
        const message = "The recipe is saved, but making a photo hasn't started."
        if (error instanceof SignedOutError) return fail({ message: `${message} You have been signed out.`, signedOut: true })
        return fail({ message: `${message} ${messageOf(error)}` })
      }
    }

    allowLeaving()
    if (cameFrom === 'recipe') navigate(-1)
    else navigate(recipePage(recipe.address), { replace: true })
  }

  /** What every input needs to show its problem. */
  const field = (id: string) => ({
    id,
    'aria-invalid': problems[id] ? true : undefined,
    'aria-describedby': problems[id] ? `${id}-problem` : undefined,
  })

  function textField(name: 'title' | 'servings' | 'prep' | 'cook', label: string, numeric: boolean) {
    return (
      <Field id={name} label={label} problem={problems[name]}>
        <input
          {...field(name)}
          inputMode={numeric ? 'numeric' : undefined}
          autoComplete="off"
          required
          value={form[name]}
          onChange={(event) => {
            const { value } = event.target
            change((f) => ({ ...f, [name]: value }), name)
          }}
        />
      </Field>
    )
  }

  function choosePhoto(file: File | undefined) {
    if (!file) return
    if (file.size > MAX_PHOTO_BYTES) {
      setProblems((p) => ({ ...p, photo: 'The photo is larger than 20 MB.' }))
      return
    }
    setProblems((all) => withoutProblem(all, 'photo'))
    setPhotoState({ kind: 'new', url: URL.createObjectURL(file), file })
  }

  function clearPhoto() {
    setProblems((all) => withoutProblem(all, 'photo'))
    setPhotoState(recipe.image_url ? { kind: 'removed', url: null } : { kind: 'saved', url: null })
    focusNext.current = 'photo'
  }

  function handleKeyDown(event: KeyboardEvent) {
    // Enter in a one-line field would save a half-written recipe; phones have it as "Go".
    if (event.key === 'Enter' && event.target instanceof HTMLInputElement && event.target.type !== 'file') {
      event.preventDefault()
    }
  }

  const lines = form.sections.flatMap((section) => section.lines)

  return (
    <main className="page form-page">
      <BackLink to={recipePage(recipe.address)} from="recipe">
        Cancel
      </BackLink>
      <h1>Edit recipe</h1>
      <form
        ref={element}
        className="recipe-form"
        noValidate
        onKeyDown={handleKeyDown}
        onSubmit={(event) => {
          event.preventDefault()
          void save()
        }}
      >
        <fieldset className="form-body" disabled={saving}>
          {textField('title', 'Title', false)}
          <Field id="description" label="Description" optional problem={problems.description}>
            <textarea
              {...field('description')}
              rows={2}
              value={form.description}
              onChange={(event) => {
                const { value } = event.target
                change((f) => ({ ...f, description: value }), 'description')
              }}
            />
          </Field>
          <div className="number-fields">
            {textField('servings', 'Servings', true)}
            {textField('prep', 'Prep time (minutes)', true)}
            {textField('cook', 'Cook time (minutes)', true)}
          </div>
          <fieldset className="meal-choices">
            <legend>
              Good for <span className="hint">(optional)</span>
            </legend>
            {MEAL_LABELS.map((meal) => (
              <label key={meal} className="check">
                <input
                  type="checkbox"
                  checked={form.meals.includes(meal)}
                  onChange={(event) => {
                    const { checked } = event.target
                    change((f) => ({
                      ...f,
                      meals: MEAL_LABELS.filter((each) => (each === meal ? checked : f.meals.includes(each))),
                    }))
                  }}
                />
                {LABEL_NAMES[meal]}
              </label>
            ))}
          </fieldset>

          <section className="photo-field" aria-labelledby="photo-heading">
            <h2 id="photo-heading">
              Photo <span className="hint">(optional)</span>
            </h2>
            <RecipePhoto url={photo.url} className="form-photo" loading="eager" />
            <div className="row-actions">
              <label className="file-button">
                {photo.url ? 'Replace photo' : 'Add photo'}
                <input
                  {...field('photo')}
                  className="visually-hidden"
                  type="file"
                  accept={PHOTO_TYPES}
                  onChange={(event) => {
                    choosePhoto(event.target.files?.[0])
                    event.target.value = '' // so that choosing the same file again counts
                  }}
                />
              </label>
              {photo.url && (
                <button type="button" onClick={clearPhoto}>
                  Remove photo
                </button>
              )}
            </div>
            <ProblemText id="photo" problem={problems.photo} />
            {!photo.url && recipe.photo_generation && (
              <div className="form-generate">
                {recipe.photo_generation.state === 'running' ? (
                  <p className="hint">A photo is being made. It will be on the recipe's page.</p>
                ) : (
                  <PhotoOffer generation={recipe.photo_generation} wish={wish} onWish={setWish}>
                    <button type="button" onClick={() => void save({ generate: true })}>
                      Save and generate photo
                    </button>
                  </PhotoOffer>
                )}
              </div>
            )}
          </section>

          <section aria-labelledby="ingredients-heading">
            <h2 id="ingredients-heading">Ingredients</h2>
            {form.sections.map((section, at) => (
              <SectionFields
                key={section.key}
                section={section}
                numbers={section.lines.map((row) => lines.indexOf(row) + 1)}
                first={at === 0}
                last={at === form.sections.length - 1}
                problems={problems}
                knownItems={knownItems}
                field={field}
                onHeading={(value) =>
                  changeSections(
                    (all) => all.map((s) => (s.key === section.key ? { ...s, heading: value } : s)),
                    fieldId.heading(section),
                  )
                }
                onMove={(direction) => {
                  changeSections((all) => moveSection(all, section.key, direction))
                  focusNext.current = moveButtonId(section, direction)
                }}
                onRemoveHeading={() => {
                  changeSections((all) => removeHeading(all, section.key))
                  focusNext.current = 'add-group'
                }}
                onAddLine={() => {
                  const row = newLine()
                  changeSections((all) =>
                    all.map((s) => (s.key === section.key ? { ...s, lines: [...s.lines, row] } : s)),
                  )
                  focusNext.current = fieldId.line(row, 'amount')
                }}
                onLine={(row, values, name) =>
                  changeSections(
                    (all) =>
                      all.map((s) => ({
                        ...s,
                        lines: s.lines.map((r) => (r.key === row.key ? { ...r, ...values } : r)),
                      })),
                    name && fieldId.line(row, name),
                  )
                }
                onMoveLine={(row, direction) => {
                  changeSections((all) => moveLine(all, row.key, direction))
                  focusNext.current = moveButtonId(row, direction)
                }}
                onRemoveLine={(row) => {
                  changeSections((all) =>
                    all.map((s) => ({ ...s, lines: s.lines.filter((r) => r.key !== row.key) })),
                  )
                  focusNext.current = addLineId(section)
                }}
              />
            ))}
            <ProblemText id="ingredients" problem={problems.ingredients} />
            <button
              type="button"
              id="add-group"
              onClick={() => {
                const section = newSection('', [newLine()])
                changeSections((all) => [...all, section])
                focusNext.current = fieldId.heading(section)
              }}
            >
              <Icon name="plus" />
              Add group
            </button>
          </section>

          <section aria-labelledby="nutrition-heading">
            <h2 id="nutrition-heading">
              Nutrition per serving <span className="hint">(optional)</span>
            </h2>
            <p className="hint nutrition-hint">An estimate: all four values, or none.</p>
            <NutritionFields
              id="nutrition"
              values={form.nutrition}
              problems={problems}
              onChange={(nutrient, value) =>
                change((f) => ({ ...f, nutrition: { ...f.nutrition, [nutrient]: value } }), `nutrition-${nutrient}`)
              }
            />
            {unconfirmed && (
              <div className="nutrition-outdated">
                <p>The ingredients or servings changed after this was estimated, so it may no longer match.</p>
                <label className="check">
                  <input
                    type="checkbox"
                    checked={form.nutritionConfirmed}
                    onChange={(event) => {
                      const { checked } = event.target
                      change((f) => ({ ...f, nutritionConfirmed: checked }))
                    }}
                  />
                  These values are still right
                </label>
              </div>
            )}
          </section>

          <TextRows
            title="Steps"
            name="Step"
            rows={form.steps}
            problems={problems}
            listProblem={problems.instructions}
            field={field}
            focusNext={(id) => (focusNext.current = id)}
            onChange={(update, id) => change((f) => ({ ...f, steps: update(f.steps) }), id)}
          />
          <TextRows
            title="Notes"
            name="Note"
            optional
            rows={form.notes}
            problems={problems}
            listProblem={problems.notes}
            field={field}
            focusNext={(id) => (focusNext.current = id)}
            onChange={(update, id) => change((f) => ({ ...f, notes: update(f.notes) }), id)}
          />
        </fieldset>

        <div className="form-footer">
          {failure && (
            <div role="alert" className="notice">
              {failure.message}
              {failure.signedOut && (
                <>
                  {' '}
                  <a href={SIGN_IN_URL} target="_blank" rel="noreferrer">
                    Sign in again in another tab
                  </a>
                  , then come back here and save again.
                </>
              )}
            </div>
          )}
          <button type="submit" className="button" disabled={saving}>
            {saving ? 'Saving…' : 'Save'}
          </button>
        </div>
      </form>
      {leaving && <LeaveQuestion {...leaving} />}
    </main>
  )
}

const messageOf = (error: unknown) => (error instanceof Error ? error.message : String(error))
const moveButtonId = (row: { key: number }, direction: Direction) => `move-${row.key}-${direction === 1 ? 'down' : 'up'}`
const addLineId = (section: Section) => `add-line-${section.key}`

type FieldProps = (id: string) => { id: string; 'aria-invalid'?: boolean; 'aria-describedby'?: string }

type MoveButtonsProps = {
  row: { key: number }
  /** What it moves, for the buttons' names: "ingredient 2". */
  what: string
  first: boolean
  last: boolean
  onMove: (direction: Direction) => void
}

function MoveButtons({ row, what, first, last, onMove }: MoveButtonsProps) {
  return (
    <>
      <button
        type="button"
        className="icon-button"
        id={moveButtonId(row, -1)}
        aria-label={`Move ${what} up`}
        disabled={first}
        onClick={() => onMove(-1)}
      >
        <Icon name="up" />
      </button>
      <button
        type="button"
        className="icon-button"
        id={moveButtonId(row, 1)}
        aria-label={`Move ${what} down`}
        disabled={last}
        onClick={() => onMove(1)}
      >
        <Icon name="down" />
      </button>
    </>
  )
}

type SectionProps = {
  section: Section
  /** The lines' numbers, counted over the whole recipe. */
  numbers: number[]
  first: boolean
  last: boolean
  problems: Problems
  /** To suggest while typing. */
  knownItems: string[]
  field: FieldProps
  onHeading: (value: string) => void
  onMove: (direction: Direction) => void
  onRemoveHeading: () => void
  onAddLine: () => void
  onLine: (row: LineRow, values: Partial<LineRow>, name?: 'amount' | 'unit' | 'item' | 'note') => void
  onMoveLine: (row: LineRow, direction: Direction) => void
  onRemoveLine: (row: LineRow) => void
}

function SectionFields({ section, numbers, first, last, problems, knownItems, field, ...on }: SectionProps) {
  const { heading, lines } = section
  const headingId = fieldId.heading(section)
  const name = heading?.trim() || 'this group'
  return (
    <div
      className={heading === null ? 'form-section' : 'form-section form-group'}
      role="group"
      aria-label={heading === null ? 'Ingredients without a group' : `Group ${heading}`.trim()}
    >
      {heading !== null && (
        <div className="group-heading">
          <Field id={headingId} label="Group heading" problem={problems[headingId]}>
            <input
              {...field(headingId)}
              autoComplete="off"
              placeholder="For the sauce"
              value={heading}
              onChange={(event) => on.onHeading(event.target.value)}
            />
          </Field>
          <div className="row-actions">
            <MoveButtons row={section} what={`group ${name}`} first={first} last={last} onMove={on.onMove} />
            <button type="button" onClick={on.onRemoveHeading}>
              Remove heading
            </button>
          </div>
        </div>
      )}
      {lines.map((row, i) => (
        <LineFields
          key={row.key}
          row={row}
          number={numbers[i]}
          first={first && i === 0}
          last={last && i === lines.length - 1}
          problems={problems}
          knownItems={knownItems}
          field={field}
          onChange={(values, name) => on.onLine(row, values, name)}
          onMove={(direction) => on.onMoveLine(row, direction)}
          onRemove={() => on.onRemoveLine(row)}
        />
      ))}
      <button type="button" id={addLineId(section)} onClick={on.onAddLine}>
        <Icon name="plus" />
        Add ingredient
      </button>
    </div>
  )
}

/** The line as the cook will read it, once its fields say enough. */
function previewOf(row: LineRow): string | null {
  const line = toLine(row)
  if (!line?.item || (line.amount === undefined) !== (line.unit === undefined)) return null
  return writeLine(line)
}

type LineProps = {
  row: LineRow
  number: number
  first: boolean
  last: boolean
  problems: Problems
  /** To suggest while typing. */
  knownItems: string[]
  field: FieldProps
  onChange: (values: Partial<LineRow>, name?: 'amount' | 'unit' | 'item' | 'note') => void
  onMove: (direction: Direction) => void
  onRemove: () => void
}

function LineFields({ row, number, first, last, problems, knownItems, field, onChange, onMove, onRemove }: LineProps) {
  const ids = {
    amount: fieldId.line(row, 'amount'),
    unit: fieldId.line(row, 'unit'),
    item: fieldId.line(row, 'item'),
    note: fieldId.line(row, 'note'),
  }
  const preview = previewOf(row)
  return (
    <div className="line-row" role="group" aria-label={`Ingredient ${number}`}>
      <Field id={ids.amount} label="Amount" problem={problems[ids.amount]}>
        <input
          {...field(ids.amount)}
          autoComplete="off"
          value={row.amount}
          onChange={(event) => onChange({ amount: event.target.value }, 'amount')}
        />
      </Field>
      <Field id={ids.unit} label="Unit" problem={problems[ids.unit]}>
        <select
          {...field(ids.unit)}
          value={row.unit}
          onChange={(event) => onChange({ unit: event.target.value }, 'unit')}
        >
          <option value="">–</option>
          {UNITS.map((unit) => (
            <option key={unit}>{unit}</option>
          ))}
        </select>
      </Field>
      <Field id={ids.item} label="Item" problem={problems[ids.item]}>
        <Combobox
          {...field(ids.item)}
          autoCapitalize="none"
          suggestions={knownItems}
          value={row.item}
          onChange={(item) => onChange({ item }, 'item')}
        />
      </Field>
      <Field id={ids.note} label="Extra text" problem={problems[ids.note]}>
        <input
          {...field(ids.note)}
          autoComplete="off"
          autoCapitalize="none"
          placeholder="large, diced"
          value={row.note}
          onChange={(event) => onChange({ note: event.target.value }, 'note')}
        />
      </Field>
      <div className="line-end">
        <div className="line-preview">{preview && <p>{preview}</p>}</div>
        <div className="row-actions">
          <label className="check">
            <input
              type="checkbox"
              checked={row.optional}
              onChange={(event) => onChange({ optional: event.target.checked })}
            />
            Optional
          </label>
          <MoveButtons row={row} what={`ingredient ${number}`} first={first} last={last} onMove={onMove} />
          <button type="button" className="icon-button" aria-label={`Remove ingredient ${number}`} onClick={onRemove}>
            <Icon name="close" />
          </button>
        </div>
      </div>
    </div>
  )
}

type TextRowsProps = {
  title: string
  /** One row's name: "Step". */
  name: string
  optional?: boolean
  rows: TextRow[]
  problems: Problems
  /** A problem with the list itself. */
  listProblem: string | undefined
  field: FieldProps
  focusNext: (id: string) => void
  onChange: (update: (rows: TextRow[]) => TextRow[], id?: string) => void
}

/** A list of paragraphs: the steps, or the notes. */
function TextRows({ title, name, optional, rows, problems, listProblem, field, focusNext, onChange }: TextRowsProps) {
  const what = name.toLowerCase()
  const addId = `add-${what}`
  return (
    <section aria-labelledby={`${what}s-heading`}>
      <h2 id={`${what}s-heading`}>
        {title} {optional && <span className="hint">(optional)</span>}
      </h2>
      {rows.map((row, i) => {
        const id = fieldId.text(row)
        return (
          <div className="text-row" key={row.key}>
            <Field id={id} label={`${name} ${i + 1}`} problem={problems[id]}>
              <textarea
                {...field(id)}
                rows={2}
                value={row.text}
                onChange={(event) => {
                  const { value } = event.target
                  onChange((all) => all.map((r) => (r.key === row.key ? { ...r, text: value } : r)), id)
                }}
              />
            </Field>
            <div className="row-actions">
              <MoveButtons
                row={row}
                what={`${what} ${i + 1}`}
                first={i === 0}
                last={i === rows.length - 1}
                onMove={(direction) => {
                  onChange((all) => move(all, row.key, direction))
                  focusNext(moveButtonId(row, direction))
                }}
              />
              <button
                type="button"
                className="icon-button"
                aria-label={`Remove ${what} ${i + 1}`}
                onClick={() => {
                  onChange((all) => all.filter((r) => r.key !== row.key))
                  focusNext(addId)
                }}
              >
                <Icon name="close" />
              </button>
            </div>
          </div>
        )
      })}
      <ProblemText id={`${what}s`} problem={listProblem} />
      <button
        type="button"
        id={addId}
        onClick={() => {
          const row = newText()
          onChange((all) => [...all, row])
          focusNext(fieldId.text(row))
        }}
      >
        <Icon name="plus" />
        Add {what}
      </button>
    </section>
  )
}
