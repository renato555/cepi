import { Link, NavLink } from 'react-router'
import type { User } from './api'
import Avatar from './Avatar'
import Brand from './Brand'
import Icon, { type IconName } from './Icon'
import Menu from './Menu'

const PAGES: { to: string; name: string; icon: IconName }[] = [
  { to: '/recipes', name: 'Recipes', icon: 'recipes' },
  { to: '/groceries', name: 'Groceries', icon: 'groceries' },
]

type Props = { user: User; onSignOut: () => void }

export default function Header({ user, onSignOut }: Props) {
  const displayName = user.name || user.email
  return (
    <header className="site-header">
      <Link className="brand" to="/">
        <Brand />
      </Link>
      {/* On a phone these are at the bottom, under the thumb (CSS). */}
      <nav className="site-nav" aria-label="Pages">
        {PAGES.map(({ to, name, icon }) => (
          <NavLink key={to} to={to}>
            <Icon name={icon} />
            <span>{name}</span>
          </NavLink>
        ))}
      </nav>
      <Menu
        className="account"
        items={[
          { label: 'Settings', icon: 'settings', to: '/settings' },
          { label: 'Sign out', icon: 'leave', onSelect: onSignOut },
        ]}
        heading={user.name && <p className="menu-heading">{user.email}</p>}
      >
        <Avatar name={displayName} picture={user.picture_url} />
        <span className="account-name">{displayName}</span>
        <Icon name="open" />
      </Menu>
    </header>
  )
}
