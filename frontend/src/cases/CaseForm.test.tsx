import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'
import { afterAll, afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import { CaseForm } from './CaseForm'
import { RELATIONSHIPS, STATES } from './constants'

const server = setupServer()
beforeAll(() => server.listen({ onUnhandledRequest: 'error' }))
afterEach(() => server.resetHandlers())
afterAll(() => server.close())

const VALID_IC = '900101-14-5678'

function renderForm() {
  const onClose = vi.fn()
  const onSaved = vi.fn()
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(
    <QueryClientProvider client={client}>
      <CaseForm onClose={onClose} onSaved={onSaved} />
    </QueryClientProvider>,
  )
  return { onClose, onSaved }
}

function errorFor(id: string) {
  return document.getElementById(`${id}-error`)
}

async function fillValid(user: ReturnType<typeof userEvent.setup>) {
  await user.type(screen.getByLabelText('Deceased full name'), 'Ahmad Bin Test')
  await user.type(screen.getByLabelText('Deceased IC number'), VALID_IC)
  fireEvent.change(screen.getByLabelText('Date of death'), { target: { value: '2020-05-01' } })
  await user.selectOptions(screen.getByLabelText('State of last residence'), 'Selangor')
  await user.selectOptions(screen.getByLabelText('Your relationship to the deceased'), 'son')
}

async function fillHeir(user: ReturnType<typeof userEvent.setup>, n: number, name: string) {
  await user.type(screen.getByLabelText(`Heir ${n} name`), name)
  await user.selectOptions(screen.getByLabelText(`Heir ${n} relationship`), 'spouse')
}

describe('CaseForm validation', () => {
  it('shows an error next to a bad IC number and sends no request', async () => {
    const user = userEvent.setup()
    const spy = vi.fn()
    server.use(http.post('*/api/cases', () => { spy(); return HttpResponse.json({}, { status: 201 }) }))
    renderForm()
    await fillValid(user)
    await user.clear(screen.getByLabelText('Deceased IC number'))
    await user.type(screen.getByLabelText('Deceased IC number'), '9001011-4-5678')
    await user.click(screen.getByRole('button', { name: 'Submit' }))
    expect(await screen.findByText(/IC number must look like/)).toBeInTheDocument()
    expect(errorFor('deceased_ic')).toBeInTheDocument()
    expect(screen.getByLabelText('Deceased IC number')).toHaveAttribute('aria-invalid', 'true')
    expect(spy).not.toHaveBeenCalled()
  })

  it('shows an error for a future date of death', async () => {
    const user = userEvent.setup()
    renderForm()
    await fillValid(user)
    fireEvent.change(screen.getByLabelText('Date of death'), { target: { value: '2999-01-01' } })
    await user.click(screen.getByRole('button', { name: 'Submit' }))
    expect(await screen.findByText('Date of death cannot be in the future')).toBeInTheDocument()
  })

  it('shows errors for a missing state and a missing relationship', async () => {
    const user = userEvent.setup()
    renderForm()
    await user.type(screen.getByLabelText('Deceased full name'), 'Ahmad Bin Test')
    await user.click(screen.getByRole('button', { name: 'Submit' }))
    expect(await screen.findByText('State is required')).toBeInTheDocument()
    expect(errorFor('state_of_residence')).toBeInTheDocument()
    expect(errorFor('applicant_relationship')).toHaveTextContent('Relationship is required')
    expect(errorFor('heirs.0.relationship')).toHaveTextContent('Heir relationship is required')
  })

  it('shows an error for an empty heir name', async () => {
    const user = userEvent.setup()
    renderForm()
    await fillValid(user)
    await user.click(screen.getByRole('button', { name: 'Submit' }))
    expect(await screen.findByText('Heir name is required')).toBeInTheDocument()
    expect(errorFor('heirs.0.name')).toBeInTheDocument()
  })

  it('shows "Add at least one heir" when all heir rows are removed', async () => {
    const user = userEvent.setup()
    renderForm()
    await fillValid(user)
    await user.click(screen.getByRole('button', { name: 'Remove heir 1' }))
    await user.click(screen.getByRole('button', { name: 'Submit' }))
    expect(await screen.findByTestId('heirs-error')).toHaveTextContent('Add at least one heir')
  })
})

describe('CaseForm heir rows', () => {
  it('adds and removes heir rows', async () => {
    const user = userEvent.setup()
    renderForm()
    expect(screen.getAllByTestId('heir-row')).toHaveLength(1)
    await user.click(screen.getByRole('button', { name: 'Add heir' }))
    await user.click(screen.getByRole('button', { name: 'Add heir' }))
    expect(screen.getAllByTestId('heir-row')).toHaveLength(3)
    await user.click(screen.getByRole('button', { name: 'Remove heir 2' }))
    expect(screen.getAllByTestId('heir-row')).toHaveLength(2)
  })
})

describe('CaseForm saving', () => {
  it('submits two heirs and shows the reference number and status', async () => {
    const user = userEvent.setup()
    let body: any
    server.use(
      http.post('*/api/cases', async ({ request }) => {
        body = await request.json()
        return HttpResponse.json(
          {
            id: 'c1',
            reference_number: 'EF-2025-0001',
            status: 'submitted',
            status_label: 'Submitted - awaiting documents',
            deceased_name: 'Ahmad Bin Test',
            heirs: [],
          },
          { status: 201 },
        )
      }),
    )
    const { onSaved } = renderForm()
    await fillValid(user)
    await fillHeir(user, 1, 'Siti Binti Test')
    await user.click(screen.getByRole('button', { name: 'Add heir' }))
    await fillHeir(user, 2, 'Ali Bin Test')
    await user.click(screen.getByRole('button', { name: 'Submit' }))
    const panel = await screen.findByTestId('case-confirmation')
    expect(within(panel).getByTestId('reference-number')).toHaveTextContent('EF-2025-0001')
    expect(within(panel).getByTestId('case-status')).toHaveTextContent('Submitted - awaiting documents')
    expect(body.submit).toBe(true)
    expect(body.heirs).toHaveLength(2)
    expect(onSaved).toHaveBeenCalled()
  })

  it('closes the form after saving a draft', async () => {
    const user = userEvent.setup()
    let body: any
    server.use(
      http.post('*/api/cases', async ({ request }) => {
        body = await request.json()
        return HttpResponse.json({ id: 'c2', status: 'draft', status_label: 'Draft', heirs: [] }, { status: 201 })
      }),
    )
    const { onClose } = renderForm()
    await user.type(screen.getByLabelText('Deceased full name'), 'Ahmad Bin Test')
    await user.click(screen.getByRole('button', { name: 'Save as draft' }))
    await waitFor(() => expect(onClose).toHaveBeenCalled())
    expect(body.submit).toBe(false)
    expect(body.heirs).toEqual([])
  })

  it('maps 422 errors to fields', async () => {
    const user = userEvent.setup()
    server.use(
      http.post('*/api/cases', () =>
        HttpResponse.json(
          {
            detail: 'Validation failed',
            errors: [
              { field: 'deceased_ic', message: 'IC number is not accepted' },
              { field: 'heirs.0.name', message: 'Heir name is not accepted' },
            ],
          },
          { status: 422 },
        ),
      ),
    )
    renderForm()
    await fillValid(user)
    await fillHeir(user, 1, 'Siti Binti Test')
    await user.click(screen.getByRole('button', { name: 'Submit' }))
    expect(await screen.findByText('IC number is not accepted')).toBeInTheDocument()
    expect(errorFor('deceased_ic')).toHaveTextContent('IC number is not accepted')
    expect(errorFor('heirs.0.name')).toHaveTextContent('Heir name is not accepted')
  })
})

describe('CaseForm lists', () => {
  it('offers exactly the design states and relationships', () => {
    expect([...STATES]).toEqual([
      'Johor', 'Kedah', 'Kelantan', 'Melaka', 'Negeri Sembilan', 'Pahang', 'Perak', 'Perlis',
      'Pulau Pinang', 'Sabah', 'Sarawak', 'Selangor', 'Terengganu', 'Kuala Lumpur', 'Labuan', 'Putrajaya',
    ])
    expect([...RELATIONSHIPS]).toEqual([
      'spouse', 'son', 'daughter', 'father', 'mother', 'brother', 'sister',
      'grandfather', 'grandmother', 'grandson', 'granddaughter', 'other',
    ])
    renderForm()
    const options = (label: string) =>
      within(screen.getByLabelText(label))
        .getAllByRole('option')
        .map((o) => (o as HTMLOptionElement).value)
        .filter(Boolean)
    expect(options('State of last residence')).toEqual([...STATES])
    expect(options('Your relationship to the deceased')).toEqual([...RELATIONSHIPS])
    expect(options('Heir 1 relationship')).toEqual([...RELATIONSHIPS])
  })
})
