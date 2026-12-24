import { useEffect, useState } from 'react'
import { Link, useLocation, useSearchParams } from 'react-router'
import {
  acceptInvitation,
  declineInvitation,
  fetchInvitations,
  NotFoundError,
  SignedOutError,
  type Household,
  type Invitation,
} from './api'
import { useGroceries } from './groceries-store'
import Modal from './Modal'
import { listOf } from './names'

/** What being in a household means: whoever invites and whoever is invited read the same. */
export function WhatMembersSee() {
  return (
    <ul className="what-members-see">
      <li>Everyone in a household sees all recipes of everyone in it, new ones too, and can save copies.</li>
      <li>Everyone's Claude can read the preferences of everyone in it: what they like and how they cook.</li>
      <li>
        Everyone in a household shares the groceries, and they and their Claudes can change them.
        Whoever joins uses the household's, and their own are deleted. Whoever leaves starts with empty ones.
      </li>
      <li>Everyone's recipes and preferences stay their own: the others read them, but can't change them.</li>
      <li>Only you can change your recipes and your preferences, and you can leave at any time.</li>
    </ul>
  )
}

type NoticeProps = {
  /** Called with the household the user is in now. */
  onJoined: (household: Household) => void
  onSignedOut: () => void
}

/** Above the recipes and the groceries: who invites the user to their household. */
export function InvitationNotice({ onJoined, onSignedOut }: NoticeProps) {
  const { pathname } = useLocation()
  // Whoever comes from an invite link wants to answer this one.
  const asked = useSearchParams()[0].get('invitation')
  const [invitations, setInvitations] = useState<Invitation[]>([])
  const [joined, setJoined] = useState<Household | null>(null)

  useEffect(() => {
    let active = true
    const refresh = () => {
      if (document.visibilityState !== 'visible') return
      fetchInvitations()
        .then((loaded) => active && setInvitations(loaded))
        // The page is for something else, and says itself when something is wrong.
        .catch(() => {})
    }
    refresh()
    document.addEventListener('visibilitychange', refresh)
    window.addEventListener('online', refresh)
    return () => {
      active = false
      document.removeEventListener('visibilitychange', refresh)
      window.removeEventListener('online', refresh)
    }
  }, [])

  return (
    <>
      {joined && (
        <p role="status" className="invitation">
          <span>
            You are in a household with {listOf(joined.members.filter((m) => !m.me).map((m) => m.name))} now.
          </span>
          {pathname !== '/groceries' && <Link to="/groceries">See the groceries</Link>}
        </p>
      )}
      <Invitations
        invitations={invitations}
        asked={asked}
        onJoined={(household) => {
          setJoined(household)
          onJoined(household)
        }}
        onSignedOut={onSignedOut}
      />
    </>
  )
}

type InvitationsProps = {
  /** As they were loaded; the ones the user answers go away here. */
  invitations: Invitation[]
  /** The id of the one that is open at first. */
  asked: string | null
  onJoined: (household: Household) => void
  onSignedOut: () => void
}

/** Each invitation with a button that opens it. */
function Invitations({ invitations, asked, onJoined, onSignedOut }: InvitationsProps) {
  const [groceries] = useGroceries()
  const [answered, setAnswered] = useState<string[]>([])
  const [chosen, setChosen] = useState<Invitation | null>(null)
  const [seen, setSeen] = useState(false)
  const waiting = invitations.filter((invitation) => !answered.includes(invitation.id))
  const open = chosen ?? (seen ? undefined : waiting.find(({ id }) => id === asked))

  function close() {
    setChosen(null)
    setSeen(true)
  }

  function handleAnswered(invitation: Invitation, household: Household | null) {
    setAnswered((ids) => [...ids, invitation.id])
    close()
    if (!household) return
    void groceries.startOver()
    onJoined(household)
  }

  return (
    <>
      {waiting.map((invitation) => (
        <div key={invitation.id} className="invitation">
          <span>
            <strong>{invitation.invited_by}</strong> invites you to a household.
          </span>
          <button type="button" className="button" onClick={() => setChosen(invitation)}>
            See the invitation
          </button>
        </div>
      ))}
      {open && (
        <InvitationDialog
          invitation={open}
          onAnswered={(household) => handleAnswered(open, household)}
          onClose={close}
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
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)
  const others = invitation.others.map((name) => name ?? 'someone without a name')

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
    <Modal
      title={`Join ${invitation.invited_by} in a household?`}
      className="invitation-dialog"
      busy={busy}
      onClose={onClose}
    >
      {others.length > 0 && <p>Also in it: {listOf(others)}.</p>}
      <p className="notice">
        When you accept, your own groceries are deleted, and you use the household's. This can't be undone. Your
        usual items are added to the household's. Your recipes and preferences stay.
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
    </Modal>
  )
}
