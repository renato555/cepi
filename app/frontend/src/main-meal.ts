import type { Meal } from './api'

/** The meal that stands for its day: dinner, or else the last one. */
export const mainMeal = (meals: Meal[]): Meal | undefined => meals.find((meal) => meal.label === 'dinner') ?? meals.at(-1)
