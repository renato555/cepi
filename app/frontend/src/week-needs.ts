import { useEffect, useMemo, useState } from 'react'
import { fetchRecipe, type PlannedDay } from './api'
import { asName } from './names'

/** Which days need an item, by the item's name. Leftovers and texts need nothing. */
export type Needed = Map<string, string[]>

const cooked = (days: PlannedDay[]) =>
  days.flatMap(({ day, meals }) =>
    meals.flatMap((meal) => (meal.recipe?.address && !meal.leftovers ? [{ day, address: meal.recipe.address }] : [])),
  )

/** What the planned days need, from their recipes' ingredients. Empty until it is known, or when it can't be read. */
export function useNeeded(days: PlannedDay[] | null): Needed {
  const [items, setItems] = useState<Record<string, string[]>>({})
  const planned = useMemo(() => cooked(days ?? []), [days])
  const addresses = [...new Set(planned.map(({ address }) => address))].sort().join()

  useEffect(() => {
    let active = true
    for (const address of addresses.split(',').filter(Boolean)) {
      fetchRecipe(address).then(
        ({ ingredients }) => {
          if (!active) return
          const lines = ingredients.flatMap((entry) => ('group' in entry ? entry.items : [entry]))
          const names = lines.filter((line) => !line.optional).map((line) => asName(line.item))
          setItems((all) => ({ ...all, [address]: [...new Set(names)] }))
        },
        () => {},
      )
    }
    return () => {
      active = false
    }
  }, [addresses])

  return useMemo(() => {
    const needed: Needed = new Map()
    for (const { day, address } of planned)
      for (const name of items[address] ?? [])
        if (!needed.get(name)?.includes(day)) needed.set(name, [...(needed.get(name) ?? []), day])
    return needed
  }, [planned, items])
}
