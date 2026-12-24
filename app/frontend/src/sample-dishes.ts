// Made-up dishes and groceries that visitors see on the landing page. Nobody's recipes. Their names are in the texts.

import type { Texts } from './texts'

export type SampleDish = {
  /** Of the photo in `public/art/`. */
  photo: keyof Texts['landing']['dishes']
  minutes: number
  protein: number
}

export const SAMPLE_DISHES: SampleDish[] = [
  { photo: 'lemon', minutes: 35, protein: 46 },
  { photo: 'tomato', minutes: 25, protein: 27 },
  { photo: 'avocado', minutes: 25, protein: 34 },
  { photo: 'orange', minutes: 45, protein: 41 },
  { photo: 'pepper', minutes: 80, protein: 36 },
]

export const SAMPLE_GROCERIES: { item: keyof Texts['landing']['list']['items']; amount?: number; unit?: string }[] = [
  { item: 'lemon', amount: 2, unit: 'piece' },
  { item: 'dill', amount: 1, unit: 'bunch' },
  { item: 'chicken', amount: 500, unit: 'g' },
  { item: 'milk' },
  { item: 'coffee' },
]
