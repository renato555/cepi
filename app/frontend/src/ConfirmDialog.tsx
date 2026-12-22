import type { ReactNode } from 'react'
import Modal from './Modal'

type Props = {
  title: string
  children: ReactNode
  /** The buttons' texts. */
  confirm: string
  cancel: string
  busy?: boolean
  onConfirm: () => void
  onCancel: () => void
}

/** A question over the page, for something that can't be undone. Escape means no. */
export default function ConfirmDialog({ title, children, confirm, cancel, busy, onConfirm, onCancel }: Props) {
  return (
    <Modal title={title} className="confirm-dialog" busy={busy} onClose={onCancel}>
      {children}
      <div className="dialog-actions">
        <button type="button" disabled={busy} onClick={onCancel}>
          {cancel}
        </button>
        <button type="button" className="danger" disabled={busy} onClick={onConfirm}>
          {confirm}
        </button>
      </div>
    </Modal>
  )
}
