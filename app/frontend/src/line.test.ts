import { expect, test } from 'vitest'
import type { IngredientLine } from './api'
import { formatAmount, lineParts, parseAmount, writeLine } from './line'

/** `[amount or [from, to], unit, item, note]` as a line. */
function line(amount: number | [number, number] | null, unit: string | null, item: string, note?: string): IngredientLine {
  const [low, high] = Array.isArray(amount) ? amount : [amount ?? undefined, undefined]
  return { item, amount: low, amount_max: high, unit: unit ?? undefined, note, optional: false }
}

test.each([
  [line(1, 'piece', 'cucumber', 'large, diced'), '1 cucumber, large, diced'],
  [line(200, 'g', 'linguine', 'or spaghetti'), '200 g linguine, or spaghetti'],
  [line(2, 'clove', 'garlic', 'minced'), '2 cloves garlic, minced'],
  [line([2, 3], 'tbsp', 'water', 'warm'), '2–3 tbsp water, warm'],
  [line(1, 'can', 'canned tuna', '(160 g)'), '1 can tuna (160 g)'],
  [line(null, null, 'salt and pepper', 'to taste'), 'Salt and pepper, to taste'],
  [line(3, 'piece', 'egg'), '3 eggs'],
  [line(0.5, 'piece', 'lemon'), '½ lemon'],
  [line([0.5, 1], 'piece', 'lemon'), '½–1 lemon'],
  [line([1, 2], 'piece', 'lemon'), '1–2 lemons'],
  [line(1.5, 'cup', 'milk'), '1½ cups milk'],
  [line(1, 'pinch', 'salt'), '1 pinch salt'],
  [line(2, 'pinch', 'salt'), '2 pinches salt'],
  [line(0.333, 'cup', 'milk'), '⅓ cup milk'],
  // At the recipe's own servings nothing is rounded.
  [line(0.5, 'g', 'saffron'), '0.5 g saffron'],
  [line(0.4, 'tsp', 'cumin'), '0.4 tsp cumin'],
  [line(1.125, 'tsp', 'cumin'), '1⅛ tsp cumin'],
])('writes %o as "%s"', (input, expected) => {
  expect(writeLine(input)).toBe(expected)
})

test('an optional line says so at the end', () => {
  expect(writeLine({ item: 'basil', note: 'fresh', optional: true })).toBe('Basil, fresh (optional)')
  expect(writeLine({ item: 'egg', amount: 1, unit: 'piece', optional: true })).toBe('1 egg (optional)')
})

test.each([
  ['tomato', 'tomatoes'],
  ['bay leaf', 'bay leaves'],
  ['strawberry', 'strawberries'],
  ['turkey', 'turkeys'],
  ['peach', 'peaches'],
  ['radish', 'radishes'],
  ['avocado', 'avocados'],
  ['oats', 'oats'],
  ['white fish', 'white fish'],
  ['zucchini', 'zucchini'],
  ['head of lettuce', 'heads of lettuce'],
])('counts more than one %s as %s', (item, expected) => {
  expect(writeLine(line(2, 'piece', item))).toBe(`2 ${expected}`)
})

test.each([
  ['whole grams', line(200, 'g', 'flour'), 2, '400 g flour'],
  ['grams round to whole numbers', line(100, 'g', 'flour'), 1 / 3, '33 g flour'],
  ['grams never reach 0', line(1, 'g', 'saffron'), 1 / 4, '1 g saffron'],
  ['a range of grams', line([200, 250], 'g', 'rice'), 1.5, '300–375 g rice'],
  ['a range of spoons', line([2, 3], 'tbsp', 'oil'), 0.5, '1–1½ tbsp oil'],
  ['a range that rounds together', line([2, 3], 'g', 'yeast'), 0.25, '1 g yeast'],
  ['a decimal', line(0.5, 'tsp', 'cumin'), 1.5, '¾ tsp cumin'],
  ['a fraction to a whole', line(0.5, 'piece', 'lemon'), 2, '1 lemon'],
  ['one to more', line(1, 'piece', 'egg'), 3, '3 eggs'],
  ['more to one', line(2, 'clove', 'garlic'), 0.5, '1 clove garlic'],
  ['a fraction halved', line(0.25, 'tsp', 'chilli'), 0.5, '⅛ tsp chilli'],
  ['a third', line(1, 'piece', 'onion'), 4 / 3, '1⅓ onions'],
  ['just above a whole', line(1, 'piece', 'onion'), 1.05, '1 onion'],
  ['just under a whole', line(1, 'piece', 'onion'), 0.95, '1 onion'],
  ['a stored third to a whole', line(0.333, 'cup', 'milk'), 3, '1 cup milk'],
  ['tiny amounts never reach 0', line(0.25, 'tsp', 'salt'), 0.1, '⅛ tsp salt'],
  ['a pinch', line(1, 'pinch', 'salt'), 2, '2 pinches salt'],
  ['not the note', line(300, 'g', 'tofu', 'in 2 cm cubes'), 2, '600 g tofu, in 2 cm cubes'],
  ['nothing without an amount', line(null, null, 'salt', 'to taste'), 2, 'Salt, to taste'],
])('scales %s', (_name, input, factor, expected) => {
  expect(writeLine(input, factor)).toBe(expected)
})

