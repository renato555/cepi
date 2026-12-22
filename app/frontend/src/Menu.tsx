import { useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode } from 'react'
import { Link } from 'react-router'
import type { CameFrom } from './came-from'
import Icon, { type IconName } from './Icon'

export type MenuItem = {
  label: string
  /** Its name for screen readers, when the label alone doesn't say what it is about. */
  name?: string
  icon: IconName
  danger?: boolean
} & ({ onSelect: () => void } | { to: string; state?: CameFrom })

type Props = {
  /** The button's name for screen readers; not needed when `children` say it. */
  label?: string
  className?: string
  items: MenuItem[]
  /** In the button; three dots without it. */
  children?: ReactNode
  /** Above the items. */
  heading?: ReactNode
}

/** A button that opens a list of things to do. */
export default function Menu({ label, className = 'icon-button', items, children, heading }: Props) {
  const id = useId()
  const root = useRef<HTMLDivElement>(null)
  const button = useRef<HTMLButtonElement>(null)
  const list = useRef<HTMLDivElement>(null)
  const [open, setOpen] = useState(false)
  const [place, setPlace] = useState('')

  const entries = () => [...(list.current?.querySelectorAll<HTMLElement>('[role=menuitem]') ?? [])]

  useEffect(() => {
    if (!open) return
    entries()[0]?.focus({ preventScroll: true })
    const outside = (event: Event) => {
      if (!root.current?.contains(event.target as Node)) setOpen(false)
    }
    document.addEventListener('pointerdown', outside)
    return () => document.removeEventListener('pointerdown', outside)
  }, [open])

  function show() {
    const box = button.current!.getBoundingClientRect()
    // Where there is room: the tabs cover the bottom of a phone.
    const up = window.innerHeight - box.bottom < items.length * 48 + 100 && box.top > items.length * 48 + 40
    setPlace(`${up ? 'up' : 'below'} ${box.right < 240 ? 'from-left' : 'from-right'}`)
    setOpen(true)
  }

  function close() {
    setOpen(false)
    button.current?.focus({ preventScroll: true })
  }

  function handleKeyDown(event: KeyboardEvent) {
    const all = entries()
    const at = all.indexOf(document.activeElement as HTMLElement)
    const to = { ArrowDown: at + 1, ArrowUp: at - 1, Home: 0, End: all.length - 1 }[event.key]
    if (to !== undefined) {
      event.preventDefault()
      all.at(to % all.length)?.focus()
    } else if (event.key === 'Escape') {
      event.preventDefault()
      event.stopPropagation()
      close()
    } else if (event.key === 'Tab') {
      setOpen(false)
    }
  }

  return (
    <div className="menu" ref={root}>
      <button
        ref={button}
        type="button"
        className={className}
        aria-label={label}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={open ? id : undefined}
        onClick={() => (open ? close() : show())}
      >
        {children ?? <Icon name="more" />}
      </button>
      {open && (
        <div className={`menu-list ${place}`} ref={list} id={id} onKeyDown={handleKeyDown}>
          {heading}
          <div role="menu" aria-label={label}>
            {items.map((item) => {
              const content = (
                <>
                  <Icon name={item.icon} />
                  {item.label}
                </>
              )
              const props = {
                role: 'menuitem',
                tabIndex: -1,
                'aria-label': item.name,
                className: item.danger ? 'menu-item menu-danger' : 'menu-item',
              }
              return 'to' in item ? (
                <Link key={item.label} {...props} to={item.to} state={item.state} onClick={() => setOpen(false)}>
                  {content}
                </Link>
              ) : (
                <button
                  key={item.label}
                  {...props}
                  type="button"
                  onClick={() => {
                    close()
                    item.onSelect()
                  }}
                >
                  {content}
                </button>
              )
            })}
          </div>
        </div>
      )}
    </div>
  )
}
