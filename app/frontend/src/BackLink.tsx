import type { MouseEvent, ReactNode } from 'react'
import { Link, useNavigate } from 'react-router'
import Icon from './Icon'
import { useCameFrom, type CameFrom } from './came-from'

type Props = {
  to: string
  /** The page at `to`: when this page was opened from it, the link goes back in history. */
  from: CameFrom['from']
  children: ReactNode
}

/** A link back to the page before, as it was; opened some other way, it simply goes to `to`. */
export default function BackLink({ to, from, children }: Props) {
  const navigate = useNavigate()
  const inHistory = useCameFrom() === from

  function handleClick(event: MouseEvent<HTMLAnchorElement>) {
    // Leave modified clicks (new tab, new window) to the browser.
    if (!inHistory || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return
    event.preventDefault()
    navigate(-1)
  }

  return (
    <Link className="back-link" to={to} onClick={handleClick}>
      <Icon name="left" />
      {children}
    </Link>
  )
}
