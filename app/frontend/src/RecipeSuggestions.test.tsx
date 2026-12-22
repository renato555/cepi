import { fireEvent, render, screen } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import RecipeSuggestions, { type SuggestedRecipe } from './RecipeSuggestions'

const PIE: SuggestedRecipe = {
  id: 'pie', title: 'Leek Pie', image_url: '/pie.jpg', mine: false, owner_name: 'Ana', total_time: '1 hr',
}
const TOAST: SuggestedRecipe = { id: 'toast', title: 'Toast', image_url: null, mine: true, owner_name: 'Ben' }

test('each recipe has its photo or an empty plate, its title, and its time when known', () => {
  const onChoose = vi.fn()
  render(<RecipeSuggestions label="Recipes for lunch" recipes={[PIE, TOAST]} onChoose={onChoose} />)
  expect(screen.getByRole('group', { name: 'Recipes for lunch' })).toBeInTheDocument()
  // The picture says nothing that the title doesn't.
  const pie = screen.getByRole('button', { name: 'Leek Pie 1 hr · From Ana' })
  const toast = screen.getByRole('button', { name: 'Toast' })
  expect(pie.querySelector('img')).toHaveAttribute('src', '/pie.jpg')
  expect(toast.querySelector('img')).toBeNull()
  expect(toast.querySelector('.photo-placeholder')).toBeInTheDocument()
  fireEvent.click(toast)
  expect(onChoose).toHaveBeenCalledExactlyOnceWith(TOAST)
})

test('without recipes there is no list', () => {
  const { container } = render(<RecipeSuggestions label="Recipes" recipes={[]} onChoose={() => {}} />)
  expect(container).toBeEmptyDOMElement()
})
