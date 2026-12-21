import ConfirmDialog from './ConfirmDialog'

export default function LeaveQuestion({ onLeave, onStay }: { onLeave: () => void; onStay: () => void }) {
  return (
    <ConfirmDialog
      title="Leave without saving?"
      confirm="Leave"
      cancel="Keep editing"
      onConfirm={onLeave}
      onCancel={onStay}
    >
      <p>What you changed will be lost.</p>
    </ConfirmDialog>
  )
}
