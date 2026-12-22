// The made-up week that visitors see on the landing page. Nobody's recipes.

export type SampleDay = {
  day: string
  short: string
  produce: string
  dish: string
  time: string
  protein: number
}

export const SAMPLE_WEEK: SampleDay[] = [
  { day: 'Monday', short: 'Mon', produce: 'lemon', dish: 'Lemon chicken with orzo', time: '35 min', protein: 46 },
  { day: 'Tuesday', short: 'Tue', produce: 'tomato', dish: 'Shakshuka with feta', time: '25 min', protein: 27 },
  { day: 'Wednesday', short: 'Wed', produce: 'aubergine', dish: 'Miso aubergine rice bowl', time: '40 min', protein: 18 },
  { day: 'Thursday', short: 'Thu', produce: 'avocado', dish: 'Prawn tacos with avocado', time: '25 min', protein: 34 },
  { day: 'Friday', short: 'Fri', produce: 'orange', dish: 'Salmon with orange and fennel', time: '45 min', protein: 41 },
  { day: 'Saturday', short: 'Sat', produce: 'pepper', dish: 'Stuffed peppers with mash', time: '1 hr 20 min', protein: 36 },
  { day: 'Sunday', short: 'Sun', produce: 'pomegranate', dish: 'Roast cauliflower with pomegranate', time: '55 min', protein: 15 },
]

/** `days`: which days of the sample week need it, Monday being 0. */
export const SAMPLE_GROCERIES = [
  { name: 'lemon', amount: '2 pieces', days: [0, 6] },
  { name: 'feta', amount: '150 g', days: [1] },
  { name: 'aubergine', amount: '2 pieces', days: [2] },
  { name: 'prawns', amount: '300 g', days: [3] },
  { name: 'salmon', amount: '300 g', days: [4] },
  { name: 'dill', amount: '1 bunch', days: [0, 4] },
]
