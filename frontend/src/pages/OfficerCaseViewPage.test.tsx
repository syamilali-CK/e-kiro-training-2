import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { RouterProvider } from '@tanstack/react-router'
import { render, screen } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it } from 'vitest'
import { setUnauthorizedHandler } from '../api/client'
import type { DocumentOut } from '../api/documents'
import { createAppRouter } from '../router'

const OFFICER = { id: '2', name: 'Omar Officer', email: 'officer@example.com', role: 'officer' }

let documents: DocumentOut[] = []

const server = setupServer(
  http.get('*/api/auth/me', () => HttpResponse.json(OFFICER)),
  http.get('*/api/work-queue/:id', () =>
    HttpResponse.json({
      case: {
        id: 'case-1',
        reference_number: 'EF-2026-0001',
        status: 'submitted',
        status_label: 'Submitted',
        deceased_name: 'Abdul Rahman bin Yusof',
        deceased_ic: '500101-14-1234',
        applicant_name: 'Aina Applicant',
      },
      documents,
    }),
  ),
)

const originalFetch = globalThis.fetch

beforeAll(() => {
  window.scrollTo = (() => {}) as typeof window.scrollTo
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
  documents = []
  window.history.replaceState({}, '', '/work-queue/case-1')
})
afterEach(() => {
  server.resetHandlers()
  setUnauthorizedHandler(null)
})

function renderApp() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const router = createAppRouter(queryClient)
  render(
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  )
}

describe('OfficerCaseViewPage', () => {
  it('shows the case details and the empty message, read-only', async () => {
    renderApp()
    expect(await screen.findByTestId('registered-name')).toHaveTextContent('Abdul Rahman bin Yusof')
    expect(screen.getByText('Deceased name')).toBeInTheDocument()
    expect(screen.getByTestId('registered-ic')).toHaveTextContent('500101-14-1234')
    expect(screen.getByText('No documents have been uploaded yet.')).toBeInTheDocument()
    // No upload form and no edit controls.
    expect(screen.queryByLabelText('File')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Upload' })).not.toBeInTheDocument()
    expect(screen.queryByRole('textbox')).not.toBeInTheDocument()
    expect(screen.queryByRole('combobox')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /edit|delete|dismiss|save/i })).not.toBeInTheDocument()
  })

  it('shows uploaded documents with their fields and Flags', async () => {
    documents = [
      {
        id: 'd1',
        case_id: 'case-1',
        document_type: 'death_certificate',
        document_type_label: 'Death certificate',
        original_filename: 'death-certificate-name-mismatch.jpg',
        uploaded_at: '2026-03-20T10:00:00Z',
        fields: [
          {
            field_name: 'full_name',
            label: 'Full name',
            value: 'Siti Aminah binti Omar',
            source_text: 'Name: SITI AMINAH BINTI OMAR',
            confidence: 'High',
          },
        ],
        flags: [{ kind: 'mismatch', field_name: 'full_name', message: 'Does not match the registered case: full name' }],
      },
    ]
    renderApp()
    expect(await screen.findByText('Name: SITI AMINAH BINTI OMAR')).toBeInTheDocument()
    expect(screen.getByTestId('flag-badge')).toHaveAttribute('data-kind', 'mismatch')
    expect(screen.queryByText('No documents have been uploaded yet.')).not.toBeInTheDocument()
  })
})
