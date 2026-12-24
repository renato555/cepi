import ConfirmDialog from './ConfirmDialog'
import { useTexts } from './texts'

export default function LeaveQuestion({ onLeave, onStay }: { onLeave: () => void; onStay: () => void }) {
  const { leave } = useTexts()
  return (
    <ConfirmDialog
      title={leave.title}
      confirm={leave.confirm}
      cancel={leave.stay}
      onConfirm={onLeave}
      onCancel={onStay}
    >
      <p>{leave.text}</p>
    </ConfirmDialog>
  )
}
