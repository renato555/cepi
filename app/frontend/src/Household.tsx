import { useState } from 'react'
import { cancelHouseholdLink, removeMember, withdrawInvitation, type Household } from './api'
import ConfirmDialog from './ConfirmDialog'
import { shortDate } from './dates'
import { useGroceries } from './groceries-store'
import type { HouseholdChanges } from './household-changes'

type Member = Household['members'][number]

type ListProps = { household: Household; changes: HouseholdChanges }

/** Everyone in the household, with a button to leave or to remove them, which asks first. */
export function MemberList({ household, changes, onLeft }: ListProps & { onLeft: () => void }) {
  const { busy, run } = changes
  const [groceries] = useGroceries()
  const [asking, setAsking] = useState<Member | null>(null)
  const alone = household.members.length === 1

  async function remove(member: Member) {
    const worked = await run(() => removeMember(member.id))
    setAsking(null)
    if (!worked || !member.me) return
    void groceries.startOver()
    onLeft()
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
        They see the invitation when they are signed in to CEPI with this Google address.
      </p>
    </>
  )
}

/** The unused links into the household, and cancelling them. */
export function HouseholdLinks({ household, changes: { busy, run } }: ListProps) {
  if (household.links.length === 0) return null
  return (
    <ul className="apps" aria-label="Unused invite links">
      {household.links.map(({ id, made_by, created_at, expires_at }) => (
        <li key={id}>
          <div>
            Invite link
            <p className="hint">
              Made by {made_by} on {shortDate(created_at)}, works until {shortDate(expires_at)}
            </p>
          </div>
          <button
            type="button"
            aria-label={`Cancel the invite link made on ${shortDate(created_at)}`}
            disabled={busy}
            onClick={() => void run(() => cancelHouseholdLink(id))}
          >
            Cancel
          </button>
        </li>
      ))}
    </ul>
  )
}
