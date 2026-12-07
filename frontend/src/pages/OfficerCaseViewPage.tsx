import { useQuery } from '@tanstack/react-query'
import { getRouteApi } from '@tanstack/react-router'
import { ApiError } from '../api/client'
import { getOfficerCase } from '../api/documents'
import { STATUS_LABELS } from '../cases/constants'
import { DocumentsSection } from '../documents/DocumentsSection'

const routeApi = getRouteApi('/work-queue/$caseId')

function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 403) return 'You do not have access'
    if (error.status === 404) return 'Case not found'
    if (error.status === 0) return 'Cannot reach the server'
  }
  return 'Could not load the case.'
}

export function OfficerCaseViewPage() {
  const { caseId } = routeApi.useParams()
  const query = useQuery({
    queryKey: ['officer-case', caseId],
    queryFn: () => getOfficerCase(caseId),
    retry: false,
  })

  if (query.isPending) {
    return (
      <main className="p-4">
        <p>Loading…</p>
      </main>
    )
  }
  if (query.isError) {
    return (
      <main className="p-4">
        <p role="alert" className="text-red-700">
          {errorMessage(query.error)}
        </p>
      </main>
    )
  }

  const { case: c, documents } = query.data
  return (
    <main className="p-4">
      <h1 className="text-xl font-semibold">Case {c.reference_number ?? ''}</h1>
      <dl className="mt-4 grid grid-cols-[max-content_1fr] gap-x-4 gap-y-1">
        <dt className="font-medium">Reference number</dt>
        <dd>{c.reference_number ?? '-'}</dd>
        <dt className="font-medium">Status</dt>
        <dd>{c.status_label || STATUS_LABELS[c.status]}</dd>
        <dt className="font-medium">Applicant</dt>
        <dd>{c.applicant_name}</dd>
        <dt className="font-medium">Deceased name</dt>
        <dd data-testid="registered-name">{c.deceased_name}</dd>
        <dt className="font-medium">IC number</dt>
        <dd data-testid="registered-ic">{c.deceased_ic ?? '-'}</dd>
      </dl>
      <DocumentsSection documents={documents} readOnly />
    </main>
  )
}
