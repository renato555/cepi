import { Link, NavLink } from 'react-router'
import type { User } from './api'

type Props = { user: User; onSignOut: () => void }

export default function Header({ user, onSignOut }: Props) {
  const displayName = user.name || user.email
  return (
    <header className="site-header">
      <Link className="brand" to="/">
        CEPI
      </Link>
      <nav className="site-nav" aria-label="Pages">
        <NavLink to="/" end>
          Recipes
        </NavLink>
        <NavLink to="/plan">Meal plan</NavLink>
        <NavLink to="/groceries">Groceries</NavLink>
        <NavLink to="/log">Food log</NavLink>
      </nav>
      <div className="account">
        <Link className="account-link" to="/settings" title="Settings">
          {user.picture_url ? (
            // Google's avatar URLs refuse some requests that send a Referer.
            <img className="avatar" src={user.picture_url} alt="" referrerPolicy="no-referrer" />
          ) : (
            <span className="avatar avatar-initial" aria-hidden="true">
              {displayName.charAt(0).toUpperCase()}
            </span>
          )}
          <span className="account-name">{displayName}</span>
        </Link>
        <button type="button" onClick={onSignOut}>
          Sign out
        </button>
      </div>
    </header>
  )
}
