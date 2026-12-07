import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import fc from 'fast-check'
import { afterEach, describe, it, expect } from 'vitest'
import { CaseForm } from './CaseForm'
import { RELATIONSHIPS } from './constants'

afterEach(() => cleanup())

interface Row {
  name: string
  relationship: string
}

const rowArb: fc.Arbitrary<Row> = fc.record({
  name: fc.stringMatching(/^[A-Za-z]{1,12}$/),
  relationship: fc.constantFrom(...RELATIONSHIPS),
})

function renderForm() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(
    <QueryClientProvider client={client}>
      <CaseForm onClose={() => {}} />
    </QueryClientProvider>,
  )
}

function readRows(): Row[] {
  return screen.getAllByTestId('heir-row').map((_, i) => ({
    name: (screen.getByLabelText(`Heir ${i + 1} name`) as HTMLInputElement).value,
    relationship: (screen.getByLabelText(`Heir ${i + 1} relationship`) as HTMLSelectElement).value,
  }))
}

function setRows(rows: Row[]) {
  for (let i = 1; i < rows.length; i++) {
    fireEvent.click(screen.getByRole('button', { name: 'Add heir' }))
  }
  rows.forEach((r, i) => {
    fireEvent.change(screen.getByLabelText(`Heir ${i + 1} name`), { target: { value: r.name } })
    fireEvent.change(screen.getByLabelText(`Heir ${i + 1} relationship`), {
      target: { value: r.relationship },
    })
  })
}

describe('CaseForm heir rows (property)', () => {
  // Feature: login-and-registration, Property 14: Heir row add and remove behave as list operations
  // **Validates: Requirements 8.1, 8.2**
  it('add appends one empty row; remove drops the row at the index and keeps the others in order', () => {
    fc.assert(
      fc.property(
        fc.array(rowArb, { minLength: 1, maxLength: 5 }),
        fc.nat(),
        (rows, rawIndex) => {
          const index = rawIndex % rows.length
          renderForm()
          try {
            setRows(rows)
            expect(readRows()).toEqual(rows)

            fireEvent.click(screen.getByRole('button', { name: 'Add heir' }))
            expect(readRows()).toEqual([...rows, { name: '', relationship: '' }])

            fireEvent.click(screen.getByRole('button', { name: `Remove heir ${index + 1}` }))
            const expected = [...rows, { name: '', relationship: '' }]
            expected.splice(index, 1)
            expect(readRows()).toEqual(expected)
          } finally {
            cleanup()
          }
        },
      ),
      { numRuns: 100 },
    )
  }, 120_000)
})
