import { Link, NavLink } from 'react-router'
import { HOME_PAGE, type User } from './api'
import Avatar from './Avatar'
import Brand from './Brand'
import Icon, { type IconName } from './Icon'
import Menu from './Menu'
import { useTexts } from './texts'

const PAGES: { to: string; name: 'recipes' | 'groceriesPage'; icon: IconName }[] = [
  { to: '/recipes', name: 'recipes', icon: 'recipes' },
  { to: '/groceries', name: 'groceriesPage', icon: 'groceries' },
]

type Props = { user: User; onSignOut: () => void }

export default function Header({ user, onSignOut }: Props) {
  const t = useTexts()
  const displayName = user.name || user.email
  return (
    <header className="site-header">
      <Link className="brand" to={HOME_PAGE}>
        <Brand />
      </Link>
      {/* On a phone these are at the bottom, under the thumb (CSS). */}
      <nav className="site-nav" aria-label={t.pages}>
        {PAGES.map(({ to, name, icon }) => (
          <NavLink key={to} to={to}>
            <Icon name={icon} />
            <span>{t[name]}</span>
          </NavLink>
        ))}
      </nav>
      <Menu
        className="account"
        items={[
          { label: t.settingsPage, icon: 'settings', to: '/settings' },
          { label: t.signOut, icon: 'leave', onSelect: onSignOut },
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
