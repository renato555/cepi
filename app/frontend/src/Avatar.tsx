type Props = { name: string; picture: string | null }

/** Someone's Google picture, or the first letter of their name. The name itself is said next to it. */
export default function Avatar({ name, picture }: Props) {
  // Google's avatar URLs refuse some requests that send a Referer.
  if (picture) return <img className="avatar" src={picture} alt="" referrerPolicy="no-referrer" />
  return (
    <span className="avatar avatar-initial" aria-hidden="true">
      {name.charAt(0).toUpperCase()}
    </span>
  )
}
