import { render, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type { DocumentOut, FlagKind } from '../api/documents'
import { DocumentsSection } from './DocumentsSection'
import { FLAG_LABELS } from './constants'

function doc(over: Partial<DocumentOut> = {}): DocumentOut {
  return {
    id: 'd1',
    case_id: 'c1',
    document_type: 'death_certificate',
    document_type_label: 'Death certificate',
    original_filename: 'death-certificate-clean.pdf',
    uploaded_at: '2026-03-20T10:00:00Z',
    fields: [
      {
        field_name: 'full_name',
        label: 'Full name',
        value: 'Abdul Rahman bin Yusof',
        source_text: 'Name of deceased: ABDUL RAHMAN BIN YUSOF',
        confidence: 'High',
      },
    ],
    flags: [],
    ...over,
  }
}

describe('DocumentsSection', () => {
  it('shows each field with its label, value and Source_Text', () => {
    render(<DocumentsSection documents={[doc()]} />)
    const row = screen.getByTestId('field-row')
    expect(within(row).getByText('Full name')).toBeInTheDocument()
    expect(within(row).getByText('Abdul Rahman bin Yusof')).toBeInTheDocument()
    expect(within(row).getByText('Name of deceased: ABDUL RAHMAN BIN YUSOF')).toBeInTheDocument()
  })

  it.each<FlagKind>(['missing', 'uncertain', 'mismatch'])(
    'shows a %s Flag beside its field',
    (kind) => {
      const d = doc({
        fields: [
          {
            field_name: 'ic_number',
            label: 'IC number',
            value: '500101-14-1234',
            source_text: 'IC No: 500101-14-1234',
            confidence: 'Low',
          },
          {
            field_name: 'full_name',
            label: 'Full name',
            value: 'Siti Aminah',
            source_text: 'Siti Aminah',
            confidence: 'High',
          },
        ],
        flags: [{ kind, field_name: 'ic_number', message: `flag message ${kind}` }],
      })
      render(<DocumentsSection documents={[d]} />)
      const rows = screen.getAllByTestId('field-row')
      const icRow = rows.find((r) => within(r).queryByText('IC number'))!
      const nameRow = rows.find((r) => within(r).queryByText('Full name'))!
      const badge = within(icRow).getByTestId('flag-badge')
      expect(badge).toHaveAttribute('data-kind', kind)
      expect(badge).toHaveTextContent(FLAG_LABELS[kind])
      expect(badge).toHaveTextContent(`flag message ${kind}`)
      expect(within(nameRow).queryByTestId('flag-badge')).not.toBeInTheDocument()
      expect(screen.queryByTestId('no-issues')).not.toBeInTheDocument()
    },
  )

  it('shows a row with "Not found" for a missing field that has no field record', () => {
    const d = doc({
      fields: [],
      flags: [
        { kind: 'missing', field_name: 'date_of_death', message: 'Required field not found: date of death' },
      ],
    })
    render(<DocumentsSection documents={[d]} />)
    const row = screen.getByTestId('field-row')
    expect(within(row).getByText('Date of death')).toBeInTheDocument()
    expect(within(row).getByText('Not found')).toBeInTheDocument()
    expect(within(row).getByTestId('flag-badge')).toHaveAttribute('data-kind', 'missing')
  })

  it('shows the empty message when there are no documents', () => {
    render(<DocumentsSection documents={[]} />)
    expect(screen.getByText('No documents have been uploaded yet.')).toBeInTheDocument()
  })

  it('shows "No issues found." for a document without Flags', () => {
    render(<DocumentsSection documents={[doc()]} />)
    expect(screen.getByText('No issues found.')).toBeInTheDocument()
  })

  it('has no edit, delete or dismiss controls', () => {
    const d = doc({ flags: [{ kind: 'uncertain', field_name: 'full_name', message: 'Low confidence' }] })
    render(<DocumentsSection documents={[d]} />)
    expect(screen.queryAllByRole('button')).toHaveLength(0)
    expect(screen.queryAllByRole('textbox')).toHaveLength(0)
    expect(screen.queryByText(/edit|delete|dismiss|approve|reject/i)).not.toBeInTheDocument()
  })

  it('lists documents newest first', () => {
    const older = doc({ id: 'a', original_filename: 'older.pdf', uploaded_at: '2026-03-01T10:00:00Z' })
    const newer = doc({ id: 'b', original_filename: 'newer.pdf', uploaded_at: '2026-03-10T10:00:00Z' })
    render(<DocumentsSection documents={[older, newer]} />)
    const names = screen.getAllByTestId('document-filename').map((n) => n.textContent)
    expect(names).toEqual(['newer.pdf', 'older.pdf'])
  })

  it('renders Source_Text as plain text, not HTML', () => {
    const d = doc({
      fields: [
        {
          field_name: 'full_name',
          label: 'Full name',
          value: 'Siti',
          source_text: '<b>bold</b>',
          confidence: 'High',
        },
      ],
    })
    const { container } = render(<DocumentsSection documents={[d]} />)
    expect(screen.getByText('<b>bold</b>')).toBeInTheDocument()
    expect(container.querySelector('b')).toBeNull()
  })
})
