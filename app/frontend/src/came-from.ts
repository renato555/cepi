import { useLocation } from 'react-router'

/** What a link inside the app puts in the history entry: the page it was on. */
export type CameFrom = { from: 'gallery' | 'shared' | 'recipe' | 'plan' }

/** The page this one was opened from; undefined after a direct link. */
export function useCameFrom(): CameFrom['from'] | undefined {
  return (useLocation().state as Partial<CameFrom> | null)?.from
}
