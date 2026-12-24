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
import { LANGUAGE_NAMES, LANGUAGES, type Language } from './language'
import { writeLine, UNITS } from './line'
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
import { describeProblem } from './problems'
import RecipePhoto from './RecipePhoto'
import { shrinkPhoto } from './shrink-photo'
import { useTexts } from './texts'
import { useTitle } from './use-title'

const PHOTO_TYPES = 'image/jpeg,image/png,image/webp'
const MAX_PHOTO_MB = 20

type Load =
  | { kind: 'loading' }
  | { kind: 'not-found' }
  | { kind: 'error'; error: unknown }
  | { kind: 'loaded'; recipe: RecipeDetail }

/** `/recipes/:address/edit` */
export function EditRecipe({ onSignedOut }: { onSignedOut: () => void }) {
  const t = useTexts()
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
        else setLoad({ kind: 'error', error })
      })
    return () => {
      active = false
    }
  }, [address, onSignedOut])

  if (load.kind === 'loaded') return <RecipeForm key={load.recipe.id} recipe={load.recipe} />
  return (
    <main className="page">
      <BackLink to="/recipes" from="gallery">
        {t.back}
      </BackLink>
      {load.kind === 'loading' && <p className="status">{t.loadingRecipe}</p>}
      {load.kind === 'error' && <p role="alert">{t.couldntLoadRecipe(describeProblem(t, load.error))}</p>}
      {load.kind === 'not-found' && (
        <section className="empty">
          <h2>{t.recipeNotFound}</h2>
          <p>{t.form.notYours}</p>
        </section>
      )}
    </main>
  )
}

/** The photo as it is on the server, or what saving will do to it. `url` is what to show. */
type Photo = { kind: 'saved'; url: string | null } | { kind: 'new'; url: string; file: File } | { kind: 'removed'; url: null }

type Failure = { message: string; signedOut?: boolean }

