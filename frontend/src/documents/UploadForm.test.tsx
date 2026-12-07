import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it } from 'vitest'
import { FILE_TOO_LARGE_MESSAGE, MAX_FILE_BYTES, UNSUPPORTED_TYPE_MESSAGE } from './constants'
import { UploadForm, validateFile } from './UploadForm'

let uploadCalls = 0
let gate: Promise<void> | null = null
let respond: () => Response = () => HttpResponse.json({}, { status: 201 })

const server = setupServer(
  http.post('*/api/cases/:id/documents', async () => {
    uploadCalls += 1
    if (gate) await gate
    return respond()
  }),
)

const originalFetch = globalThis.fetch

beforeAll(() => {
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
  uploadCalls = 0
  gate = null
  respond = () => HttpResponse.json({}, { status: 201 })
})
afterEach(() => server.resetHandlers())

function setup() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(
    <QueryClientProvider client={queryClient}>
      <UploadForm caseId="case-1" />
    </QueryClientProvider>,
  )
  // applyAccept false so unsupported files reach the form's own validation.
  return userEvent.setup({ applyAccept: false })
}

const pdf = (name = 'death-certificate-clean.pdf', size = 10) =>
  new File([new Uint8Array(size)], name, { type: 'application/pdf' })

describe('validateFile', () => {
  it('accepts supported types and exactly 5 MB, ignoring letter case', () => {
    expect(validateFile(pdf('A.PDF'))).toBeNull()
    expect(validateFile(pdf('a.txt', MAX_FILE_BYTES))).toBeNull()
  })
  it('rejects unsupported types and files over 5 MB', () => {
    expect(validateFile(pdf('run.exe'))).toBe(UNSUPPORTED_TYPE_MESSAGE)
    expect(validateFile(pdf('big.png', MAX_FILE_BYTES + 1))).toBe(FILE_TOO_LARGE_MESSAGE)
  })
})

describe('UploadForm validation', () => {
  it('shows an error and sends no request when no file is chosen', async () => {
    const user = setup()
    await user.selectOptions(screen.getByLabelText('Document type'), 'ic_copy')
    await user.click(screen.getByRole('button', { name: 'Upload' }))
    expect(await screen.findByText('Choose a file to upload')).toBeInTheDocument()
    expect(uploadCalls).toBe(0)
  })

  it('shows an error and sends no request when no type is chosen', async () => {
    const user = setup()
    await user.upload(screen.getByLabelText('File'), pdf())
    await user.click(screen.getByRole('button', { name: 'Upload' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Select a document type')
    expect(uploadCalls).toBe(0)
  })

  it('shows the unsupported type message and sends no request', async () => {
    const user = setup()
    await user.upload(screen.getByLabelText('File'), pdf('payload.exe'))
    await user.selectOptions(screen.getByLabelText('Document type'), 'other')
    await user.click(screen.getByRole('button', { name: 'Upload' }))
    expect(await screen.findByText(UNSUPPORTED_TYPE_MESSAGE)).toBeInTheDocument()
    expect(uploadCalls).toBe(0)
  })

  it('shows the oversize message and sends no request', async () => {
    const user = setup()
    await user.upload(screen.getByLabelText('File'), pdf('big.pdf', MAX_FILE_BYTES + 1))
    await user.selectOptions(screen.getByLabelText('Document type'), 'other')
    await user.click(screen.getByRole('button', { name: 'Upload' }))
    expect(await screen.findByText(FILE_TOO_LARGE_MESSAGE)).toBeInTheDocument()
    expect(uploadCalls).toBe(0)
  })
})

describe('UploadForm submission', () => {
  it('shows the server message and keeps the chosen type', async () => {
    respond = () => HttpResponse.json({ detail: 'The file is empty.' }, { status: 422 })
    const user = setup()
    await user.upload(screen.getByLabelText('File'), pdf())
    await user.selectOptions(screen.getByLabelText('Document type'), 'ic_copy')
    await user.click(screen.getByRole('button', { name: 'Upload' }))
    expect(await screen.findByText('The file is empty.')).toBeInTheDocument()
    expect(screen.getByLabelText('Document type')).toHaveValue('ic_copy')
    expect(uploadCalls).toBe(1)
  })

  it('shows the server message for 415 with the type kept', async () => {
    respond = () =>
      HttpResponse.json({ detail: 'The file content does not match its type.' }, { status: 415 })
    const user = setup()
    await user.upload(screen.getByLabelText('File'), pdf())
    await user.selectOptions(screen.getByLabelText('Document type'), 'death_certificate')
    await user.click(screen.getByRole('button', { name: 'Upload' }))
    expect(await screen.findByText('The file content does not match its type.')).toBeInTheDocument()
    expect(screen.getByLabelText('Document type')).toHaveValue('death_certificate')
  })

  it('disables the button while the upload is running', async () => {
    let release!: () => void
    gate = new Promise<void>((resolve) => {
      release = resolve
    })
    const user = setup()
    await user.upload(screen.getByLabelText('File'), pdf())
    await user.selectOptions(screen.getByLabelText('Document type'), 'other')
    const button = screen.getByRole('button', { name: 'Upload' })
    await user.click(button)
    await waitFor(() => expect(button).toBeDisabled())
    release()
    await waitFor(() => expect(button).toBeEnabled())
    expect(uploadCalls).toBe(1)
  })
})
