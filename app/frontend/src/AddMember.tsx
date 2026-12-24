import { useEffect, useRef, useState } from 'react'
import { makeHouseholdLink, type Household } from './api'
import { useHouseholdChanges } from './household-changes'
import InviteLink from './InviteLink'
import Modal from './Modal'
import { describeProblem } from './problems'
import { useTexts } from './texts'

type Props = {
  onChange: (household: Household) => void
  onClose: () => void
  onSignedOut: () => void
}

/** Brings someone into the household: what they will share, then the link to send them. */
export default function AddMember({ onChange, onClose, onSignedOut }: Props) {
  const t = useTexts()
  const { addMember: texts, invite } = t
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
    <Modal title={texts.title} className="entry-dialog add-member" busy={busy} onClose={onClose}>
      {problem !== null && (
        <p role="alert" className="problem">
          {describeProblem(t, problem)}
        </p>
      )}
      {link === null ? (
        <>
          <p>{texts.lead}</p>
          <div>
            <h3>{texts.share}</h3>
            <ul className="what-members-see">
              {texts.shared.map(({ what, text }) => (
                <li key={what}>
                  <strong>{what}</strong> {text}
                </li>
              ))}
            </ul>
            <p>{texts.replaces}</p>
          </div>
          <div className="dialog-actions">
            <button type="button" className="button" disabled={busy} onClick={make}>
              {invite.create}
            </button>
          </div>
        </>
      ) : (
        <>
          <div>
            <h3 ref={heading} tabIndex={-1}>
              {texts.send}
            </h3>
            <p>{texts.forOne}</p>
          </div>
          <InviteLink link={link} text={texts.message} busy={busy} onAnother={make} />
          <div className="dialog-actions">
            <button type="button" disabled={busy} onClick={onClose}>
              {t.done}
            </button>
          </div>
        </>
      )}
    </Modal>
  )
}
