import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { listWorkQueue } from '../api/cases'
import { STATUS_LABELS } from '../cases/constants'
import { formatDate } from './formatDate'

export function WorkQueuePage() {
  const queue = useQuery({ queryKey: ['work-queue'], queryFn: listWorkQueue })

  return (
    <main className="p-4">
      <h1 className="text-xl font-semibold">Work queue</h1>
      {queue.isPending ? (
        <p className="mt-4">Loading…</p>
      ) : queue.isError ? (
        <p role="alert" className="mt-4 text-red-700">
          Could not load the work queue.
        </p>
      ) : queue.data.length === 0 ? (
        <p data-testid="empty-state" className="mt-4 text-gray-700">
          No submitted cases yet.
        </p>
      ) : (
        <table className="mt-4 w-full text-left">
          <thead>
            <tr className="border-b">
              <th className="p-2">Reference number</th>
              <th className="p-2">Deceased name</th>
              <th className="p-2">Applicant name</th>
              <th className="p-2">Status</th>
              <th className="p-2">Submission date</th>
            </tr>
          </thead>
          <tbody>
            {queue.data.map((q) => (
              <tr key={q.id} data-testid="queue-row" className="border-b">
                <td className="p-2">{q.reference_number}</td>
                <td className="p-2">
                  <Link
                    to="/work-queue/$caseId"
                    params={{ caseId: q.id }}
                    className="text-blue-700 underline"
                  >
                    {q.deceased_name}
                  </Link>
                </td>
                <td className="p-2">{q.applicant_name}</td>
                <td className="p-2">{q.status_label || STATUS_LABELS[q.status]}</td>
                <td className="p-2">{formatDate(q.submitted_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </main>
  )
}
