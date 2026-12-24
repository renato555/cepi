import { useEffect } from 'react'

/** The page's name in the browser's tab; null while it isn't known. */
export function useTitle(title: string | null) {
  useEffect(() => {
    if (title === null) return
    document.title = `${title} · CEPI`
    return () => {
      document.title = 'CEPI'
    }
  }, [title])
}