test.each([
  ['', {}],
  ['  ', {}],
  ['200', { amount: 200 }],
  ['0.5', { amount: 0.5 }],
  ['0,5', { amount: 0.5 }],
  ['½', { amount: 0.5 }],
  ['1½', { amount: 1.5 }],
  ['1 ½', { amount: 1.5 }],
  ['1/2', { amount: 0.5 }],
  [' 1  1/2 ', { amount: 1.5 }],
  ['1/3', { amount: 0.333 }],
  ['2–3', { amount: 2, amount_max: 3 }],
  ['2-3', { amount: 2, amount_max: 3 }],
  ['½ - 1 1/2', { amount: 0.5, amount_max: 1.5 }],
  ['1.125', { amount: 1.125 }],
  ['a few', null],
  ['200g', null],
  ['-5', null],
  ['2-', null],
  ['1-2-3', null],
  ['1/0', null],
  ['1,500', null],
  ['1e3', null],
])('reads the amount "%s"', (written, expected) => {
  expect(parseAmount(written)).toEqual(expected)
})

test('an amount in the form reads back as the same amount', () => {
  for (const unit of ['g', 'tsp']) {
    for (const amount of [200, 0.5, 1.5, 0.333, 0.667, 1.167, 0.125, 0.4, 1.125, 2.875]) {
      expect(parseAmount(formatAmount(amount, unit))).toEqual({ amount })
    }
  }
})

// --- Croatian -------------------------------------------------------------------------------------

test.each([
  [line(200, 'g', 'brašno'), 1, 'Brašno, 200 g'],
  [line(2, 'piece', 'crveni luk', 'sitno nasjeckan'), 1, 'Crveni luk, 2 kom, sitno nasjeckan'],
  [line(3, 'clove', 'češnjak'), 1, 'Češnjak, 3 češnja'],
  [line(5, 'clove', 'češnjak'), 1, 'Češnjak, 5 češnjeva'],
  [line(21, 'clove', 'češnjak'), 1, 'Češnjak, 21 češanj'],
  [line(0.5, 'tsp', 'sol'), 1, 'Sol, ½ žličice'],
  [line(1.5, 'tbsp', 'maslinovo ulje'), 1, 'Maslinovo ulje, 1½ žlice'],
  [line([2, 3], 'tbsp', 'voda', 'topla'), 1, 'Voda, 2–3 žlice, topla'],
  [line([4, 5], 'tbsp', 'voda'), 1, 'Voda, 4–5 žlica'],
  [line(0.4, 'tsp', 'kumin'), 1, 'Kumin, 0,4 žličice'],
  [line(1, 'can', 'tuna iz konzerve', '(160 g)'), 1, 'Tuna, 1 konzerva (160 g)'],
  [line(null, null, 'sol i papar', 'po ukusu'), 1, 'Sol i papar, po ukusu'],
  [line(2, 'tbsp', 'ulje'), 2.5, 'Ulje, 5 žlica'],
  [line([1, 2], 'tbsp', 'ulje'), 0.5, 'Ulje, ½–1 žlica'],
  [line([200, 250], 'g', 'riža'), 1.5, 'Riža, 300–375 g'],
])('writes %o times %s in Croatian as "%s"', (input, factor, expected) => {
  expect(writeLine(input, factor, 'hr')).toBe(expected)
})

test('an optional line says so in Croatian, and its amount stands out', () => {
  const basil = { item: 'bosiljak', amount: 1, unit: 'bunch', optional: true }
  expect(writeLine(basil, 1, 'hr')).toBe('Bosiljak, 1 vezica (po želji)')
  expect(lineParts(basil, 1, 'hr').filter((part) => part.amount)).toEqual([{ text: '1 vezica', amount: true }])
})

test('amounts are read with the decimal sign of the language', () => {
  expect(parseAmount('1,5', 'hr')).toEqual(parseAmount('1.5', 'en'))
  expect(parseAmount('1,125', 'hr')).toMatchObject({ amount: 1.125 })
  expect(parseAmount('1,500', 'en')).toBeNull()
  expect(parseAmount('1.500', 'hr')).toBeNull()
  // What the form writes, it reads.
  for (const language of ['en', 'hr'] as const)
    expect(parseAmount(formatAmount(12.345, 'g', language), language)).toMatchObject({ amount: 12.345 })
})