function RecipeForm({ recipe }: { recipe: RecipeDetail }) {
  const t = useTexts()
  const texts = t.form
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
  }, [])
  useTitle(texts.title)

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
    // Like the nutrition: when the user left them alone, ones that the AI assistant saved in the meantime stay.
    const meals = String(content.meals) === String(saved.meals) ? undefined : content.meals
    try {
      setSavedNutrition((await updateRecipe(recipe.id, { ...content, meals, ...nutritionChange })).nutrition)
    } catch (error) {
      if (error instanceof InvalidFormError) {
        const found = placeProblems(form, error.problems, t)
        return fail({ message: found.form ?? texts.notSavedYet }, found)
      }
      if (error instanceof SignedOutError) {
        return fail({ message: texts.notSavedSignedOut, signedOut: true })
      }
      if (error instanceof NotFoundError) {
        return fail({ message: texts.notSavedGone })
      }
      return fail({ message: texts.notSaved(describeProblem(t, error)) })
    }
    setSavedContent(JSON.stringify(content))

    try {
      if (photo.kind === 'new') await setPhoto(recipe.id, await shrinkPhoto(photo.file))
      if (photo.kind === 'removed') await removePhoto(recipe.id)
    } catch (error) {
      const why = describeProblem(t, error)
      // Under the photo it says what is wrong with it.
      if (error instanceof RefusedError) return fail({ message: texts.photoNotSaved('') }, { photo: why })
      return fail({ message: texts.photoNotSaved(why), signedOut: error instanceof SignedOutError })
    }

    if (generate) {
      try {
        await generatePhoto(recipe.id, wish)
      } catch (error) {
        const message = texts.photoNotStarted(describeProblem(t, error))
        return fail({ message, signedOut: error instanceof SignedOutError })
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
    if (file.size > MAX_PHOTO_MB * 1024 * 1024) {
      setProblems((p) => ({ ...p, photo: t.refusals.photo_too_large({ max_mb: MAX_PHOTO_MB }) }))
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
        {t.cancel}
      </BackLink>
      <h1>{texts.title}</h1>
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
          {textField('title', texts.name, false)}
          <Field id="description" label={texts.description} optional problem={problems.description}>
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
          <Field id="language" label={texts.language} problem={problems.language}>
            <select
              {...field('language')}
              value={form.language}
              onChange={(event) => {
                const language = event.target.value as Language
                change((f) => ({ ...f, language }), 'language')
              }}
            >
              {LANGUAGES.map((each) => (
                <option key={each} value={each}>
                  {LANGUAGE_NAMES[each]}
                </option>
              ))}
            </select>
          </Field>
          <div className="number-fields">
            {textField('servings', texts.servings, true)}
            {textField('prep', texts.prep, true)}
            {textField('cook', texts.cook, true)}
          </div>
          <fieldset className="meal-choices">
            <legend>
              {texts.goodFor} <span className="hint">{t.optional}</span>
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
                {t.meals[meal]}
              </label>
            ))}
          </fieldset>

          <section className="photo-field" aria-labelledby="photo-heading">
            <h2 id="photo-heading">
              {texts.photo} <span className="hint">{t.optional}</span>
            </h2>
            <RecipePhoto url={photo.url} className="form-photo" loading="eager" />
            <div className="row-actions">
              <label className="file-button">
                {photo.url ? texts.replacePhoto : texts.addPhoto}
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
                  {texts.removePhoto}
                </button>
              )}
            </div>
            <ProblemText id="photo" problem={problems.photo} />
            {!photo.url && recipe.photo_generation && (
              <div className="form-generate">
                {recipe.photo_generation.state === 'running' ? (
                  <p className="hint">{texts.photoBeingMade}</p>
                ) : (
                  <PhotoOffer generation={recipe.photo_generation} wish={wish} onWish={setWish}>
                    <button type="button" onClick={() => void save({ generate: true })}>
                      {texts.saveAndGenerate}
                    </button>
                  </PhotoOffer>
                )}
              </div>
            )}
          </section>

          <section aria-labelledby="ingredients-heading">
            <h2 id="ingredients-heading">{t.recipe.ingredients}</h2>
            {form.sections.map((section, at) => (
              <SectionFields
                key={section.key}
                section={section}
                language={form.language}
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
              {texts.addGroup}
            </button>
          </section>

          <section aria-labelledby="nutrition-heading">
            <h2 id="nutrition-heading">
              {texts.nutrition} <span className="hint">{t.optional}</span>
            </h2>
            <p className="hint nutrition-hint">{texts.nutritionHint}</p>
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
                <p>{t.recipe.outdated}</p>
                <label className="check">
                  <input
                    type="checkbox"
                    checked={form.nutritionConfirmed}
                    onChange={(event) => {
                      const { checked } = event.target
                      change((f) => ({ ...f, nutritionConfirmed: checked }))
                    }}
                  />
                  {texts.stillRight}
                </label>
              </div>
            )}
          </section>

          <TextRows
            title={t.recipe.steps}
            kind="step"
            rows={form.steps}
            problems={problems}
            listProblem={problems.instructions}
            field={field}
            focusNext={(id) => (focusNext.current = id)}
            onChange={(update, id) => change((f) => ({ ...f, steps: update(f.steps) }), id)}
          />
          <TextRows
            title={t.recipe.notes}
            kind="note"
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
                  {texts.signInAgain((text) => (
                    <a href={SIGN_IN_URL} target="_blank" rel="noreferrer">
                      {text}
                    </a>
                  ))}
                </>
              )}
            </div>
          )}
          <button type="submit" className="button" disabled={saving}>
            {saving ? t.saving : t.save}
          </button>
        </div>
      </form>
      {leaving && <LeaveQuestion {...leaving} />}
    </main>
  )
}

const moveButtonId = (row: { key: number }, direction: Direction) => `move-${row.key}-${direction === 1 ? 'down' : 'up'}`
const addLineId = (section: Section) => `add-line-${section.key}`

type FieldProps = (id: string) => { id: string; 'aria-invalid'?: boolean; 'aria-describedby'?: string }

type MoveButtonsProps = {
  row: { key: number }
  /** What it moves, for the buttons' names: "ingredient 2", in the app's language. */
  what: string
  first: boolean
  last: boolean
  onMove: (direction: Direction) => void
}

