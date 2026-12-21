import { expect, test } from 'vitest'
import type { IngredientLine } from './api'
import { scaleLine } from './scale'

function line(text: string, quantity: string, unit: string, amount: number, amount_max?: number): IngredientLine {
  return { text, quantity, item: 'test', unit, amount, amount_max, optional: false }
}

test.each([
  ['whole grams', line('200g flour', '200g', 'g', 200), 2, '400g flour'],
  ['grams round to whole numbers', line('100g flour', '100g', 'g', 100), 1 / 3, '33g flour'],
  ['grams never reach 0', line('1g saffron', '1g', 'g', 1), 1 / 4, '1g saffron'],
  ['a range of grams', line('200–250g rice', '200–250g', 'g', 200, 250), 1.5, '300–375g rice'],
  ['a range of spoons', line('2–3 tbsp oil', '2–3 tbsp', 'tbsp', 2, 3), 0.5, '1–1½ tbsp oil'],
  ['a decimal', line('0.5 tsp cumin', '0.5 tsp', 'tsp', 0.5), 1.5, '¾ tsp cumin'],
  ['a fraction to a whole', line('½ lemon', '½', 'piece', 0.5), 2, '1 lemon'],
  ['a fraction halved', line('¼ tsp chilli', '¼ tsp', 'tsp', 0.25), 0.5, '⅛ tsp chilli'],
  ['a mixed fraction', line('1½ tbsp honey', '1½ tbsp', 'tbsp', 1.5), 1.5, '2¼ tbsp honey'],
  ['a slash fraction', line('1 1/2 cups milk', '1 1/2 cups', 'cup', 1.5), 2, '3 cups milk'],
  ['a third', line('1 onion', '1', 'piece', 1), 4 / 3, '1⅓ onion'],
  ['just under a whole', line('1 onion', '1', 'piece', 1), 0.95, '1 onion'],
  ['tiny amounts never reach 0', line('¼ tsp salt', '¼ tsp', 'tsp', 0.25), 0.1, '⅛ tsp salt'],
  ['kilograms keep decimals', line('1.5kg potatoes', '1.5kg', 'g', 1500), 0.5, '0.75kg potatoes'],
  ['a thousands comma', line('1,000g potatoes', '1,000g', 'g', 1000), 2, '2000g potatoes'],
])('scales %s', (_name, input, factor, expected) => {
  expect(scaleLine(input, factor)).toBe(expected)
})

test('numbers outside the quantity stay as written', () => {
  const cubes = line('300g tofu, cut into 2–3cm cubes', '300g', 'g', 300)
  expect(scaleLine(cubes, 2)).toBe('600g tofu, cut into 2–3cm cubes')
  // Also when the same amount is written again, e.g. as a pack size.
  const pack = line('400g peas (bag of 400g)', '400g', 'g', 400)
  expect(scaleLine(pack, 0.5)).toBe('200g peas (bag of 400g)')
})

test('a quantity without a number, or no quantity, stays as written', () => {
  expect(scaleLine(line('Pinch of salt', 'Pinch', 'pinch', 1), 3)).toBe('Pinch of salt')
  expect(scaleLine({ text: '2 eggs', optional: false }, 3)).toBe('2 eggs')
})

test('at the original servings the text is untouched', () => {
  expect(scaleLine(line('0.5 tsp cumin', '0.5 tsp', 'tsp', 0.5), 1)).toBe('0.5 tsp cumin')
})
