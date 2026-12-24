import { useState } from 'react'
import { cancelHouseholdLink, removeMember, withdrawInvitation, type Household } from './api'
import ConfirmDialog from './ConfirmDialog'
import { useGroceries } from './groceries-store'
import type { HouseholdChanges } from './household-changes'
import { useTexts } from './texts'

type Member = Household['members'][number]

type ListProps = { household: Household; changes: HouseholdChanges }

/** Everyone in the household, with a button to leave or to remove them, which asks first. */
export function MemberList({ household, changes, onLeft }: ListProps & { onLeft: () => void }) {
  const t = useTexts()
  const { household: texts } = t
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
      <ul className="apps" aria-label={texts.members}>
        {household.members.map((member) => (
          <li key={member.id}>
            <div>
              <strong>{member.name}</strong>
              {member.me && ` ${texts.you}`}
            </div>
            {!alone && (
              <button
                type="button"
                aria-label={member.me ? texts.leaveLabel : texts.removeLabel(member.name)}
                disabled={busy}
                onClick={() => setAsking(member)}
              >
                {member.me ? texts.leave : t.remove}
              </button>
            )}
          </li>
        ))}
      </ul>
      {asking && (
        <ConfirmDialog
          title={asking.me ? texts.leaveTitle : texts.removeTitle(asking.name)}
          confirm={asking.me ? texts.leave : t.remove}
          cancel={t.cancel}
          busy={busy}
          onConfirm={() => void remove(asking)}
          onCancel={() => setAsking(null)}
        >
          <p>{asking.me ? texts.leaveText : texts.removeText(asking.name)}</p>
        </ConfirmDialog>
      )}
    </>
  )
}

/** Those the household has sent, and taking them back. */
export function OpenInvitations({ household, changes: { busy, run } }: ListProps) {
  const { household: texts } = useTexts()
  if (household.invitations.length === 0) return null
  return (
    <>
      <ul className="apps" aria-label={texts.invitations}>
        {household.invitations.map((invitation) => (
          <li key={invitation.id}>
            <div>
              {invitation.email}
              <p className="hint">{texts.invitedBy(invitation.invited_by)}</p>
            </div>
            <button
              type="button"
              aria-label={texts.withdrawLabel(invitation.email)}
              disabled={busy}
              onClick={() => void run(() => withdrawInvitation(invitation.id))}
            >
              {texts.withdraw}
            </button>
          </li>
        ))}
      </ul>
      <p className="hint">{texts.invitationsHint}</p>
    </>
  )
}

/** The unused links into the household, and cancelling them. */
export function HouseholdLinks({ household, changes: { busy, run } }: ListProps) {
  const { household: texts } = useTexts()
  if (household.links.length === 0) return null
  return (
    <ul className="apps" aria-label={texts.links}>
      {household.links.map(({ id, made_by, created_at, expires_at }) => (
        <li key={id}>
          <div>
            {texts.linkName}
            <p className="hint">{texts.linkFrom(made_by, created_at, expires_at)}</p>
          </div>
          <button
            type="button"
            aria-label={texts.cancelLinkLabel(created_at)}
            disabled={busy}
            onClick={() => void run(() => cancelHouseholdLink(id))}
          >
            {texts.cancelLink}
          </button>
        </li>
      ))}
    </ul>
  )
}
