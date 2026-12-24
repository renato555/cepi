import { isValidElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { expect, test } from 'vitest'
import { en } from './en'
import { croatianForm, hr } from './hr'

/** Every text that isn't a function, by its path in the catalog. */
function plainTexts(value: unknown, path = ''): [string, string][] {
  if (typeof value === 'string') return [[path, value]]
  if (typeof value !== 'object' || value === null || isValidElement(value)) return []
  return Object.entries(value).flatMap(([key, each]) => plainTexts(each, path ? `${path}.${key}` : key))
}

function shape(value: unknown, path = ''): string[] {
  if (typeof value !== 'object' || value === null) return [`${path}: ${typeof value}`]
  return Object.entries(value).flatMap(([key, each]) => shape(each, `${path}.${key}`))
}

test('both catalogs have the same texts', () => {
  expect(shape(hr).sort()).toEqual(shape(en).sort())
})

test('no text is empty, and no Croatian one was left in English', () => {
  const english = new Map(plainTexts(en))
  // The same in both on purpose.
  const same = ['settings.language']
  for (const [path, text] of plainTexts(hr)) {
    expect(text.trim(), path).not.toBe('')
    expect(english.get(path)?.trim(), path).not.toBe('')
    if (!same.includes(path)) expect(text, path).not.toBe(english.get(path))
  }
})

test.each([
  [1, 'recept', 'žlica', 'češanj'],
  [2, 'recepta', 'žlice', 'češnja'],
  [5, 'recepata', 'žlica', 'češnjeva'],
  [11, 'recepata', 'žlica', 'češnjeva'],
  [21, 'recept', 'žlica', 'češanj'],
  [22, 'recepta', 'žlice', 'češnja'],
  [1.5, 'recepta', 'žlice', 'češnja'],
])('%s goes with the right Croatian forms', (n, recipe, spoon, clove) => {
  expect(croatianForm(n, 'recept', 'recepta', 'recepata')).toBe(recipe)
  expect(hr.unit('tbsp', n)).toBe(spoon)
  expect(hr.unit('clove', n)).toBe(clove)
})

test('lists, numbers, times and dates follow the language', () => {
  expect(hr.list(['Ana', 'Ivan'])).toBe('Ana i Ivan')
  expect(en.list(['Ana', 'Ivan'])).toBe('Ana and Ivan')
  expect(hr.number(1.5, true)).toBe('1,5')
  expect(en.number(1.5, true)).toBe('1.5')
  expect(en.minutes(75)).toBe('1 hr 15 min')
  expect(hr.minutes(75)).toBe('1 h 15 min')
  expect(hr.photo.noneLeft(30, '2027-01-01')).toContain('od 1. siječnja')
})

test('texts with links around some words have them', () => {
  for (const { gallery } of [en, hr])
    expect(renderToStaticMarkup(gallery.noneText((text) => <a href="/settings">{text}</a>))).toMatch(/<a href="\/settings">.+<\/a>/)
})
