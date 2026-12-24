import { useEffect, useId, useState } from 'react'
import { Link } from 'react-router'
import { fetchPublic, PUBLIC_LIST, publicPage, type PublicCard } from './api'
import { Card } from './RecipeGrid'
import { useTexts } from './texts'

const SHOWN = 4

type Props = { title: string }

/** A few of the public recipes; nothing while there are none. */
export default function PublicSample({ title }: Props) {
  const t = useTexts()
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
      <ul className="recipe-grid">
        {recipes.slice(0, SHOWN).map((recipe) => (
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
