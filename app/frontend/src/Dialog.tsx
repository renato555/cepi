import { useEffect, useId, useRef, type ReactNode } from 'react'

type Props = { title: string; busy?: boolean; onClose: () => void; children: ReactNode }

/** Something to fill in over the page. Escape closes it. */
export default function Dialog({ title, busy, onClose, children }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  const titleId = useId()

  useEffect(() => {
    const element = dialog.current
    if (element && !element.open) element.showModal()
  }, [])

  return (
    <dialog
      ref={dialog}
      className="confirm-dialog entry-dialog"
      aria-labelledby={titleId}
      onCancel={(event) => {
        event.preventDefault()
        if (!busy) onClose()
      }}
    >
      <h2 id={titleId}>{title}</h2>
      {children}
    </dialog>
  )
}
