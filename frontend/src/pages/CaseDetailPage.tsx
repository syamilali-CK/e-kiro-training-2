import { useQuery } from '@tanstack/react-query'
import { getRouteApi } from '@tanstack/react-router'
import { getCase } from '../api/cases'
import { ApiError } from '../api/client'
import { listDocuments } from '../api/documents'
import { STATUS_LABELS } from '../cases/constants'
import { DocumentsSection } from '../documents/DocumentsSection'
import { UploadForm } from '../documents/UploadForm'
import { formatDate } from './formatDate'

const routeApi = getRouteApi('/my-cases/$caseId')

function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 403) return 'You do not have access'
    if (error.status === 404) return 'Case not found'
    if (error.status === 0) return 'Cannot reach the server'
  }
  return 'Could not load the case.'
}

export function CaseDetailPage() {
  const { caseId } = routeApi.useParams()
  const caseQuery = useQuery({ queryKey: ['case', caseId], queryFn: () => getCase(caseId), retry: false })
  const docsQuery = useQuery({
    queryKey: ['documents', caseId],
    queryFn: () => listDocuments(caseId),
    retry: false,
  })

  if (caseQuery.isPending) {
    return (
      <main className="p-4">
        <p>Loading…</p>
      </main>
    )
  }
  if (caseQuery.isError) {
    return (
      <main className="p-4">
        <p role="alert" className="text-red-700">
          {errorMessage(caseQuery.error)}
        </p>
      </main>
    )
  }

  const c = caseQuery.data
  return (
    <main className="p-4">
      <h1 className="text-xl font-semibold">Case {c.reference_number ?? ''}</h1>
      <dl className="mt-4 grid grid-cols-[max-content_1fr] gap-x-4 gap-y-1">
        <dt className="font-medium">Reference number</dt>
        <dd>{c.reference_number ?? '-'}</dd>
        <dt className="font-medium">Status</dt>
        <dd>{c.status_label || STATUS_LABELS[c.status]}</dd>
        <dt className="font-medium">Deceased name</dt>
        <dd>{c.deceased_name}</dd>
        <dt className="font-medium">Submission date</dt>
        <dd>{formatDate(c.submitted_at)}</dd>
      </dl>

      {c.status === 'submitted' ? (
        <section aria-labelledby="upload-heading" className="mt-6">
          <h2 id="upload-heading" className="text-lg font-semibold">
            Upload a document
          </h2>
          <UploadForm caseId={caseId} />
        </section>
      ) : (
        <p className="mt-6 text-gray-700">Documents can only be added to a submitted case</p>
      )}

      <DocumentsSection
        documents={docsQuery.data}
        isLoading={docsQuery.isPending}
        isError={docsQuery.isError}
      />
    </main>
  )
}
