import { fireEvent, screen } from '@testing-library/react'

/** Opens the menu with this name and returns what it offers. */
export async function openMenu(menu: string | RegExp) {
  fireEvent.click(await screen.findByRole('button', { name: menu }))
  return screen.getAllByRole('menuitem')
}

/** Opens a menu and chooses from it. */
export async function choose(menu: string | RegExp, item: string | RegExp) {
  await openMenu(menu)
  fireEvent.click(screen.getByRole('menuitem', { name: item }))
}
