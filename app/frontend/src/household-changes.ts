import { useCallback, useRef, useState } from 'react'
import { fetchHousehold, SignedOutError, type Household } from './api'

/** For making changes to the household, one at a time. */
export type HouseholdChanges = {
  busy: boolean
  /** The error, when the last one didn't work. */
  problem: unknown
  /** Makes one change and passes on the household after it. Returns whether it worked. */
  run: (change: () => Promise<Household>) => Promise<boolean>
}

export function useHouseholdChanges(
  onChange: (household: Household) => void,
  onSignedOut: () => void,
): HouseholdChanges {
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<unknown>(null)

  async function run(change: () => Promise<Household>): Promise<boolean> {
    setBusy(true)
    setProblem(null)
    try {
      onChange(await change())
      return true
    } catch (error) {
      if (error instanceof SignedOutError) onSignedOut()
      else setProblem(error)
      return false
    } finally {
      setBusy(false)
    }
  }

  return { busy, problem, run }
}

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
