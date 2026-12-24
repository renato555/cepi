import Copyable from './Copyable'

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
  return (
    <div className="invite-link">
      <Copyable text={link} what="link" />
      <p className="hint">Copy it now: CEPI can't show it again. It works for 7 days, until someone uses it.</p>
      <div className="row-actions">
        {typeof navigator.share === 'function' && (
          <button
            type="button"
            className="button"
            // Closing what the device offers isn't a problem.
            onClick={() => void navigator.share({ text, url: link }).catch(() => {})}
          >
            Send link
          </button>
        )}
        <button type="button" disabled={busy} onClick={onAnother}>
          Create another link
        </button>
      </div>
    </div>
  )
}
