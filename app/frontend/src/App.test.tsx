import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import App from './App'
import type { User } from './api'

const ana: User = {
  id: '6f1c2a51-0000-4000-8000-000000000001',
  email: 'ana@example.com',
  name: 'Ana Kovač',
  picture_url: 'https://lh3.googleusercontent.com/a/ana',
}

/** Answers /api/me with `me` (null → 401) and records every request. */
function fakeApi(me: User | null) {
  let current = me
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    if (url === '/api/me') {
      return current ? Response.json(current) : Response.json({ detail: 'Not signed in' }, { status: 401 })
    }
    if (url === '/api/auth/logout' && init?.method === 'POST') {
      current = null
      return new Response(null, { status: 204 })
    }
    return new Response(null, { status: 404 })
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

beforeEach(() => window.history.replaceState(null, '', '/'))
afterEach(() => vi.unstubAllGlobals())

test('signed out: shows the landing page with Sign in with Google', async () => {
  fakeApi(null)
  render(<App />)
  const link = await screen.findByRole('link', { name: 'Sign in with Google' })
  expect(link).toHaveAttribute('href', '/api/auth/google/login')
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Sign out' })).not.toBeInTheDocument()
})

test('signed out after a refused sign-in: explains why and cleans the URL', async () => {
  window.history.replaceState(null, '', '/?auth_error=not_invited')
  fakeApi(null)
  render(<App />)
  expect(await screen.findByRole('alert')).toHaveTextContent('CEPI is invite-only for now')
  expect(screen.getByRole('link', { name: 'Sign in with Google' })).toBeInTheDocument()
  expect(window.location.search).toBe('')
})

test('an unknown sign-in error code still gets a message', async () => {
  window.history.replaceState(null, '', '/?auth_error=something_new')
  fakeApi(null)
  render(<App />)
  expect(await screen.findByRole('alert')).toHaveTextContent('Sign-in failed')
})

test('signed in: header with name, avatar and Sign out above the empty gallery', async () => {
  fakeApi(ana)
  render(<App />)
  expect(await screen.findByText('Ana Kovač')).toBeInTheDocument()
  const avatar = document.querySelector('img.avatar')
  expect(avatar).toHaveAttribute('src', ana.picture_url)
  expect(screen.getByRole('button', { name: 'Sign out' })).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: 'No recipes yet' })).toBeInTheDocument()
  expect(screen.queryByRole('link', { name: 'Sign in with Google' })).not.toBeInTheDocument()
})

test('signed in without a name or picture: falls back to the email and its initial', async () => {
  fakeApi({ ...ana, name: null, picture_url: null })
  render(<App />)
  expect(await screen.findByText('ana@example.com')).toBeInTheDocument()
  expect(screen.getByText('A')).toHaveClass('avatar-initial')
})

test('Sign out ends the session and returns to the landing page', async () => {
  const fetchMock = fakeApi(ana)
  render(<App />)
  fireEvent.click(await screen.findByRole('button', { name: 'Sign out' }))
  expect(await screen.findByRole('link', { name: 'Sign in with Google' })).toBeInTheDocument()
  expect(fetchMock).toHaveBeenCalledWith('/api/auth/logout', { method: 'POST' })
})

test('says so when the API is unreachable', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => new Response(null, { status: 502 })))
  render(<App />)
  expect(await screen.findByRole('alert')).toHaveTextContent('502')
})

test('waits for the session check before showing anything', async () => {
  let answer: (r: Response) => void = () => {}
  vi.stubGlobal('fetch', vi.fn(() => new Promise<Response>((resolve) => (answer = resolve))))
  const { container } = render(<App />)
  expect(container).toBeEmptyDOMElement()
  answer(new Response(null, { status: 401 }))
  await waitFor(() => expect(screen.getByRole('link', { name: 'Sign in with Google' })).toBeInTheDocument())
})
