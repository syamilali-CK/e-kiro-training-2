import type { FlagOut } from '../api/documents'
import { FLAG_LABELS } from './constants'

const KIND_STYLES: Record<FlagOut['kind'], string> = {
  missing: 'bg-red-100 text-red-800',
  uncertain: 'bg-yellow-100 text-yellow-800',
  mismatch: 'bg-orange-100 text-orange-800',
  unreadable: 'bg-purple-100 text-purple-800',
}

export function FlagBadge({ flag }: { flag: FlagOut }) {
  return (
    <span data-testid="flag-badge" data-kind={flag.kind} className="inline-flex flex-wrap items-center gap-1">
      <span className={`rounded px-2 py-0.5 text-sm font-medium ${KIND_STYLES[flag.kind]}`}>
        {FLAG_LABELS[flag.kind]}
      </span>
      <span className="text-sm text-gray-700">{flag.message}</span>
    </span>
  )
}
