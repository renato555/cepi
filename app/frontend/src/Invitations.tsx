import { useEffect, useState } from 'react'
import { Link, useLocation, useSearchParams } from 'react-router'
import {
  acceptInvitation,
  declineInvitation,
  fetchInvitations,
  SignedOutError,
  type Household,
  type Invitation,
} from './api'
import { useGroceries } from './groceries-store'
import Modal from './Modal'
import { describeProblem } from './problems'
import { useTexts } from './texts'

/** What being in a household means: whoever invites and whoever is invited read the same. */
export function WhatMembersSee() {
  const { household } = useTexts()
  return (
    <ul className="what-members-see">
      {household.whatMembersSee.map((each) => (
        <li key={each}>{each}</li>
      ))}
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
  const { invitation: texts } = useTexts()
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
            {texts.joined(joined.members.filter((m) => !m.me).map((m) => m.name))}
          </span>
          {pathname !== '/groceries' && <Link to="/groceries">{texts.seeGroceries}</Link>}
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
  const { invitation: texts } = useTexts()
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
          <span>{texts.invites(<strong>{invitation.invited_by}</strong>)}</span>
          <button type="button" className="button" onClick={() => setChosen(invitation)}>
            {texts.see}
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
  const t = useTexts()
  const { invitation: texts } = t
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<unknown>(null)
  const others = invitation.others.map((name) => name ?? texts.nameless)

  async function answer(send: () => Promise<Household | null>) {
    setBusy(true)
    setProblem(null)
    try {
      onAnswered(await send())
    } catch (error) {
      if (error instanceof SignedOutError) return onSignedOut()
      setBusy(false)
      setProblem(error)
    }
  }

  return (
    <Modal
      title={texts.title(invitation.invited_by)}
      className="invitation-dialog"
      busy={busy}
      onClose={onClose}
    >
      {others.length > 0 && <p>{texts.others(others)}</p>}
      <p className="notice">
        {texts.warning}
      </p>
      <WhatMembersSee />
      {problem !== null && (
        <p role="alert" className="problem">
          {describeProblem(t, problem, texts.gone)}
        </p>
      )}
      <div className="dialog-actions">
        <button type="button" disabled={busy} onClick={onClose}>
          {t.notNow}
        </button>
        <button
          type="button"
          disabled={busy}
          onClick={() => void answer(async () => (await declineInvitation(invitation.id), null))}
        >
          {texts.decline}
        </button>
        <button
          type="button"
          className="button"
          disabled={busy}
          onClick={() => void answer(() => acceptInvitation(invitation.id))}
        >
          {texts.accept}
        </button>
      </div>
    </Modal>
  )
}
