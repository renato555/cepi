import { useEffect, useId, useRef, useState } from 'react'
import { Link } from 'react-router'
import {
  acceptInvitation,
  declineInvitation,
  fetchInvitations,
  NotFoundError,
  SignedOutError,
  type Household,
  type Invitation,
} from './api'

const LIST = new Intl.ListFormat('en-GB', { type: 'conjunction' })

/** "Ana", "Ana and Ben", "Ana, Ben and Cleo" */
const listOf = (names: string[]) => LIST.format(names)

/** What being in a household means: whoever invites and whoever is invited read the same. */
export function WhatMembersSee() {
  return (
    <ul className="what-members-see">
      <li>Everyone in a household sees all recipes of everyone in it, new ones too, and can save copies.</li>
      <li>Everyone's Claude can read the preferences of everyone in it: what they like and how they plan.</li>
      <li>
        Everyone in a household shares one meal plan and the groceries, and they and their Claudes can change them.
        Whoever joins uses the household's, and their own are deleted. Whoever leaves starts with empty ones.
      </li>
      <li>Everyone's recipes, preferences, food log and daily targets stay their own. Nobody else sees the last two.</li>
      <li>Only you can change your recipes and your preferences, and you can leave at any time.</li>
    </ul>
  )
}

type NoticeProps = {
  /** Called when the user is in another household now. */
  onJoined: () => void
  onSignedOut: () => void
}

/** Above the recipes: who invites the user to their household. */
export function InvitationNotice({ onJoined, onSignedOut }: NoticeProps) {
  const [invitations, setInvitations] = useState<Invitation[]>([])
  const [joined, setJoined] = useState<Household | null>(null)

  useEffect(() => {
    let active = true
    fetchInvitations()
      .then((loaded) => active && setInvitations(loaded))
      // The recipes are what this page is for; the list says when something is wrong.
      .catch(() => {})
    return () => {
      active = false
    }
  }, [])

  return (
    <>
      {joined && (
        <p role="status" className="invitation">
          <span>
            You are in a household with {listOf(joined.members.filter((m) => !m.me).map((m) => m.name))} now.
          </span>
          <Link to="/settings">Settings</Link>
        </p>
      )}
      <Invitations
        invitations={invitations}
        onJoined={(household) => {
          setJoined(household)
          onJoined()
        }}
        onSignedOut={onSignedOut}
      />
    </>
  )
}

type InvitationsProps = {
  /** As they were loaded; the ones the user answers go away here. */
  invitations: Invitation[]
  onJoined: (household: Household) => void
  onSignedOut: () => void
}

/** Each invitation with a button that opens it. */
export function Invitations({ invitations, onJoined, onSignedOut }: InvitationsProps) {
  const [answered, setAnswered] = useState<string[]>([])
  const [open, setOpen] = useState<Invitation | null>(null)
  const waiting = invitations.filter((invitation) => !answered.includes(invitation.id))

  function handleAnswered(invitation: Invitation, household: Household | null) {
    setAnswered((ids) => [...ids, invitation.id])
    setOpen(null)
    if (household) onJoined(household)
  }

  return (
    <>
      {waiting.map((invitation) => (
        <div key={invitation.id} className="invitation">
          <span>
            <strong>{invitation.invited_by}</strong> invites you to a household.
          </span>
          <button type="button" className="button" onClick={() => setOpen(invitation)}>
            See the invitation
          </button>
        </div>
      ))}
      {open && (
        <InvitationDialog
          invitation={open}
          onAnswered={(household) => handleAnswered(open, household)}
          onClose={() => setOpen(null)}
          onSignedOut={onSignedOut}
        />
      )}
    </>
  )
}

type DialogProps = {
  invitation: Invitation
  /** With the household the user is in now, or null when they declined. */
  onAnswered: (household: Household | null) => void
  onClose: () => void
  onSignedOut: () => void
}

/** Says what accepting means, before the user can. */
function InvitationDialog({ invitation, onAnswered, onClose, onSignedOut }: DialogProps) {
  const dialog = useRef<HTMLDialogElement>(null)
  const titleId = useId()
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)
  const others = invitation.others.map((name) => name ?? 'someone without a name')

  useEffect(() => {
    const element = dialog.current
    if (element && !element.open) element.showModal()
  }, [])

  async function answer(send: () => Promise<Household | null>) {
    setBusy(true)
    setProblem(null)
    try {
      onAnswered(await send())
    } catch (error) {
      if (error instanceof SignedOutError) return onSignedOut()
      setBusy(false)
      if (error instanceof NotFoundError) setProblem('This invitation is no longer there.')
      else setProblem(error instanceof Error ? error.message : String(error))
    }
  }

  return (
    <dialog
      ref={dialog}
      className="confirm-dialog invitation-dialog"
      aria-labelledby={titleId}
      onCancel={(event) => {
        event.preventDefault()
        if (!busy) onClose()
      }}
    >
      <h2 id={titleId}>Join {invitation.invited_by} in a household?</h2>
      {others.length > 0 && <p>Also in it: {listOf(others)}.</p>}
      <p className="notice">
        When you accept, your own meal plan and groceries are deleted, and you use the household's. This can't be undone.
        Your recipes, preferences, food log and daily targets stay.
      </p>
      <WhatMembersSee />
      {problem && (
        <p role="alert" className="problem">
          {problem}
        </p>
      )}
      <div className="dialog-actions">
        <button type="button" disabled={busy} onClick={onClose}>
          Not now
        </button>
        <button
          type="button"
          disabled={busy}
          onClick={() => void answer(async () => (await declineInvitation(invitation.id), null))}
        >
          Decline
        </button>
        <button
          type="button"
          className="button"
          disabled={busy}
          onClick={() => void answer(() => acceptInvitation(invitation.id))}
        >
          Accept
        </button>
      </div>
    </dialog>
  )
}