function MoveButtons({ row, what, first, last, onMove }: MoveButtonsProps) {
  const { form } = useTexts()
  return (
    <>
      <button
        type="button"
        className="icon-button"
        id={moveButtonId(row, -1)}
        aria-label={form.moveUp(what)}
        disabled={first}
        onClick={() => onMove(-1)}
      >
        <Icon name="up" />
      </button>
      <button
        type="button"
        className="icon-button"
        id={moveButtonId(row, 1)}
        aria-label={form.moveDown(what)}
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
  /** The recipe's. */
  language: Language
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

function SectionFields({ section, language, numbers, first, last, problems, knownItems, field, ...on }: SectionProps) {
  const { form } = useTexts()
  const { heading, lines } = section
  const headingId = fieldId.heading(section)
  return (
    <div
      className={heading === null ? 'form-section' : 'form-section form-group'}
      role="group"
      aria-label={heading === null ? form.noGroup : form.group(heading.trim())}
    >
      {heading !== null && (
        <div className="group-heading">
          <Field id={headingId} label={form.groupHeading} problem={problems[headingId]}>
            <input
              {...field(headingId)}
              autoComplete="off"
              placeholder={form.groupExample}
              value={heading}
              onChange={(event) => on.onHeading(event.target.value)}
            />
          </Field>
          <div className="row-actions">
            <MoveButtons row={section} what={form.groupNamed(heading.trim())} first={first} last={last} onMove={on.onMove} />
            <button type="button" onClick={on.onRemoveHeading}>
              {form.removeHeading}
            </button>
          </div>
        </div>
      )}
      {lines.map((row, i) => (
        <LineFields
          key={row.key}
          row={row}
          language={language}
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
        {form.addIngredient}
      </button>
    </div>
  )
}

/** The line as the cook will read it, once its fields say enough. */
function previewOf(row: LineRow, language: Language): string | null {
  const line = toLine(row)
  if (!line?.item || (line.amount === undefined) !== (line.unit === undefined)) return null
  return writeLine(line, 1, language)
}

type LineProps = {
  row: LineRow
  /** The recipe's. */
  language: Language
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

function LineFields(props: LineProps) {
  const { row, language, number, first, last, problems, knownItems, field, onChange, onMove, onRemove } = props
  const t = useTexts()
  const { form } = t
  const ids = {
    amount: fieldId.line(row, 'amount'),
    unit: fieldId.line(row, 'unit'),
    item: fieldId.line(row, 'item'),
    note: fieldId.line(row, 'note'),
  }
  const preview = previewOf(row, language)
  return (
    <div className="line-row" role="group" aria-label={form.ingredientLabel(number)}>
      <Field id={ids.amount} label={t.amount} problem={problems[ids.amount]}>
        <input
          {...field(ids.amount)}
          autoComplete="off"
          value={row.amount}
          onChange={(event) => onChange({ amount: event.target.value }, 'amount')}
        />
      </Field>
      <Field id={ids.unit} label={t.unitLabel} problem={problems[ids.unit]}>
        <select
          {...field(ids.unit)}
          value={row.unit}
          onChange={(event) => onChange({ unit: event.target.value }, 'unit')}
        >
          <option value="">–</option>
          {UNITS.map((unit) => (
            <option key={unit} value={unit}>
              {t.unit(unit, 1)}
            </option>
          ))}
        </select>
      </Field>
      <Field id={ids.item} label={form.item} problem={problems[ids.item]}>
        <Combobox
          {...field(ids.item)}
          autoCapitalize="none"
          suggestions={knownItems}
          value={row.item}
          onChange={(item) => onChange({ item }, 'item')}
        />
      </Field>
      <Field id={ids.note} label={form.extra} problem={problems[ids.note]}>
        <input
          {...field(ids.note)}
          autoComplete="off"
          autoCapitalize="none"
          placeholder={form.extraExample}
          value={row.note}
          onChange={(event) => onChange({ note: event.target.value }, 'note')}
        />
      </Field>
      <div className="line-end">
        <div className="line-preview">{preview && <p lang={language}>{preview}</p>}</div>
        <div className="row-actions">
          <label className="check">
            <input
              type="checkbox"
              checked={row.optional}
              onChange={(event) => onChange({ optional: event.target.checked })}
            />
            {form.isOptional}
          </label>
          <MoveButtons row={row} what={form.ingredient(number)} first={first} last={last} onMove={onMove} />
          <button type="button" className="icon-button" aria-label={form.removeIt(form.ingredient(number))} onClick={onRemove}>
            <Icon name="close" />
          </button>
        </div>
      </div>
    </div>
  )
}

type TextRowsProps = {
  title: string
  /** Also in the elements' ids. */
  kind: 'step' | 'note'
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
function TextRows({ title, kind, optional, rows, problems, listProblem, field, focusNext, onChange }: TextRowsProps) {
  const t = useTexts()
  const { form } = t
  const { label, one, add } = form[kind]
  const addId = `add-${kind}`
  return (
    <section aria-labelledby={`${kind}s-heading`}>
      <h2 id={`${kind}s-heading`}>
        {title} {optional && <span className="hint">{t.optional}</span>}
      </h2>
      {rows.map((row, i) => {
        const id = fieldId.text(row)
        return (
          <div className="text-row" key={row.key}>
            <Field id={id} label={label(i + 1)} problem={problems[id]}>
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
                what={one(i + 1)}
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
                aria-label={form.removeIt(one(i + 1))}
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
      <ProblemText id={`${kind}s`} problem={listProblem} />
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
        {add}
      </button>
    </section>
  )
}
