// What visitors see on the landing page: made-up dishes and groceries, and some of CEPI's own public recipes. Nobody's
// own recipes. Their names are in the texts.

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

/** Public recipes; the photos are `public/art/recipe-….webp`. */
export const PUBLIC_DISHES: { photo: keyof Texts['landing']['recipes']['dishes']; minutes: number }[] = [
  { photo: 'pancakes', minutes: 30 },
  { photo: 'sushi', minutes: 35 },
  { photo: 'paella', minutes: 55 },
  { photo: 'borscht', minutes: 65 },
]

export const SAMPLE_GROCERIES: { item: keyof Texts['landing']['list']['items']; amount?: number; unit?: string }[] = [
  { item: 'avocado', amount: 2, unit: 'piece' },
  { item: 'lime', amount: 2, unit: 'piece' },
  { item: 'prawns', amount: 400, unit: 'g' },
  { item: 'milk' },
  { item: 'coffee' },
]
