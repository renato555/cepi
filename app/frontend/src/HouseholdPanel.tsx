import { useState } from 'react'
import type { Household } from './api'
import AddMember from './AddMember'
import Avatar from './Avatar'
import { HouseholdLinks, MemberList, OpenInvitations } from './Household'
import { useHouseholdChanges } from './household-changes'
import Icon from './Icon'
import { WhatMembersSee } from './Invitations'
import Modal from './Modal'
import { listOf } from './names'

/** How many circles fit next to the button. */
const MAX_CIRCLES = 4

type Props = {
  household: Household
  onChange: (household: Household) => void
  /** The user left; the groceries are others now. */
  onLeft: () => void
  onSignedOut: () => void
}

/** On the groceries: who shares them, and adding someone. */
export default function HouseholdPanel({ household, onChange, onLeft, onSignedOut }: Props) {
  const [open, setOpen] = useState<'household' | 'add' | null>(null)
  const [title, text] = describe(household)
  const close = () => setOpen(null)

  return (
    <section className="household-panel" aria-label="Who shares this list">
      <div className="household-row">
        <button type="button" className="circles" aria-label="Your household" onClick={() => setOpen('household')}>
          <Circles household={household} />
        </button>
        <button type="button" className="button" onClick={() => setOpen('add')}>
          <Icon name="plus" />
          Add member
        </button>
      </div>
      <p className="household-title">{title}</p>
      <p>{text}</p>
      {open === 'household' && (
        <HouseholdDialog
          household={household}
          onChange={onChange}
          onLeft={onLeft}
          onSignedOut={onSignedOut}
          onAdd={() => setOpen('add')}
          onClose={close}
        />
      )}
      {open === 'add' && <AddMember onChange={onChange} onClose={close} onSignedOut={onSignedOut} />}
    </section>
  )
}

/** A line and a smaller one. */
function describe({ members, invitations, links }: Household): [string, string] {
  const others = members.filter((member) => !member.me).map((member) => member.name)
  if (others.length > 0) {
    return [
      `${listOf(['You', ...others])} share this list`,
      `What one of you changes, the ${others.length === 1 ? 'other sees' : 'others see'}.`,
    ]
  }
  if (invitations.length > 0) {
    const more = invitations.length > 1 ? ` and ${invitations.length - 1} more` : ''
    return [`Waiting for ${invitations[0].email}${more}`, 'You share the list as soon as they accept.']
  }
  if (links.length > 0) {
    const title = links.length === 1 ? "Your invite link isn't used yet" : `${links.length} invite links aren't used yet`
    return [title, 'You share the list as soon as they join.']
  }
  return ['Only you see this list', 'Shop with someone? Add them and tick it off together.']
}

/** The members, then the ones who are invited, by address or by a link. */
function Circles({ household: { members, invitations, links } }: { household: Household }) {
  const circles = [
    ...members.map(({ id, name, picture_url }) => <Avatar key={id} name={name} picture={picture_url} />),
    ...invitations.map(({ id, email }) => (
      <span key={id} className="avatar avatar-initial avatar-invited" aria-hidden="true">
        {email.charAt(0).toUpperCase()}
      </span>
    )),
    ...links.map(({ id }) => (
      <span key={id} className="avatar avatar-initial avatar-invited" aria-hidden="true">
        <Icon name="clock" />
      </span>
    )),
  ]
  if (circles.length <= MAX_CIRCLES) return circles
  const shown = MAX_CIRCLES - 1
  return (
    <>
      {circles.slice(0, shown)}
      <span className="avatar avatar-initial avatar-more" aria-hidden="true">
        +{circles.length - shown}
      </span>
    </>
  )
}

type DialogProps = Props & { onAdd: () => void; onClose: () => void }

function HouseholdDialog({ household, onChange, onLeft, onSignedOut, onAdd, onClose }: DialogProps) {
  const changes = useHouseholdChanges(onChange, onSignedOut)
  return (
    <Modal title="Your household" className="household-dialog" busy={changes.busy} onClose={onClose}>
      <MemberList household={household} changes={changes} onLeft={onLeft} />
      {changes.problem && (
        <p role="alert" className="problem">
          {changes.problem}
        </p>
      )}
      <OpenInvitations household={household} changes={changes} />
      <HouseholdLinks household={household} changes={changes} />
      <details>
        <summary>What a household shares</summary>
        <WhatMembersSee />
      </details>
      <div className="dialog-actions">
        <button type="button" className="button" disabled={changes.busy} onClick={onAdd}>
          <Icon name="plus" />
          Add member
        </button>
      </div>
    </Modal>
  )
}
