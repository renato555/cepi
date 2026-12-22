import { useEffect, useState } from 'react'
import { fetchRecipes } from './api'

/** The photos of the household's recipes by the recipes' ids, for pages that only have the ids. */
export function useRecipePhotos(): Record<string, string> {
  const [photos, setPhotos] = useState<Record<string, string>>({})
  useEffect(() => {
    let active = true
    // Without them, meals just have no photo.
    fetchRecipes().then(
      (recipes) =>
        active && setPhotos(Object.fromEntries(recipes.flatMap((r) => (r.image_url ? [[r.id, r.image_url]] : [])))),
      () => {},
    )
    return () => {
      active = false
    }
  }, [])
  return photos
}
