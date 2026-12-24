import { useEffect, useId, useRef, type ReactNode } from 'react'
import Icon from './Icon'
import { useTexts } from './texts'

type Props = {
  title: string
  className?: string
  /** While something is being saved, it stays open. */
  busy?: boolean
  onClose: () => void
  children: ReactNode
}

/** What every dialog is: a card over the page, on a phone a sheet from below. Escape closes it. */
export default function Modal({ title, className = '', busy = false, onClose, children }: Props) {
  const t = useTexts()
  const dialog = useRef<HTMLDialogElement>(null)
  const titleId = useId()

  useEffect(() => {
    const element = dialog.current
    if (!element) return
    const before = document.activeElement
    if (!element.open) element.showModal()
    // To what the dialog is about, not to the button that closes it.
    const first =
      element.querySelector<HTMLElement>('[data-focus-first]') ??
      element.querySelector<HTMLElement>(':is(input, select, textarea, .dialog-actions button):not(:disabled)')
    first?.focus()
    return () => {
      // The keyboard goes on where it was.
      if (before instanceof HTMLElement && before.isConnected) before.focus({ preventScroll: true })
    }
  }, [])

  return (
    <dialog
      ref={dialog}
      className={`modal ${className}`.trim()}
      aria-labelledby={titleId}
      onCancel={(event) => {
        // One from a dialog that this one opened comes by here too.
        if (event.target !== event.currentTarget) return
        event.preventDefault()
        if (!busy) onClose()
      }}
    >
      <div className="modal-head">
        <h2 id={titleId}>{title}</h2>
        <button type="button" className="icon-button" aria-label={t.closeDialog} disabled={busy} onClick={onClose}>
          <Icon name="close" />
        </button>
      </div>
      {children}
    </dialog>
  )
}
