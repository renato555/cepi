import { act, fireEvent, render, screen } from '@testing-library/react'
import { useState } from 'react'
import { MemoryRouter } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'
import Combobox from './Combobox'
import Gallery from './Gallery'
import { GroceriesContext, GroceriesStore } from './groceries-store'
import Landing from './Landing'
import Menu from './Menu'
import { openMenu } from './test-menu'

const key = (name: string) => fireEvent.keyDown(document.activeElement!, { key: name })

afterEach(() => vi.unstubAllGlobals())

test('a menu works with the keyboard and gives the focus back', async () => {
  const onSelect = vi.fn()
  const items = [
    { label: 'Edit', icon: 'edit' as const, onSelect: () => {} },
    { label: 'Delete', icon: 'trash' as const, onSelect },
  ]
  render(<Menu label="More" items={items} />)
  const button = screen.getByRole('button', { name: 'More' })
  const [edit, remove] = await openMenu('More')
  expect(button).toHaveAttribute('aria-expanded', 'true')
  expect(edit).toHaveFocus()
  key('ArrowDown')
  expect(remove).toHaveFocus()
  key('ArrowDown')
  expect(edit).toHaveFocus()
  key('Escape')
  expect(screen.queryByRole('menu')).not.toBeInTheDocument()
  expect(button).toHaveFocus()

  fireEvent.click((await openMenu('More'))[1])
  expect(onSelect).toHaveBeenCalledOnce()
  expect(screen.queryByRole('menu')).not.toBeInTheDocument()

  await openMenu('More')
  fireEvent.pointerDown(document.body)
  expect(screen.queryByRole('menu')).not.toBeInTheDocument()
})

function Item() {
  const [value, setValue] = useState('')
  return <Combobox aria-label="Item" value={value} suggestions={['red onion', 'onion', 'rice']} onChange={setValue} />
}

test('a combobox suggests what matches, what starts with it first, and takes anything else', () => {
  render(<Item />)
  const field = screen.getByRole('combobox', { name: 'Item' })
  field.focus()
  expect(screen.queryByRole('listbox')).not.toBeInTheDocument()
  fireEvent.change(field, { target: { value: 'on' } })
  expect(screen.getAllByRole('option').map((each) => each.textContent)).toEqual(['onion', 'red onion'])
  key('ArrowDown')
  expect(field).toHaveAttribute('aria-activedescendant', screen.getByRole('option', { name: 'onion' }).id)
  key('Enter')
  expect(field).toHaveValue('onion')
  expect(screen.queryByRole('listbox')).not.toBeInTheDocument()

  fireEvent.change(field, { target: { value: 'saffron' } })
  expect(field).toHaveValue('saffron')
  expect(screen.queryByRole('option')).not.toBeInTheDocument()
})

test('a combobox can suggest at once, and is gone with the focus', () => {
  const Fruit = () => {
    const [value, setValue] = useState('')
    return <Combobox atOnce aria-label="Fruit" value={value} suggestions={['fig', 'plum']} onChange={setValue} />
  }
  render(<Fruit />)
  const field = screen.getByRole('combobox', { name: 'Fruit' })
  act(() => field.focus())
  expect(field).toHaveAttribute('aria-expanded', 'true')
  key('ArrowUp')
  expect(screen.getByRole('option', { name: 'plum' })).toHaveAttribute('aria-selected', 'true')
  key('Escape')
  expect(screen.queryByRole('listbox')).not.toBeInTheDocument()
  key('ArrowDown')
  expect(screen.getAllByRole('option')).toHaveLength(2)
  act(() => field.blur())
  expect(screen.queryByRole('listbox')).not.toBeInTheDocument()
})

test('the recipes can be searched', async () => {
  const card = (title: string, description: string) => ({ id: title, address: title, title, description, mine: true })
  vi.stubGlobal('fetch', async (url: string) =>
    Response.json(url === '/api/recipes' ? [card('Stew', 'With beans'), card('Curry', 'Hot')] : []),
  )
  render(
    <MemoryRouter>
      <GroceriesContext value={new GroceriesStore('ben')}>
        <Gallery onSignedOut={() => {}} />
      </GroceriesContext>
    </MemoryRouter>,
  )
  const search = await screen.findByLabelText('Find a recipe')
  fireEvent.change(search, { target: { value: 'BEAN' } })
  expect(screen.getAllByRole('article')).toHaveLength(1)
  expect(screen.getByRole('link', { name: 'Stew' })).toBeInTheDocument()
  expect(screen.getByText('1 recipe')).toBeInTheDocument()
  fireEvent.change(search, { target: { value: 'cake' } })
  expect(screen.getByText(/No recipe has “cake”/)).toBeInTheDocument()
})

test('the landing page shows the dish someone feels like', () => {
  render(
    <MemoryRouter>
      <Landing />
    </MemoryRouter>,
  )
  expect(screen.getByRole('status')).toHaveTextContent('Shakshuka with feta 25 min')
  fireEvent.click(screen.getByRole('button', { name: /^Orange/ }))
  expect(screen.getByRole('button', { name: /^Orange/ })).toHaveAttribute('aria-pressed', 'true')
  expect(screen.getByRole('status')).toHaveTextContent('Salmon with orange and fennel')
})

test('the film loads and plays only when asked, and then has controls', () => {
  const play = vi.spyOn(HTMLMediaElement.prototype, 'play').mockResolvedValue()
  render(
    <MemoryRouter>
      <Landing />
    </MemoryRouter>,
  )
  const film = screen.getByLabelText(/^Film:/)
  expect(film).toHaveAttribute('src', '/art/film-en.mp4')
  expect(film).toHaveAttribute('preload', 'none')
  expect(film).not.toHaveAttribute('controls')
  expect(play).not.toHaveBeenCalled()
  fireEvent.click(screen.getByRole('button', { name: 'Play with music' }))
  expect(play).toHaveBeenCalledOnce()
  expect(film).toHaveAttribute('controls')
  expect(film).toHaveFocus()
  expect(screen.queryByRole('button', { name: 'Play with music' })).not.toBeInTheDocument()
  play.mockRestore()
})
