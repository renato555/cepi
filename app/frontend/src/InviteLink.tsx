import Copyable from './Copyable'
import { useTexts } from './texts'

type Props = {
  link: string
  /** What goes with the link when the device sends it. */
  text: string
  /** Makes another one in its place. */
  onAnother: () => void
  busy: boolean
}

/** A link that was just made, to send to one person. */
export default function InviteLink({ link, text, onAnother, busy }: Props) {
  const { invite } = useTexts()
  return (
    <div className="invite-link">
      <Copyable text={link} what="link" />
      <p className="hint">{invite.copyNow}</p>
      <div className="row-actions">
        {typeof navigator.share === 'function' && (
          <button
            type="button"
            className="button"
            // Closing what the device offers isn't a problem.
            onClick={() => void navigator.share({ text, url: link }).catch(() => {})}
          >
            {invite.send}
          </button>
        )}
        <button type="button" disabled={busy} onClick={onAnother}>
          {invite.another}
        </button>
      </div>
    </div>
  )
}
