import { createContext, useContext, useEffect, useLayoutEffect, useRef, type RefObject } from 'react'
import { useBlocker } from 'react-router'

/** Whether the page has changes that would be lost; for ways out that aren't navigation (Sign out). */
export const UnsavedChanges = createContext<RefObject<boolean> | null>(null)

type LeaveWarning = {
  /** Set while someone is trying to leave: show `LeaveQuestion` with these. */
  leaving: { onLeave: () => void; onStay: () => void } | null
  /** Call right before navigating away after a save. */
  allowLeaving: () => void
}

/**
 * While `dirty`, Back and links wait for an answer (see `leaving`), and closing or reloading the tab
 * asks with the browser's own question.
 */
export function useLeaveWarning(dirty: boolean): LeaveWarning {
  const shared = useContext(UnsavedChanges)
  const own = useRef(false)
  const unsaved = shared ?? own

  useLayoutEffect(() => {
    unsaved.current = dirty
    return () => {
      unsaved.current = false
    }
  }, [dirty, unsaved])

  useEffect(() => {
    if (!dirty) return
    const ask = (event: BeforeUnloadEvent) => event.preventDefault()
    window.addEventListener('beforeunload', ask)
    return () => window.removeEventListener('beforeunload', ask)
  }, [dirty])

  const blocker = useBlocker(() => unsaved.current)
  return {
    leaving: blocker.state === 'blocked' ? { onLeave: blocker.proceed, onStay: blocker.reset } : null,
    allowLeaving: () => {
      unsaved.current = false
    },
  }
}
