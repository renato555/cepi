import { useEffect, useId, useRef, useState } from 'react'
import { inviteToHousehold, type Household } from './api'
import Copyable from './Copyable'
import { useHouseholdChanges } from './household-changes'
import Modal from './Modal'

type Props = {
  onChange: (household: Household) => void
  onClose: () => void
  onSignedOut: () => void
}

/** Brings someone into the household: what they will share, their address, then what to tell them. */
export default function AddMember({ onChange, onClose, onSignedOut }: Props) {
  const [invited, setInvited] = useState<string | null>(null)
  return (
    <Modal title="Add someone to your household" className="entry-dialog add-member" onClose={onClose}>
      {invited === null ? (
        <Invite onChange={onChange} onInvited={setInvited} onSignedOut={onSignedOut} />
      ) : (
        <TellThem email={invited} onClose={onClose} />
      )}
    </Modal>
  )
}

type InviteProps = Omit<Props, 'onClose'> & { onInvited: (email: string) => void }

function Invite({ onChange, onInvited, onSignedOut }: InviteProps) {
  const id = useId()
  const [typed, setTyped] = useState('')
  const { busy, problem, run } = useHouseholdChanges(onChange, onSignedOut)
  // As CEPI keeps it.
  const email = typed.trim().toLowerCase()

  return (
    <form
      noValidate
      onSubmit={async (event) => {
        event.preventDefault()
        if (busy || email === '') return
        if (await run(() => inviteToHousehold(email))) onInvited(email)
      }}
    >
      <div className="field">
        <label htmlFor={id}>Their Google email address</label>
        <input
          id={id}
          type="email"
          autoComplete="off"
          aria-invalid={problem ? true : undefined}
          value={typed}
          onChange={(event) => setTyped(event.target.value)}
        />
      </div>
      {problem && (
        <p role="alert" className="problem">
          {problem}
        </p>
      )}
      <div>
        <h3>What you will share</h3>
        <ul className="what-members-see">
          <li>
            <strong>One grocery list:</strong> everyone adds to it and ticks it off.
          </li>
          <li>
            <strong>Your recipes:</strong> others read and copy them, only you change yours.
          </li>
          <li>
            <strong>Your preferences:</strong> their Claude reads them, to suggest meals for everyone.
          </li>
        </ul>
        <p>When they join, your list replaces their own.</p>
      </div>
      <div className="dialog-actions">
        <button type="submit" className="button" disabled={busy || email === ''}>
          Invite
        </button>
      </div>
    </form>
  )
}

/** CEPI sends no emails, so the user does. */
function TellThem({ email, onClose }: { email: string; onClose: () => void }) {
  const heading = useRef<HTMLHeadingElement>(null)
  // The button that had the focus is gone.
  useEffect(() => heading.current?.focus(), [])
  const text =
    'Join my household on CEPI, so that we share one grocery list. ' +
    `Open ${window.location.origin}/groceries, sign in with Google as ${email} and accept the invitation.`

  return (
    <div className="tell-them">
      <h3 ref={heading} tabIndex={-1}>
        Now tell them
      </h3>
      <p>
        <strong>{email}</strong> is invited. CEPI doesn't send emails, so send them this:
      </p>
      <Copyable text={text} what="message" />
      <div className="dialog-actions">
        <button type="button" onClick={onClose}>
          Done
        </button>
        {typeof navigator.share === 'function' && (
          // Closing what the device offers isn't a problem.
          <button type="button" className="button" onClick={() => void navigator.share({ text }).catch(() => {})}>
            Send message
          </button>
        )}
      </div>
    </div>
  )
}
