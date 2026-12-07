import type { DocumentOut } from '../api/documents'
import { DocumentCard } from './DocumentCard'
import { NO_DOCUMENTS_MESSAGE } from './constants'

interface Props {
  documents: DocumentOut[] | undefined
  isLoading?: boolean
  isError?: boolean
  /** Read-only view (Officer). The section has no edit controls in either mode. */
  readOnly?: boolean
}

export function DocumentsSection({ documents, isLoading = false, isError = false, readOnly = false }: Props) {
  return (
    <section aria-labelledby="documents-heading" data-readonly={readOnly ? 'true' : 'false'} className="mt-6">
      <h2 id="documents-heading" className="text-lg font-semibold">
        Documents
      </h2>
      {isLoading ? (
        <p className="mt-2">Loading…</p>
      ) : isError || !documents ? (
        <p role="alert" className="mt-2 text-red-700">
          Could not load the documents.
        </p>
      ) : documents.length === 0 ? (
        <p data-testid="documents-empty" className="mt-2 text-gray-700">
          {NO_DOCUMENTS_MESSAGE}
        </p>
      ) : (
        <ul className="mt-2 space-y-4">
          {[...documents]
            .sort((a, b) => new Date(b.uploaded_at).getTime() - new Date(a.uploaded_at).getTime())
            .map((d) => (
              <li key={d.id}>
                <DocumentCard document={d} />
              </li>
            ))}
        </ul>
      )}
    </section>
  )
}
