import { useTexts } from './texts'

type Props = {
  /** Same-origin photo URL, or null for the placeholder. */
  url: string | null
  className?: string
  loading?: 'lazy' | 'eager'
  /** A photo is being made: a turning circle in its place. */
  making?: boolean
}

/**
 * A recipe's photo, or a neutral placeholder when it has none. The photo has an empty `alt`: the
 * recipe's title is always right next to it.
 */
export default function RecipePhoto({ url, className = '', loading = 'lazy', making = false }: Props) {
  const t = useTexts()
  const classes = `recipe-photo ${className}`.trim()
  if (url) return <img className={classes} src={url} alt="" loading={loading} />
  if (making) {
    return (
      <div className={`${classes} photo-placeholder`} role="img" aria-label={t.recipe.photoBeingMade}>
        <div className="spinner" />
      </div>
    )
  }
  return (
    <div className={`${classes} photo-placeholder`} role="img" aria-label={t.recipe.noPhoto}>
      <svg viewBox="0 0 24 24" aria-hidden="true">
        {/* A plate with a fork and knife. */}
        <circle cx="12" cy="12" r="6" />
        <circle cx="12" cy="12" r="3.5" />
        <path d="M3 4v5a1.5 1.5 0 0 0 3 0V4M4.5 9v11M21 4c-1.7 0-2.5 2-2.5 5v3H21m0-8v16" />
      </svg>
    </div>
  )
}
