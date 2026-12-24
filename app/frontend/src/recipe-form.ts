// What the recipe form holds while someone types, and how it becomes the recipe the API takes and
// back. The API checks the recipe; here its problems only get matched to the fields they are about.

import type {
  IngredientLine,
  MealLabel,
  NutritionChange,
  Problem,
  RecipeContent,
  RecipeDetail,
  RecipeNutrition,
} from './api'
import type { Language } from './language'
import { formatAmount, parseAmount } from './line'
import { fromTyped, saysTheSame, toTyped, type TypedNutrition } from './nutrition'
import type { Texts } from './texts'

/** Rows keep their key when they move, so React keeps their inputs and problems find them. */
type Keyed = { key: number }
export type LineRow = Keyed & {
  amount: string
  unit: string
  item: string
  note: string
  optional: boolean
}
/** Lines under one heading; null for lines that stand on their own. */
export type Section = Keyed & { heading: string | null; lines: LineRow[] }
export type TextRow = Keyed & { text: string }

export type Form = {
  language: Language
  title: string
  description: string
  servings: string
  prep: string
  cook: string
  sections: Section[]
  steps: TextRow[]
  notes: TextRow[]
  meals: MealLabel[]
  nutrition: TypedNutrition
  /** The user says the values are right although what they were estimated from changed. */
  nutritionConfirmed: boolean
}

let lastKey = 0
const newKey = () => ++lastKey

export const newLine = (): LineRow => ({ key: newKey(), amount: '', unit: '', item: '', note: '', optional: false })
export const newSection = (heading: string | null, lines: LineRow[] = []): Section => ({ key: newKey(), heading, lines })
export const newText = (text = ''): TextRow => ({ key: newKey(), text })

function toRow(line: IngredientLine): LineRow {
  const { amount, amount_max, unit } = line
  const numbers = [amount, amount_max].filter((n) => n !== undefined)
  return {
    key: newKey(),
    amount: numbers.map((n) => formatAmount(n, unit)).join('–'),
    unit: unit ?? '',
    item: line.item,
    note: line.note ?? '',
    optional: line.optional,
  }
}

export function toForm(recipe: RecipeDetail): Form {
  const sections: Section[] = []
  for (const entry of recipe.ingredients) {
    if ('group' in entry) sections.push(newSection(entry.group, entry.items.map(toRow)))
    else if (sections.at(-1)?.heading === null) sections.at(-1)!.lines.push(toRow(entry))
    else sections.push(newSection(null, [toRow(entry)]))
  }
  return {
    language: recipe.language,
    title: recipe.title,
    description: recipe.description,
    servings: String(recipe.servings),
    prep: String(recipe.prep_minutes),
    cook: String(recipe.cook_minutes),
    sections: withPlainSection(sections),
    steps: recipe.instructions.map(newText),
    notes: (recipe.notes ?? []).map(newText),
    meals: recipe.meals,
    nutrition: toTyped(recipe.nutrition),
    nutritionConfirmed: false,
  }
}

// --- to the API -----------------------------------------------------------------------------------

const tidy = (text: string) => text.trim().replace(/\s+/g, ' ')

/** The number, or what was typed instead: the API refuses text here and says which field it is. */
const wholeNumber = (text: string) => (/^\d+$/.test(text.trim()) ? Number(text) : text.trim())

const isBlank = (row: LineRow) => !(row.amount.trim() || row.unit || row.item.trim() || row.note.trim() || row.optional)
const isWritten = (row: TextRow) => row.text.trim() !== ''

/** The row as an ingredient line; null when its amount can't be read. */
export function toLine(row: LineRow): IngredientLine | null {
  const amounts = parseAmount(row.amount)
  if (amounts === null) return null
  return {
    // Item names are lowercase, but phones like to start with a capital.
    item: tidy(row.item).toLowerCase(),
    ...amounts,
    ...(row.unit && { unit: row.unit }),
    ...(row.note.trim() && { note: tidy(row.note) }),
    optional: row.optional,
  }
}

