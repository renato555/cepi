import { useId, useState } from 'react'
import {
  inviteToHousehold,
  removeMember,
  SignedOutError,
  withdrawInvitation,
  type Household as HouseholdData,
  type Invitation,
} from './api'
import ConfirmDialog from './ConfirmDialog'
import { Invitations, WhatMembersSee } from './Invitations'

type Member = HouseholdData['members'][number]

type Props = {
  household: HouseholdData
  onChange: (household: HouseholdData) => void
  /** Those for the user. */
  invitations: Invitation[]
}

/** In Settings: who is in the user's household, inviting someone, and leaving. */
export default function Household({ household, onChange, invitations }: Props) {
  const emailId = useId()
  const [email, setEmail] = useState('')
  const [asking, setAsking] = useState<Member | null>(null)
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)
  const alone = household.members.length === 1

  // Stays on the page even when signed out: the preferences may have unsaved changes.
  const signedOut = () => setProblem('You have been signed out. Sign in again and try once more.')

  /** Makes one change and shows the household after it. Returns whether it worked. */
  async function run(change: () => Promise<HouseholdData>): Promise<boolean> {
    setBusy(true)
    setProblem(null)
    try {
      onChange(await change())
      return true
    } catch (error) {
      if (error instanceof SignedOutError) signedOut()
      else setProblem(error instanceof Error ? error.message : String(error))
      return false
    } finally {
      setBusy(false)
      setAsking(null)
    }
  }

  return (
    <section aria-labelledby="household-heading">
      <h2 id="household-heading">Household</h2>
      <Invitations invitations={invitations} onJoined={onChange} onSignedOut={signedOut} />
      {!alone && (
        <ul className="apps" aria-label="Members">
          {household.members.map((member) => (
            <li key={member.id}>
              <div>
                <strong>{member.name}</strong>
                {member.me && ' (you)'}
              </div>
              <button
                type="button"
                aria-label={member.me ? 'Leave the household' : `Remove ${member.name}`}
                disabled={busy}
                onClick={() => setAsking(member)}
              >
                {member.me ? 'Leave' : 'Remove'}
              </button>
            </li>
          ))}
        </ul>
      )}
      <p>{alone ? 'Do you cook with someone? Invite them to your household.' : 'Invite someone else:'}</p>
      <details>
        <summary>What a household shares</summary>
        <WhatMembersSee />
      </details>
      <form
        className="invite"
        noValidate
        onSubmit={async (event) => {
          event.preventDefault()
          if (await run(() => inviteToHousehold(email))) setEmail('')
        }}
      >
        <div className="field">
          <label htmlFor={emailId}>Email address</label>
          <input
            id={emailId}
            type="email"
            autoComplete="off"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
          />
        </div>
        <button type="submit" disabled={busy || email.trim() === ''}>
          Invite
        </button>
      </form>
      {problem && (
        <p role="alert" className="problem">
          {problem}
        </p>
      )}
      {household.invitations.length > 0 && (
        <>
          <ul className="apps" aria-label="Open invitations">
            {household.invitations.map((invitation) => (
              <li key={invitation.id}>
                <div>
                  {invitation.email}
                  <p className="hint">Invited by {invitation.invited_by}, not answered yet</p>
                </div>
                <button
                  type="button"
                  aria-label={`Withdraw the invitation for ${invitation.email}`}
                  disabled={busy}
                  onClick={() => void run(() => withdrawInvitation(invitation.id))}
                >
                  Withdraw
                </button>
              </li>
            ))}
          </ul>
          <p className="hint">
            They see the invitation when they sign in to CEPI with this Google address. CEPI doesn't write to them, so
            tell them yourself.
          </p>
        </>
      )}
      {asking && (
        <ConfirmDialog
          title={asking.me ? 'Leave the household?' : `Remove ${asking.name} from the household?`}
          confirm={asking.me ? 'Leave' : 'Remove'}
          cancel="Cancel"
          busy={busy}
          onConfirm={() => void run(() => removeMember(asking.id))}
          onCancel={() => setAsking(null)}
        >
          {asking.me ? (
            <p>
              You and the others won't see each other's recipes and preferences any more. Your own recipes and the
              copies you saved stay yours. The meal plan and the groceries stay with the others: you and
              your Claude start with empty ones.
            </p>
          ) : (
            <p>
              {asking.name} and the rest of you won't see each other's recipes and preferences any more. Everyone keeps
              their own recipes and the copies they saved. The meal plan and the groceries stay with you:{' '}
              {asking.name} starts with empty ones.
            </p>
          )}
        </ConfirmDialog>
      )}
    </section>
  )
}
