import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { RouterProvider } from '@tanstack/react-router'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it } from 'vitest'
import { setUnauthorizedHandler } from '../api/client'
import type { User } from '../api/auth'
import { createAppRouter } from '../router'

const USERS: Record<string, User> = {
  'applicant@example.com': { id: '1', name: 'Aina Applicant', email: 'applicant@example.com', role: 'applicant' },
  'officer@example.com': { id: '2', name: 'Omar Officer', email: 'officer@example.com', role: 'officer' },
  'admin@example.com': { id: '3', name: 'Adam Admin', email: 'admin@example.com', role: 'administrator' },
}

// Simulated server-side session and request log.
let sessionUser: User | null = null
let loginCalls = 0
let loginMode: 'ok' | '401' | '423' = 'ok'
let meGate: Promise<void> | null = null

const server = setupServer(
  http.get('*/api/auth/me', async () => {
    if (meGate) await meGate
    return sessionUser
      ? HttpResponse.json(sessionUser)
      : HttpResponse.json({ detail: 'Not authenticated' }, { status: 401 })
  }),
  http.post('*/api/auth/login', async ({ request }) => {
    loginCalls += 1
    const body = (await request.json()) as { email: string }
    if (loginMode === '401') {
      return HttpResponse.json({ detail: 'Invalid email or password' }, { status: 401 })
    }
    if (loginMode === '423') {
      return HttpResponse.json(
        { detail: 'Account locked', locked_until: '2030-01-01T10:15:00Z' },
        { status: 423 },
      )
    }
    sessionUser = USERS[body.email]
    return HttpResponse.json(sessionUser)
  }),
  http.post('*/api/auth/logout', () => {
    sessionUser = null
    return new HttpResponse(null, { status: 204 })
  }),
  http.get('*/api/cases', () => HttpResponse.json([])),
  http.get('*/api/work-queue', () => HttpResponse.json([])),
)

const originalFetch = globalThis.fetch

beforeAll(() => {
  // jsdom does not implement scrollTo, which the router's scroll restoration calls.
  window.scrollTo = (() => {}) as typeof window.scrollTo
  // Node's fetch rejects relative URLs; resolve them against the jsdom origin.
  globalThis.fetch = ((input: RequestInfo | URL, init?: RequestInit) =>
    originalFetch(
      typeof input === 'string' && input.startsWith('/') ? `http://localhost${input}` : input,
      init,
    )) as typeof fetch
  server.listen({ onUnhandledRequest: 'error' })
})
afterAll(() => {
  server.close()
  globalThis.fetch = originalFetch
})
beforeEach(() => {
  sessionUser = null
  loginCalls = 0
  loginMode = 'ok'
  meGate = null
  window.history.replaceState({}, '', '/login')
})
afterEach(() => {
  server.resetHandlers()
  setUnauthorizedHandler(null)
  localStorage.clear()
  sessionStorage.clear()
})

function renderApp() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const router = createAppRouter(queryClient)
  render(
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  )
  return { router, queryClient }
}

async function fillAndSubmit(email: string, password: string) {
  const user = userEvent.setup()
  const emailInput = await screen.findByLabelText('Email')
  if (email) await user.type(emailInput, email)
  if (password) await user.type(screen.getByLabelText('Password'), password)
  await user.click(screen.getByRole('button', { name: 'Log in' }))
  return user
}

describe('login form validation', () => {
  it('shows required errors next to both fields and sends no request', async () => {
    renderApp()
    await fillAndSubmit('', '')
    const email = screen.getByLabelText('Email')
    const password = screen.getByLabelText('Password')
    expect(await screen.findByText('Email is required')).toBeInTheDocument()
    expect(email).toHaveAttribute('aria-describedby', 'email-error')
    expect(screen.getByText('Password is required')).toBeInTheDocument()
    expect(password).toHaveAttribute('aria-describedby', 'password-error')
    expect(loginCalls).toBe(0)
  })

  it('shows a malformed email error and sends no request', async () => {
    renderApp()
    await fillAndSubmit('not-an-email', 'secret-pass')
    expect(await screen.findByText('Enter a valid email address')).toBeInTheDocument()
    expect(screen.getByLabelText('Email')).toHaveAttribute('aria-invalid', 'true')
    expect(loginCalls).toBe(0)
  })

  it('shows only the password error when the email is valid', async () => {
    renderApp()
    await fillAndSubmit('applicant@example.com', '')
    expect(await screen.findByText('Password is required')).toBeInTheDocument()
    expect(screen.queryByText('Email is required')).not.toBeInTheDocument()
    expect(loginCalls).toBe(0)
  })
})

describe('login failures', () => {
  it('shows the generic message on 401', async () => {
    loginMode = '401'
    renderApp()
    await fillAndSubmit('applicant@example.com', 'wrong-pass')
    expect(await screen.findByTestId('form-error')).toHaveTextContent('Invalid email or password')
    expect(loginCalls).toBe(1)
  })

  it('shows the lock message on 423', async () => {
    loginMode = '423'
    renderApp()
    await fillAndSubmit('applicant@example.com', 'whatever')
    expect(await screen.findByTestId('form-error')).toHaveTextContent(/locked.*try again after/i)
  })
})

describe('role redirects and storage', () => {
  it.each([
    ['applicant@example.com', '/my-cases'],
    ['officer@example.com', '/work-queue'],
    ['admin@example.com', '/admin'],
  ])('redirects %s to %s', async (email, home) => {
    const { router } = renderApp()
    await fillAndSubmit(email, 'correct-pass')
    await waitFor(() => expect(router.state.location.pathname).toBe(home))
    expect(await screen.findByRole('button', { name: 'Log out' })).toBeInTheDocument()
    expect(localStorage.length).toBe(0)
    expect(sessionStorage.length).toBe(0)
  })
})

describe('logout and session state', () => {
  it('clears state on logout and the Back button shows no protected content', async () => {
    const { router, queryClient } = renderApp()
    await fillAndSubmit('applicant@example.com', 'correct-pass')
    await waitFor(() => expect(router.state.location.pathname).toBe('/my-cases'))

    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Log out' }))
    await waitFor(() => expect(router.state.location.pathname).toBe('/login'))
    expect(queryClient.getQueryData(['me'])).toBeNull()
    expect(screen.queryByRole('button', { name: 'Log out' })).not.toBeInTheDocument()

    window.history.back()
    await waitFor(() => expect(router.state.location.pathname).toBe('/login'))
    expect(screen.queryByRole('button', { name: 'Log out' })).not.toBeInTheDocument()
    expect(screen.queryByText('Aina Applicant')).not.toBeInTheDocument()
    expect(await screen.findByRole('heading', { name: 'Log in' })).toBeInTheDocument()
  })

  it('renders no protected content while the session lookup is pending', async () => {
    sessionUser = USERS['applicant@example.com']
    let release!: () => void
    meGate = new Promise<void>((resolve) => {
      release = resolve
    })
    window.history.replaceState({}, '', '/my-cases')
    const { router } = renderApp()

    expect(await screen.findByRole('status')).toHaveTextContent('Loading')
    expect(screen.queryByRole('button', { name: 'Log out' })).not.toBeInTheDocument()
    expect(screen.queryByText('Aina Applicant')).not.toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'My cases' })).not.toBeInTheDocument()

    release()
    await waitFor(() => expect(router.state.location.pathname).toBe('/my-cases'))
    expect(await screen.findByRole('button', { name: 'Log out' })).toBeInTheDocument()
  })
})
