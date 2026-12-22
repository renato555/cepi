// The line the cook reads, written from an ingredient's fields, at any number of servings; and
// reading an amount the way people write it. See docs/plans/recipe-editor.md, Solution → An
// ingredient line.

import type { Amount, IngredientLine } from './api'

/** The backend's units (`ingredients.UNITS`). */
export const UNITS = ['g', 'ml', 'tsp', 'tbsp', 'cup', 'piece', 'clove', 'can', 'sheet', 'handful', 'pinch', 'bunch']

const FRACTIONS: [string, number][] = [
  ['⅛', 1 / 8],
  ['⅙', 1 / 6],
  ['¼', 1 / 4],
  ['⅓', 1 / 3],
  ['⅜', 3 / 8],
  ['½', 1 / 2],
  ['⅝', 5 / 8],
  ['⅔', 2 / 3],
  ['¾', 3 / 4],
  ['⅚', 5 / 6],
  ['⅞', 7 / 8],
]
const FRACTION_VALUES = new Map(FRACTIONS)

/** What a scaled amount rounds to between whole numbers; ⅛ only below ¼ (see `readable`). */
const STEPS = [1 / 4, 1 / 3, 1 / 2, 2 / 3, 3 / 4]

/** The database keeps three decimals. */
const round3 = (value: number) => Math.round(value * 1000) / 1000

const isMetric = (unit: string | undefined) => unit === 'g' || unit === 'ml'

// --- writing --------------------------------------------------------------------------------------

/** To the nearest readable fraction ("1½"), never down to nothing. */
function readable(value: number): number {
  if (value < 3 / 16) return 1 / 8
  const whole = Math.floor(value)
  let best = whole + 1
  for (const candidate of [whole, ...STEPS.map((step) => whole + step)]) {
    if (candidate > 0 && Math.abs(value - candidate) < Math.abs(value - best)) best = candidate
  }
  return best
}

/** An amount as it is, with fraction signs except for grams and millilitres: 1.5 → "1½". */
export function formatAmount(value: number, unit: string | undefined): string {
  if (!isMetric(unit)) {
    const whole = Math.floor(value)
    const fraction = FRACTIONS.find(([, size]) => Math.abs(value - whole - size) < 0.001)
    if (fraction) return `${whole || ''}${fraction[0]}`
  }
  return String(round3(value))
}

const UNIT_PLURALS: Record<string, string> = {
  cup: 'cups',
  clove: 'cloves',
  can: 'cans',
  sheet: 'sheets',
  handful: 'handfuls',
  pinch: 'pinches',
  bunch: 'bunches',
  piece: 'pieces',
}

/** What to buy: "200 g + 1 piece", or nothing when nobody said how much. */
export function writeAmounts(amounts: Amount[]): string {
  return amounts
    .map(({ amount, unit }) => `${formatAmount(amount, unit)} ${(amount > 1 && UNIT_PLURALS[unit]) || unit}`)
    .join(' + ')
}

const IRREGULAR_PLURALS: Record<string, string> = {
  leaf: 'leaves',
  loaf: 'loaves',
  half: 'halves',
  tomato: 'tomatoes',
  potato: 'potatoes',
}

/** "red onion" → "red onions", "head of lettuce" → "heads of lettuce". */
function plural(name: string): string {
  const of = name.indexOf(' of ')
  if (of > 0) return plural(name.slice(0, of)) + name.slice(of)
  const start = name.lastIndexOf(' ') + 1
  const word = name.slice(start)
  if (IRREGULAR_PLURALS[word]) return name.slice(0, start) + IRREGULAR_PLURALS[word]
  // Plural already, or the same in the plural.
  if (/(s|fish|salmon|shrimp|squid|zucchini)$/.test(word)) return name
  if (/(ch|sh|x|z)$/.test(word)) return `${name}es`
  if (/[^aeiou]y$/.test(word)) return `${name.slice(0, -1)}ies`
  return `${name}s`
}

/**
 * The line as the cook reads it, with its amounts multiplied by `factor`. Scaled amounts are rounded
 * to something readable: whole grams and millilitres, simple fractions for the rest.
 */
export function writeLine(line: IngredientLine, factor = 1): string {
  const { amount, amount_max, unit, note, optional } = line
  let { item } = line
  let start: string
  if (amount === undefined) {
    start = item.charAt(0).toUpperCase() + item.slice(1)
  } else {
    const shown = [amount, amount_max ?? amount].map((value) => {
      if (factor === 1) return value
      return isMetric(unit) ? Math.max(1, Math.round(value * factor)) : readable(value * factor)
    })
    const [low, high] = shown.map((value) => formatAmount(value, unit))
    const number = low === high ? low : `${low}–${high}`
    const many = shown[1] > 1
    if (unit === 'piece') {
      start = `${number} ${many ? plural(item) : item}`
    } else {
      if (unit === 'can') item = item.replace(/^canned /, '')
      start = `${number} ${(many && UNIT_PLURALS[unit ?? '']) || unit} ${item}`
    }
  }
  const end = note ? (note.startsWith('(') ? ` ${note}` : `, ${note}`) : ''
  return start + end + (optional ? ' (optional)' : '')
}

// --- reading --------------------------------------------------------------------------------------

function parseNumber(written: string): number | null {
  const slash = /^(?:(\d+) +)?(\d+) ?\/ ?(\d+)$/.exec(written)
  if (slash) {
    const value = Number(slash[1] ?? 0) + Number(slash[2]) / Number(slash[3])
    return Number.isFinite(value) ? value : null
  }
  const fraction = FRACTION_VALUES.get(written.slice(-1))
  if (fraction !== undefined) {
    const whole = written.slice(0, -1).trim()
    return /^\d*$/.test(whole) ? Number(whole) + fraction : null
  }
  // "1,500" is 1500 to some and 1.5 to others.
  if (/^[1-9]\d{0,2},\d{3}$/.test(written)) return null
  return /^(\d+([.,]\d+)?|[.,]\d+)$/.test(written) ? Number(written.replace(',', '.')) : null
}

/**
 * The amount someone wrote: "200", "0,5", "½", "1 1/2", or a range ("2–3", "2-3"). Nothing written
 * is no amount; null means it can't be read.
 */
export function parseAmount(written: string): Pick<IngredientLine, 'amount' | 'amount_max'> | null {
  const text = written.trim().replace(/\s+/g, ' ').replaceAll('⁄', '/')
  if (!text) return {}
  const numbers = text.split(/ ?[-–—] ?/).map(parseNumber)
  if (numbers.length > 2 || numbers.includes(null)) return null
  const [amount, amount_max] = (numbers as number[]).map(round3)
  return amount_max === undefined ? { amount } : { amount, amount_max }
}
