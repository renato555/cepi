import type { Section } from './api'
import type { IconName } from './Icon'

export const SECTION_NAMES: Record<Section, string> = {
  produce: 'Fruit and vegetables',
  'meat and fish': 'Meat and fish',
  'dairy and eggs': 'Dairy and eggs',
  bakery: 'Bakery',
  'pasta, rice and baking': 'Pasta, rice and baking',
  'tins and jars': 'Tins and jars',
  'oils, sauces and spices': 'Oils, sauces and spices',
  'snacks and sweets': 'Snacks and sweets',
  drinks: 'Drinks',
  frozen: 'Frozen',
  household: 'Household',
  'personal care': 'Personal care',
  'baby and pets': 'Baby and pets',
  other: 'Other',
}

/** Where there is little room. */
export const SHORT_SECTION_NAMES: Record<Section, string> = {
  produce: 'Fruit & veg',
  'meat and fish': 'Meat & fish',
  'dairy and eggs': 'Dairy & eggs',
  bakery: 'Bakery',
  'pasta, rice and baking': 'Pasta & baking',
  'tins and jars': 'Tins & jars',
  'oils, sauces and spices': 'Oils & spices',
  'snacks and sweets': 'Snacks',
  drinks: 'Drinks',
  frozen: 'Frozen',
  household: 'Household',
  'personal care': 'Personal care',
  'baby and pets': 'Baby & pets',
  other: 'Other',
}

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
