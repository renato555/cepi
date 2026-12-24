import { useCallback, useRef, useState } from 'react'
import { fetchHousehold, SignedOutError, type Household } from './api'

/** For making changes to the household, one at a time. */
export type HouseholdChanges = {
  busy: boolean
  /** Why the last one didn't work. */
  problem: string | null
  /** Makes one change and passes on the household after it. Returns whether it worked. */
  run: (change: () => Promise<Household>) => Promise<boolean>
}

/** Without `onSignedOut` it says so and stays: the page may have unsaved changes. */
export function useHouseholdChanges(
  onChange: (household: Household) => void,
  onSignedOut?: () => void,
): HouseholdChanges {
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)

  async function run(change: () => Promise<Household>): Promise<boolean> {
    setBusy(true)
    setProblem(null)
    try {
      onChange(await change())
      return true
    } catch (error) {
      if (!(error instanceof SignedOutError)) setProblem(error instanceof Error ? error.message : String(error))
      else if (onSignedOut) onSignedOut()
      else setProblem(SIGNED_OUT)
      return false
    } finally {
      setBusy(false)
    }
  }

  return { busy, problem, run }
}

export const SIGNED_OUT = 'You have been signed out. Sign in again and try once more.'

/** The household for a page that can do without it: null until it was loaded. When that fails, it stays as it was. */
export function useHousehold() {
  const [household, setHousehold] = useState<Household | null>(null)
  const changes = useRef(0)

  const refresh = useCallback(async () => {
    const before = changes.current
    try {
      const loaded = await fetchHousehold()
      // An answer from before a change would take it back.
      if (changes.current === before) setHousehold(loaded)
    } catch {
      // The next time, maybe.
    }
  }, [])

  const change = useCallback((changed: Household) => {
    changes.current += 1
    setHousehold(changed)
  }, [])

  return { household, refresh, change }
}
