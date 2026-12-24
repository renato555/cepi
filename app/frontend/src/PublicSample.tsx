import { useEffect, useId, useState } from 'react'
import { Link } from 'react-router'
import { fetchPublic, PUBLIC_LIST, publicPage, type PublicCard } from './api'
import { useLanguage } from './language'
import { byLanguage } from './recipe-filters'
import { Card } from './RecipeGrid'
import { useTexts } from './texts'

const SHOWN = 4

type Props = { title: string; lead?: string }

/** A few of the public recipes; nothing while there are none. */
export default function PublicSample({ title, lead }: Props) {
  const t = useTexts()
  const language = useLanguage()
  const headingId = useId()
  const [recipes, setRecipes] = useState<PublicCard[]>([])

  useEffect(() => {
    let current = true
    // The page is complete without them.
    fetchPublic()
      .then((found) => current && setRecipes(found))
      .catch(() => {})
    return () => {
      current = false
    }
  }, [])

  if (recipes.length === 0) return null
  return (
    <section className="public-sample" aria-labelledby={headingId}>
      <h2 id={headingId}>{title}</h2>
      {lead && <p className="page-lead">{lead}</p>}
      <ul className="recipe-grid">
        {byLanguage(recipes, language).slice(0, SHOWN).map((recipe) => (
          <li key={recipe.address}>
            <Card recipe={recipe} to={publicPage(recipe.address)} from="sample" />
          </li>
        ))}
      </ul>
      <Link className="button-quiet" to={PUBLIC_LIST}>
        {t.gallery.allPublic}
      </Link>
    </section>
  )
}
