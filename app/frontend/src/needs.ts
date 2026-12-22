import type { Need, Picks } from './api'

/** What the user selected or unselected, by `keyOf`. */
export type Picked = Record<string, boolean>

export const keyOf = (need: Need) => `${need.name}${need.optional ? ' (optional)' : ''}`

const byDefault = (need: Need) => !need.in_stock && !need.optional

export const isPicked = (need: Need, picked: Picked) => picked[keyOf(need)] ?? byDefault(need)

/** Everything that was shown, so that it is added as the user saw it. */
export function toPicks(needs: Need[], picked: Picked): Picks {
  const lines = (which: boolean) =>
    needs.filter((need) => isPicked(need, picked) === which).map(({ name, optional }) => ({ name, optional }))
  return { take: lines(true), leave: lines(false) }
}
