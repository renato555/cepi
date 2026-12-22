import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { useState } from 'react'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import Combobox from './Combobox'
import DayField from './DayField'
import Gallery from './Gallery'
import Landing from './Landing'
import Menu from './Menu'
import { openMenu } from './test-menu'

const key = (name: string) => fireEvent.keyDown(document.activeElement!, { key: name })

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'], now: new Date(2026, 11, 22, 12) })
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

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

function Day() {
  const [day, setDay] = useState('2026-12-31')
  return <DayField id="day" value={day} onChange={setDay} />
}

test('a day is chosen in the calendar, across months and with the keyboard', async () => {
  render(<Day />)
  fireEvent.click(screen.getByRole('button', { name: 'Open the calendar' }))
  const calendar = within(screen.getByRole('group', { name: 'Calendar' }))
  const last = calendar.getByRole('button', { name: /Thursday 31 December/ })
  expect(last).toHaveAttribute('aria-pressed', 'true')
  expect(calendar.getByRole('button', { name: /Tuesday 22 December/ })).toHaveAttribute('aria-current', 'date')
  last.focus()
  key('ArrowRight')
  expect(calendar.getByText('January 2027')).toBeInTheDocument()
  await waitFor(() => expect(document.activeElement).toHaveAccessibleName(/Friday, 1 January/))
  fireEvent.click(document.activeElement!)
  expect(screen.getByLabelText('Day')).toHaveValue('2027-01-01')
  expect(screen.queryByRole('group', { name: 'Calendar' })).not.toBeInTheDocument()
})

test('the recipes can be searched', async () => {
  const card = (title: string, description: string) => ({ id: title, address: title, title, description, mine: true })
  vi.stubGlobal('fetch', async (url: string) =>
    Response.json(url === '/api/recipes' ? [card('Stew', 'With beans'), card('Curry', 'Hot')] : []),
  )
  render(
    <MemoryRouter>
      <Gallery onSignedOut={() => {}} />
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

test('the landing page shows the dish of each day', () => {
  render(<Landing error={null} />)
  expect(screen.getByRole('status')).toHaveTextContent('Tuesday: Shakshuka with feta 25 min')
  fireEvent.click(screen.getByRole('button', { name: /^Friday/ }))
  expect(screen.getByRole('button', { name: /^Friday/ })).toHaveAttribute('aria-pressed', 'true')
  expect(screen.getByRole('status')).toHaveTextContent('Friday: Salmon with orange and fennel')
})

test('the film loads and plays only when asked, and then has controls', () => {
  const play = vi.spyOn(HTMLMediaElement.prototype, 'play').mockResolvedValue()
  render(<Landing error={null} />)
  const film = screen.getByLabelText(/^Film:/)
  expect(film).toHaveAttribute('preload', 'none')
  expect(film).not.toHaveAttribute('controls')
  expect(play).not.toHaveBeenCalled()
  fireEvent.click(screen.getByRole('button', { name: 'Watch with sound' }))
  expect(play).toHaveBeenCalledOnce()
  expect(film).toHaveAttribute('controls')
  expect(film).toHaveFocus()
  expect(screen.queryByRole('button', { name: 'Watch with sound' })).not.toBeInTheDocument()
  play.mockRestore()
})
