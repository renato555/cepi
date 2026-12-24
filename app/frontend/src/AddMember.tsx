import { useEffect, useRef, useState } from 'react'
import { makeHouseholdLink, type Household } from './api'
import { useHouseholdChanges } from './household-changes'
import InviteLink from './InviteLink'
import Modal from './Modal'

type Props = {
  onChange: (household: Household) => void
  onClose: () => void
  onSignedOut: () => void
}

/** Brings someone into the household: what they will share, then the link to send them. */
export default function AddMember({ onChange, onClose, onSignedOut }: Props) {
  const [link, setLink] = useState<string | null>(null)
  const { busy, problem, run } = useHouseholdChanges(onChange, onSignedOut)
  const heading = useRef<HTMLHeadingElement>(null)
  // The button that had the focus is gone, or the link is another one.
  useEffect(() => heading.current?.focus(), [link])

  const make = () =>
    void run(async () => {
      const made = await makeHouseholdLink()
      setLink(made.link)
      return made.household
    })

  return (
    <Modal title="Add someone to your household" className="entry-dialog add-member" busy={busy} onClose={onClose}>
      {problem && (
        <p role="alert" className="problem">
          {problem}
        </p>
      )}
      {link === null ? (
        <>
          <p>Send them a link. It lets them into CEPI and into your household.</p>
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
            <button type="button" className="button" disabled={busy} onClick={make}>
              Create invite link
            </button>
          </div>
        </>
      ) : (
        <>
          <div>
            <h3 ref={heading} tabIndex={-1}>
              Send this link
            </h3>
            <p>It works for one person. Create another link for each person you add.</p>
          </div>
          <InviteLink link={link} text="Join my household on CEPI:" busy={busy} onAnother={make} />
          <div className="dialog-actions">
            <button type="button" disabled={busy} onClick={onClose}>
              Done
            </button>
          </div>
        </>
      )}
    </Modal>
  )
}
