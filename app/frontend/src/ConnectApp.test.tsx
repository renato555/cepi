import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'
import type { AskingApp, User } from './api'
import ConnectApp from './ConnectApp'

const ana: User = {
  id: '6f1c2a51-0000-4000-8000-000000000001',
  email: 'ana@example.com',
  name: 'Ana Kovač',
  picture_url: null,
}

const CLAUDE_CODE: AskingApp = { name: 'Claude Code', return_host: 'localhost', on_this_computer: true }

/** Answers the page's two requests; a number is a failure with that status. */
function fakeApi(asking: AskingApp | number, answer: { url: string } | number = { url: '#sent-back' }) {
  const reply = (body: object | number) =>
    typeof body === 'number' ? new Response(null, { status: body }) : Response.json(body)
  const fetchMock = vi.fn(async (_url: string, init?: RequestInit) => reply(init?.method === 'POST' ? answer : asking))
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

function renderPage(onSignedOut = () => {}) {
  render(
    <MemoryRouter initialEntries={['/connect?request=signed%2Brequest']}>
      <ConnectApp user={ana} onSignedOut={onSignedOut} />
    </MemoryRouter>,
  )
}

afterEach(() => {
  vi.unstubAllGlobals()
  window.location.hash = ''
})

test('says which app asks, for which account, what it may do and where it leads', async () => {
  const fetchMock = fakeApi(CLAUDE_CODE)
  renderPage()
  expect(await screen.findByRole('heading', { name: /“Claude Code”/ })).toBeInTheDocument()
  expect(fetchMock.mock.calls[0][0]).toBe('/api/connect?request=signed%2Brequest')
  expect(screen.getByText('ana@example.com')).toBeInTheDocument()
  expect(screen.getByText('localhost')).toBeInTheDocument()
  expect(screen.getByText('read, add and change your recipes')).toBeInTheDocument()
  expect(screen.getByText(/what is in your food log, and set your daily targets/)).toBeInTheDocument()
  expect(screen.getByText(/can't delete recipes/)).toBeInTheDocument()
  expect(screen.getByText(/Any app can call itself/)).toHaveTextContent('on this computer')
  expect(fetchMock).toHaveBeenCalledOnce() // nothing is allowed by opening the page
})

test('an app on a website: no word about this computer', async () => {
  fakeApi({ name: 'Claude', return_host: 'claude.ai', on_this_computer: false })
  renderPage()
  expect(await screen.findByText('claude.ai')).toBeInTheDocument()
  expect(screen.queryByText(/this computer/)).not.toBeInTheDocument()
})

test.each([
  ['Allow', true, 'Claude Code is allowed'],
  ['Cancel', false, 'Not connected'],
])('%s answers the app and goes back to it', async (button, allow, heading) => {
  const fetchMock = fakeApi(CLAUDE_CODE)
  renderPage()
  fireEvent.click(await screen.findByRole('button', { name: button }))
  expect(await screen.findByRole('heading', { name: heading })).toBeInTheDocument()
  expect(JSON.parse(String(fetchMock.mock.calls[1][1]!.body))).toEqual({ request: 'signed+request', allow })
  expect(window.location.hash).toBe('#sent-back')
  expect(screen.getByRole('link', { name: 'continue here' })).toHaveAttribute('href', '#sent-back')
})

test('a request that is too old or made up can only be started again', async () => {
  fakeApi(404)
  renderPage()
  expect(await screen.findByRole('heading', { name: 'This request is no longer valid' })).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Allow' })).not.toBeInTheDocument()
})

test('an answer that fails is shown and can be given again', async () => {
  fakeApi(CLAUDE_CODE, 500)
  renderPage()
  fireEvent.click(await screen.findByRole('button', { name: 'Allow' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('500')
  expect(screen.getByRole('button', { name: 'Allow' })).toBeEnabled()
  expect(window.location.hash).toBe('')
})

test('a session that has ended goes back to signing in', async () => {
  fakeApi(401)
  const onSignedOut = vi.fn()
  renderPage(onSignedOut)
  await waitFor(() => expect(onSignedOut).toHaveBeenCalledOnce())
})
