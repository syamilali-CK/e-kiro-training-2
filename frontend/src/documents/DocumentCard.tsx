import type { DocumentOut, FlagOut } from '../api/documents'
import { FlagBadge } from './FlagBadge'
import { DOCUMENT_TYPE_LABELS, FIELD_LABELS, EXTRACTION_FAILED_NOTICE, NOT_FOUND_TEXT, NO_ISSUES_MESSAGE, UNREADABLE_TEXT } from './constants'

interface Row {
  field_name: string
  label: string
  value: string
  source_text: string
  confidence: string
  flags: FlagOut[]
  notFound: boolean
  unreadable: boolean
}

function buildRows(doc: DocumentOut): Row[] {
  const rows: Row[] = doc.fields.map((f) => {
    const flags = doc.flags.filter((fl) => fl.field_name === f.field_name)
    const missing = flags.some((fl) => fl.kind === 'missing')
    const unreadable = f.field_name === 'place_of_death' && f.value === '' && f.source_text !== ''
    return { ...f, flags, notFound: missing && f.value === '', unreadable }
  })
  // A missing field has no field row, only a Flag.
  const known = new Set(rows.map((r) => r.field_name))
  for (const flag of doc.flags) {
    if (known.has(flag.field_name)) continue
    known.add(flag.field_name)
    rows.push({
      field_name: flag.field_name,
      label: FIELD_LABELS[flag.field_name] ?? flag.field_name,
      value: '',
      source_text: '',
      confidence: '',
      flags: doc.flags.filter((fl) => fl.field_name === flag.field_name),
      notFound: doc.flags.some((fl) => fl.field_name === flag.field_name && fl.kind === 'missing'),
      unreadable: false,
    })
  }
  return rows
}

function formatDateTime(iso: string): string {
  const d = new Date(iso)
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleString()
}

export function DocumentCard({ document: doc }: { document: DocumentOut }) {
  const failed = doc.extraction_status === 'failed'
  const rows = failed ? [] : buildRows(doc)
  return (
    <article data-testid="document-card" className="rounded border p-4">
      <header>
        <h3 className="text-lg font-semibold">
          {doc.document_type_label || DOCUMENT_TYPE_LABELS[doc.document_type]}
        </h3>
        <p data-testid="document-filename">{doc.original_filename}</p>
        <p className="text-sm text-gray-700">
          Uploaded <time dateTime={doc.uploaded_at}>{formatDateTime(doc.uploaded_at)}</time>
        </p>
      </header>

      {failed && (
        <p data-testid="extraction-failed" role="alert" className="mt-3 rounded border border-red-300 bg-red-50 p-3 text-red-800">
          {doc.extraction_notice || EXTRACTION_FAILED_NOTICE}
        </p>
      )}

      {rows.length > 0 && (
        <table className="mt-3 w-full text-left">
          <thead>
            <tr className="border-b">
              <th className="p-2">Field</th>
              <th className="p-2">Value</th>
              <th className="p-2">Source text</th>
              <th className="p-2">Confidence</th>
              <th className="p-2">Flags</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.field_name} data-testid="field-row" className="border-b align-top">
                <td className="p-2">{r.label}</td>
                <td className="p-2">{r.unreadable ? UNREADABLE_TEXT : r.notFound ? NOT_FOUND_TEXT : r.value}</td>
                <td className="p-2">{r.source_text}</td>
                <td className="p-2">{r.confidence}</td>
                <td className="p-2">
                  {r.flags.map((fl) => (
                    <FlagBadge key={`${fl.kind}-${fl.field_name}`} flag={fl} />
                  ))}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {!failed && doc.flags.length === 0 && (
        <p data-testid="no-issues" className="mt-3 text-gray-700">
          {NO_ISSUES_MESSAGE}
        </p>
      )}
    </article>
  )
}
