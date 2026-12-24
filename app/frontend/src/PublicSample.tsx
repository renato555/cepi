import { useEffect, useId, useState } from 'react'
import { Link } from 'react-router'
import { fetchPublic, PUBLIC_LIST, publicPage, type PublicCard } from './api'
import { Card } from './RecipeGrid'

const SHOWN = 4

type Props = { title: string; lead?: string }

/** A few of the public recipes; nothing while there are none. */
export default function PublicSample({ title, lead }: Props) {
  const headingId = useId()
  const [recipes, setRecipes] = useState<PublicCard[]>([])

  useEffect(() => {
    let current = true
    // The page is complete without them.
    fetchPublic()
      .then((found) => current && setRecipes(found.slice(0, SHOWN)))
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
        {recipes.map((recipe) => (
          <li key={recipe.address}>
            <Card recipe={recipe} to={publicPage(recipe.address)} from="sample" />
          </li>
        ))}
      </ul>
      <Link className="button-quiet" to={PUBLIC_LIST}>
        See all public recipes
      </Link>
    </section>
  )
}
