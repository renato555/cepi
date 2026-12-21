// Scaling an ingredient line to another number of servings.
// See docs/plans/structured-ingredients.md, Solution → API and scaling.

import type { IngredientLine } from './api'

const FRACTIONS: Record<string, number> = {
  '⅛': 1 / 8,
  '¼': 1 / 4,
  '⅓': 1 / 3,
  '⅜': 3 / 8,
  '½': 1 / 2,
  '⅝': 5 / 8,
  '⅔': 2 / 3,
  '¾': 3 / 4,
  '⅞': 7 / 8,
}
const FRACTION_CHARS = Object.keys(FRACTIONS).join('')

/** What a scaled amount rounds to between whole numbers; ⅛ only below ¼ (see `readable`). */
const STEPS = ['', '¼', '⅓', '½', '⅔', '¾']

// "1 1/2" and "1/2", "1½" and "½", "1,000", then "200", "0.5" and "0,5".
const NUMBER = new RegExp(
  `(?:\\d+\\s+)?\\d+/\\d+|\\d*\\s*[${FRACTION_CHARS}]|\\d{1,3}(?:,\\d{3})+(?!\\d)|\\d+(?:[.,]\\d+)?`,
  'g',
)

function parse(written: string): number {
  if (/,\d{3}/.test(written)) return Number(written.replaceAll(',', ''))
  const slash = /^(?:(\d+)\s+)?(\d+)\/(\d+)$/.exec(written)
  if (slash) return Number(slash[1] ?? 0) + Number(slash[2]) / Number(slash[3])
  const fraction = FRACTIONS[written.at(-1) ?? '']
  if (fraction !== undefined) return Number(written.slice(0, -1)) + fraction
  return Number(written.replace(',', '.'))
}

/** To the nearest readable fraction ("1½"), never down to nothing. */
function readable(value: number): string {
  if (value < 3 / 16) return '⅛'
  const whole = Math.floor(value)
  const rest = value - whole
  let best = { text: String(whole + 1), distance: 1 - rest }
  for (const step of STEPS) {
    const distance = Math.abs(rest - (FRACTIONS[step] ?? 0))
    // Below ¼ there is no whole number to fall back to: 0 is not an amount.
    if (distance < best.distance && (whole > 0 || step)) best = { text: `${whole || ''}${step}`, distance }
  }
  return best.text
}

/**
 * The line's text with the numbers in its `quantity` multiplied by `factor` and rounded to something
 * readable. The rest of the text stays as written, and so does a line without a number to scale.
 */
export function scaleLine(line: IngredientLine, factor: number): string {
  const { text, quantity, amount, unit } = line
  if (factor === 1 || !quantity) return text
  // The amount is the first occurrence; the same words later on (a pack size) are not scaled.
  const start = text.indexOf(quantity)
  if (start === -1) return text

  const metric = unit === 'g' || unit === 'ml'
  // `amount` is always in g or ml, so a different written number means kg, l or dl: keep decimals.
  const first = quantity.match(NUMBER)?.[0]
  const writtenInUnit = first !== undefined && parse(first) === amount

  const scaled = quantity.replace(NUMBER, (written) => {
    const value = parse(written) * factor
    if (!metric) return readable(value)
    return String(writtenInUnit ? Math.max(1, Math.round(value)) : Math.max(0.01, Math.round(value * 100) / 100))
  })
  return text.slice(0, start) + scaled + text.slice(start + quantity.length)
}