/** The recipe to save, without its nutrition (`toNutritionChange`). Rows with nothing in them are left out. */
export function toContent(form: Form): RecipeContent {
  const ingredients: RecipeContent['ingredients'] = []
  for (const { heading, lines } of filledSections(form)) {
    const items = lines.map((row) => toLine(row) ?? { ...toLine({ ...row, amount: '' })!, amount: row.amount })
    if (heading === null) ingredients.push(...items)
    else ingredients.push({ group: tidy(heading), items })
  }
  return {
    language: form.language,
    title: tidy(form.title),
    description: tidy(form.description),
    servings: wholeNumber(form.servings),
    prep_minutes: wholeNumber(form.prep),
    cook_minutes: wholeNumber(form.cook),
    ingredients,
    instructions: form.steps.filter(isWritten).map((row) => row.text.trim()),
    notes: form.notes.filter(isWritten).map((row) => row.text.trim()),
    meals: form.meals,
  }
}

/** What the nutrition is estimated from, to compare: as in the backend, order and headings don't count. */
function nutritionBasis({ servings, ingredients }: RecipeContent): string {
  const lines = ingredients.flatMap((entry) => ('group' in entry ? entry.items : [entry]))
  const written = lines.map((l) => JSON.stringify([l.item, l.amount, l.amount_max, l.unit, l.note, l.optional]))
  return JSON.stringify([servings, written.sort()])
}

/** Whether saving would leave values that may not match: then the user can confirm them. */
export function mayNotMatch(
  form: Form,
  savedContent: RecipeContent,
  savedNutrition: RecipeNutrition | null,
): boolean {
  if (!savedNutrition || !saysTheSame(form.nutrition, savedNutrition)) return false
  return savedNutrition.outdated || nutritionBasis(toContent(form)) !== nutritionBasis(savedContent)
}

/** What saving does to the nutrition. Says nothing when the user did nothing about it, so a value that
 * the AI assistant saved in the meantime stays. */
export function toNutritionChange(
  form: Form,
  savedContent: RecipeContent,
  savedNutrition: RecipeNutrition | null,
): NutritionChange {
  const nutrition = fromTyped(form.nutrition)
  if (saysTheSame(form.nutrition, savedNutrition)) {
    const confirmed = form.nutritionConfirmed && mayNotMatch(form, savedContent, savedNutrition)
    return confirmed ? { nutrition, nutrition_confirmed: true } : {}
  }
  return Object.keys(nutrition).length ? { nutrition } : { remove_nutrition: true }
}

function filledSections(form: Form): Section[] {
  return form.sections
    .map((section) => ({ ...section, lines: section.lines.filter((row) => !isBlank(row)) }))
    .filter(({ heading, lines }) => lines.length > 0 || heading?.trim())
}

// --- the API's problems ---------------------------------------------------------------------------

/** Messages by the id of the field they belong to; `form` is for what has no field. */
export type Problems = Record<string, string>

/** The problems without the one of this field. */
export function withoutProblem(problems: Problems, id: string): Problems {
  return Object.fromEntries(Object.entries(problems).filter(([field]) => field !== id))
}

export const fieldId = {
  line: (row: Keyed, field: 'amount' | 'unit' | 'item' | 'note') => `line-${row.key}-${field}`,
  heading: (section: Keyed) => `section-${section.key}`,
  text: (row: Keyed) => `text-${row.key}`,
}

/** The id of the field a problem's `loc` points at, following the order `toContent` wrote. */
function placeOf(form: Form, [top, ...rest]: Problem['loc']): string {
  switch (top) {
    case 'language':
    case 'title':
    case 'description':
    case 'servings':
      return top
    case 'prep_minutes':
      return 'prep'
    case 'cook_minutes':
      return 'cook'
    case 'nutrition':
      return `nutrition-${rest[0] ?? 'calories'}`
    case 'instructions':
    case 'notes': {
      const rows = top === 'notes' ? form.notes : form.steps
      // About the whole list ("add at least one"): the first row is where to start.
      const row = rest.length ? rows.filter(isWritten)[Number(rest[0])] : rows[0]
      return row ? fieldId.text(row) : top
    }
    case 'ingredients': {
      const [index, kind, ...field] = rest
      if (index === undefined) {
        const first = form.sections.flatMap((section) => section.lines)[0]
        return first ? fieldId.line(first, 'item') : top
      }
      const entries: (Section | LineRow)[] = filledSections(form).flatMap((s): (Section | LineRow)[] =>
        s.heading === null ? s.lines : [s],
      )
      const entry = entries[Number(index)]
      if (entry && kind === 'line') return placeInLine(entry as LineRow, field[0])
      if (entry && kind === 'group') {
        const row = field[0] === 'items' && field.length > 1 ? (entry as Section).lines[Number(field[1])] : null
        return row ? placeInLine(row, field[2]) : fieldId.heading(entry)
      }
    }
  }
  return 'form'
}

