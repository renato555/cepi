import { useId, useState } from 'react'
import {
  inviteToHousehold,
  removeMember,
  withdrawInvitation,
  type Household as HouseholdData,
  type Invitation,
} from './api'
import ConfirmDialog from './ConfirmDialog'
import { useGroceries } from './groceries-store'
import { SIGNED_OUT, useHouseholdChanges, type HouseholdChanges } from './household-changes'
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
  // Stays on the page even when signed out: the preferences may have unsaved changes.
  const [signedOut, setSignedOut] = useState(false)
  const changes = useHouseholdChanges(onChange)
  const { busy, run } = changes
  const problem = changes.problem ?? (signedOut ? SIGNED_OUT : null)
  const alone = household.members.length === 1

  return (
    <section aria-labelledby="household-heading">
      <h2 id="household-heading">Household</h2>
      <Invitations invitations={invitations} onJoined={onChange} onSignedOut={() => setSignedOut(true)} />
      {!alone && <MemberList household={household} changes={changes} />}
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
      <OpenInvitations household={household} changes={changes} />
    </section>
  )
}

type ListProps = { household: HouseholdData; changes: HouseholdChanges }

/** Everyone in the household, with a button to leave or to remove them, which asks first. */
export function MemberList({ household, changes, onLeft }: ListProps & { onLeft?: () => void }) {
  const { busy, run } = changes
  const [groceries] = useGroceries()
  const [asking, setAsking] = useState<Member | null>(null)
  const alone = household.members.length === 1

  async function remove(member: Member) {
    const worked = await run(() => removeMember(member.id))
    setAsking(null)
    if (!worked || !member.me) return
    void groceries.startOver()
    onLeft?.()
  }

  return (
    <>
      <ul className="apps" aria-label="Members">
        {household.members.map((member) => (
          <li key={member.id}>
            <div>
              <strong>{member.name}</strong>
              {member.me && ' (you)'}
            </div>
            {!alone && (
              <button
                type="button"
                aria-label={member.me ? 'Leave the household' : `Remove ${member.name}`}
                disabled={busy}
                onClick={() => setAsking(member)}
              >
                {member.me ? 'Leave' : 'Remove'}
              </button>
            )}
          </li>
        ))}
      </ul>
      {asking && (
        <ConfirmDialog
          title={asking.me ? 'Leave the household?' : `Remove ${asking.name} from the household?`}
          confirm={asking.me ? 'Leave' : 'Remove'}
          cancel="Cancel"
          busy={busy}
          onConfirm={() => void remove(asking)}
          onCancel={() => setAsking(null)}
        >
          {asking.me ? (
            <p>
              You and the others won't see each other's recipes and preferences any more. Your own recipes and the
              copies you saved stay yours. The groceries stay with the others: you and
              your Claude start with empty ones.
            </p>
          ) : (
            <p>
              {asking.name} and the rest of you won't see each other's recipes and preferences any more. Everyone keeps
              their own recipes and the copies they saved. The groceries stay with you:{' '}
              {asking.name} starts with empty ones.
            </p>
          )}
        </ConfirmDialog>
      )}
    </>
  )
}

/** Those the household has sent, and taking them back. */
export function OpenInvitations({ household, changes: { busy, run } }: ListProps) {
  if (household.invitations.length === 0) return null
  return (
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
  )
}
