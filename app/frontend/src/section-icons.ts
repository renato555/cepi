import type { Section } from './api'
import type { IconName } from './Icon'

export const SECTION_ICONS: Record<Section, IconName> = {
  produce: 'apple',
  'meat and fish': 'fish',
  'dairy and eggs': 'milk',
  bakery: 'bread',
  'pasta, rice and baking': 'wheat',
  'tins and jars': 'can',
  'oils, sauces and spices': 'drop',
  'snacks and sweets': 'cookie',
  drinks: 'glass',
  frozen: 'snow',
  household: 'spray',
  'personal care': 'pump',
  'baby and pets': 'paw',
  other: 'groceries',
}