function placeInLine(row: LineRow, field: string | number | undefined): string {
  if (field === 'amount_max') return fieldId.line(row, 'amount')
  if (field === 'amount' || field === 'unit' || field === 'note') return fieldId.line(row, field)
  return fieldId.line(row, 'item')
}

export function explain({ loc, type, ctx = {} }: Problem, texts: Texts['fieldProblems']): string {
  switch (type) {
    case 'missing':
    case 'string_too_short':
      return texts.missing
    case 'string_too_long':
      return texts.tooLong(ctx.max_length)
    case 'int_type':
      return texts.wholeNumber
    case 'float_type':
      return texts.number
    case 'less_than_equal':
      return texts.atMost(ctx.le)
    case 'greater_than_equal':
      return texts.atLeast(ctx.ge)
    case 'amount_missing':
      return texts.amountMissing
    case 'amount_not_positive':
      return texts.notPositive
    case 'range_reversed':
      return texts.rangeReversed
    case 'unit_missing':
      return texts.unitMissing
    case 'too_short':
      if (loc.length > 1) return texts.emptyGroup
      return loc[0] === 'ingredients' ? texts.noIngredients : texts.noSteps
    case 'too_long':
      return texts.tooMany(ctx.max_length)
    case 'too_many_lines':
      return texts.tooManyLines(ctx.max_lines)
    case 'recipe_too_long':
      return texts.recipeTooLong
    case 'invalid_character':
      return texts.badCharacter
    default:
      return texts.other
  }
}

/** The API's problems with the recipe `toContent(form)` made, by field. */
export function placeProblems(form: Form, problems: Problem[], t: Texts): Problems {
  const placed: Problems = {}
  for (const problem of problems) {
    // The first problem of a field is enough to act on.
    placed[placeOf(form, problem.loc)] ??= explain(problem, t.fieldProblems)
  }
  return placed
}

// --- moving and removing --------------------------------------------------------------------------

export type Direction = -1 | 1

/** Neighbouring plain sections are one, and there always is one, so lines can stand on their own. */
function withPlainSection(sections: Section[]): Section[] {
  const joined: Section[] = []
  for (const section of sections) {
    const last = joined.at(-1)
    if (last && last.heading === null && section.heading === null) {
      joined[joined.length - 1] = { ...last, lines: [...last.lines, ...section.lines] }
    } else {
      joined.push(section)
    }
  }
  return joined.some((s) => s.heading === null) ? joined : [newSection(null), ...joined]
}

/** One place up or down; at the end of the list, nothing changes. */
export function move<T extends Keyed>(rows: T[], key: number, direction: Direction): T[] {
  const from = rows.findIndex((row) => row.key === key)
  const to = from + direction
  if (from === -1 || to < 0 || to >= rows.length) return rows
  const moved = [...rows]
  ;[moved[from], moved[to]] = [moved[to], moved[from]]
  return moved
}

export function moveSection(sections: Section[], key: number, direction: Direction): Section[] {
  return withPlainSection(move(sections, key, direction))
}

/** One place up or down; past the end of its section a line goes into the next one. */
export function moveLine(sections: Section[], key: number, direction: Direction): Section[] {
  const at = sections.findIndex((s) => s.lines.some((row) => row.key === key))
  const lines = sections[at].lines
  const moved = move(lines, key, direction)
  if (moved !== lines) return sections.map((s, i) => (i === at ? { ...s, lines: moved } : s))
  const row = lines.find((r) => r.key === key)!
  if (!sections[at + direction]) return sections
  return sections.map((s, i) => {
    if (i === at) return { ...s, lines: lines.filter((r) => r !== row) }
    if (i !== at + direction) return s
    return { ...s, lines: direction === 1 ? [row, ...s.lines] : [...s.lines, row] }
  })
}

/** Takes the heading away; ingredients under it stay where they are. */
export function removeHeading(sections: Section[], key: number): Section[] {
  return withPlainSection(
    sections.flatMap((s) => {
      if (s.key !== key) return [s]
      const lines = s.lines.filter((row) => !isBlank(row))
      return lines.length ? [{ ...s, heading: null, lines }] : []
    }),
  )
}
