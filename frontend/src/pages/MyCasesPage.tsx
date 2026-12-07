import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { useState } from 'react'
import { listCases } from '../api/cases'
import { CaseForm } from '../cases/CaseForm'
import { STATUS_LABELS } from '../cases/constants'
import { formatDate } from './formatDate'

type FormState = { open: false } | { open: true; caseId: string | null }

export function MyCasesPage() {
  const [form, setForm] = useState<FormState>({ open: false })
  const cases = useQuery({ queryKey: ['cases'], queryFn: listCases })

  return (
    <main className="p-4">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-semibold">My cases</h1>
        <button
          type="button"
          onClick={() => setForm({ open: true, caseId: null })}
          className="rounded bg-blue-700 px-4 py-2 text-white"
        >
          Register a new case
        </button>
      </div>

      {cases.isPending ? (
        <p className="mt-4">Loading…</p>
      ) : cases.isError ? (
        <p role="alert" className="mt-4 text-red-700">
          Could not load your cases.
        </p>
      ) : cases.data.length === 0 ? (
        <p data-testid="empty-state" className="mt-4 text-gray-700">
          You have no cases yet. Register a new case to get started.
        </p>
      ) : (
        <table className="mt-4 w-full text-left">
          <thead>
            <tr className="border-b">
              <th className="p-2">Reference number</th>
              <th className="p-2">Deceased name</th>
              <th className="p-2">Status</th>
              <th className="p-2">Date</th>
            </tr>
          </thead>
          <tbody>
            {cases.data.map((c) => {
              const isDraft = c.status === 'draft'
              return (
                <tr key={c.id} data-testid="case-row" className="border-b">
                  <td className="p-2">{c.reference_number ?? '-'}</td>
                  <td className="p-2">
                    {isDraft ? (
                      <button
                        type="button"
                        onClick={() => setForm({ open: true, caseId: c.id })}
                        className="text-blue-700 underline"
                      >
                        {c.deceased_name}
                      </button>
                    ) : (
                      <Link
                        to="/my-cases/$caseId"
                        params={{ caseId: c.id }}
                        className="text-blue-700 underline"
                      >
                        {c.deceased_name}
                      </Link>
                    )}
                  </td>
                  <td className="p-2">{c.status_label || STATUS_LABELS[c.status]}</td>
                  <td className="p-2">{formatDate(isDraft ? c.created_at : c.submitted_at)}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      )}

      {form.open && (
        <CaseForm
          key={form.caseId ?? 'new'}
          caseId={form.caseId}
          onClose={() => setForm({ open: false })}
        />
      )}
    </main>
  )
}
