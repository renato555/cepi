// Made-up dishes and groceries that visitors see on the landing page. Nobody's recipes.

export type SampleDish = {
  /** What the button says. */
  name: string
  /** Of the photo in `public/art/`. */
  photo: string
  dish: string
  time: string
  protein: number
}

export const SAMPLE_DISHES: SampleDish[] = [
  { name: 'Lemon', photo: 'lemon', dish: 'Lemon chicken with orzo', time: '35 min', protein: 46 },
  { name: 'Tomato', photo: 'tomato', dish: 'Shakshuka with feta', time: '25 min', protein: 27 },
  { name: 'Avocado', photo: 'avocado', dish: 'Prawn tacos with avocado', time: '25 min', protein: 34 },
  { name: 'Orange', photo: 'orange', dish: 'Salmon with orange and fennel', time: '45 min', protein: 41 },
  { name: 'Pepper', photo: 'pepper', dish: 'Stuffed peppers with mash', time: '1 hr 20 min', protein: 36 },
]

export const SAMPLE_GROCERIES = [
  { name: 'lemon', amount: '2 pieces' },
  { name: 'dill', amount: '1 bunch' },
  { name: 'chicken thigh', amount: '500 g' },
  { name: 'milk', amount: '' },
  { name: 'coffee', amount: '' },
]
