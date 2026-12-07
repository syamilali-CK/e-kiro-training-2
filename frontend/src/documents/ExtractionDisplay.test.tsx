import { render, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type { DocumentOut } from '../api/documents'
import { DocumentsSection } from './DocumentsSection'

const NOTICE = 'Extraction failed, officer to review'

function doc(over: Partial<DocumentOut> = {}): DocumentOut {
  return {
    id: 'd1',
    case_id: 'c1',
    document_type: 'death_certificate',
    document_type_label: 'Death certificate',
    original_filename: 'trn-0002-death-certificate.txt',
    uploaded_at: '2026-03-20T10:00:00Z',
    fields: [
      {
        field_name: 'full_name',
        label: 'Full name',
        value: 'Abdul Rahman bin Yusof',
        source_text: 'Name of deceased: ABDUL RAHMAN BIN YUSOF',
        confidence: 'High',
      },
      {
        field_name: 'place_of_death',
        label: 'Place of death',
        value: '',
        source_text: 'Place of death: [smudged, cannot be read]',
        confidence: 'Low',
      },
    ],
    flags: [
      { kind: 'unreadable', field_name: 'place_of_death', message: 'Could not be read: place of death' },
    ],
    ...over,
  }
}

function failedDoc(): DocumentOut {
  return doc({
    fields: [],
    flags: [],
    extraction_status: 'failed',
    extraction_notice: NOTICE,
  })
}

describe('extraction display', () => {
  it('failed card shows the notice, no fields and no "No issues found."', () => {
    render(<DocumentsSection documents={[failedDoc()]} />)
    expect(screen.getByTestId('extraction-failed')).toHaveTextContent(NOTICE)
    expect(screen.queryByTestId('field-row')).not.toBeInTheDocument()
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
    expect(screen.queryByText('No issues found.')).not.toBeInTheDocument()
  })

  it('unreadable place_of_death shows Source_Text, "Could not be read" and the Unreadable badge', () => {
    render(<DocumentsSection documents={[doc({ extraction_status: 'extracted' })]} />)
    const row = screen
      .getAllByTestId('field-row')
      .find((r) => within(r).queryByText('Place of death'))!
    expect(within(row).getByText('Place of death: [smudged, cannot be read]')).toBeInTheDocument()
    expect(within(row).getAllByText(/Could not be read/)[0]).toBeInTheDocument()
    expect(within(row).getByText('Could not be read')).toBeInTheDocument()
    const badge = within(row).getByTestId('flag-badge')
    expect(badge).toHaveAttribute('data-kind', 'unreadable')
    expect(badge).toHaveTextContent('Unreadable')
    expect(screen.queryByText('No issues found.')).not.toBeInTheDocument()
  })

  it('labels the field "Place of death"', () => {
    render(<DocumentsSection documents={[doc()]} />)
    expect(screen.getByText('Place of death')).toBeInTheDocument()
  })

  it.each([
    ['extracted', () => doc({ extraction_status: 'extracted' })],
    ['failed', failedDoc],
  ])('has no approve, reject, edit or dismiss controls (%s)', (_name, make) => {
    render(<DocumentsSection documents={[make()]} />)
    expect(screen.queryAllByRole('button')).toHaveLength(0)
    expect(screen.queryAllByRole('textbox')).toHaveLength(0)
    expect(screen.queryAllByRole('link')).toHaveLength(0)
    expect(screen.queryByText(/\b(approve|reject|edit|dismiss)/i)).not.toBeInTheDocument()
  })

  it.each([
    ['extracted', () => doc({ extraction_status: 'extracted' })],
    ['failed', failedDoc],
  ])('renders identical output for applicant and officer views (%s)', (_name, make) => {
    const applicant = render(<DocumentsSection documents={[make()]} readOnly={false} />)
    const applicantHtml = applicant.container.innerHTML
    applicant.unmount()
    const officer = render(<DocumentsSection documents={[make()]} readOnly />)
    const officerText = officer.container.textContent
    const normalise = (h: string) => h.replace(/ data-readonly="(true|false)"/, '')
    expect(normalise(officer.container.innerHTML)).toBe(normalise(applicantHtml))
    expect(officerText).toBeTruthy()
  })

  it('renders a Document with no extraction_status as before', () => {
    const d = doc({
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
    })
    expect(d.extraction_status).toBeUndefined()
    render(<DocumentsSection documents={[d]} />)
    expect(screen.queryByTestId('extraction-failed')).not.toBeInTheDocument()
    expect(screen.getByText('Abdul Rahman bin Yusof')).toBeInTheDocument()
    expect(screen.getByText('No issues found.')).toBeInTheDocument()
  })
})
