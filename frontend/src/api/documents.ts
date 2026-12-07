import { apiRequest } from './client'
import type { CaseStatus } from '../cases/constants'

export type DocumentType = 'death_certificate' | 'ic_copy' | 'other'
export type Confidence = 'High' | 'Medium' | 'Low'
export type FlagKind = 'missing' | 'uncertain' | 'mismatch' | 'unreadable'

export interface FieldOut {
  field_name: string
  label: string
  value: string
  source_text: string
  confidence: Confidence
}

export interface FlagOut {
  kind: FlagKind
  field_name: string
  message: string
}

export interface DocumentOut {
  id: string
  case_id: string
  document_type: DocumentType
  document_type_label: string
  original_filename: string
  uploaded_at: string
  fields: FieldOut[]
  flags: FlagOut[]
  /** Missing means "extracted". */
  extraction_status?: 'extracted' | 'failed'
  extraction_notice?: string | null
}

export interface OfficerCaseInfo {
  id: string
  reference_number: string | null
  status: CaseStatus
  status_label: string
  deceased_name: string
  deceased_ic: string | null
  applicant_name: string
}

export interface OfficerCaseOut {
  case: OfficerCaseInfo
  documents: DocumentOut[]
}

/** POST /cases/{id}/documents as multipart with `file` and `document_type`. */
export function uploadDocument(
  caseId: string,
  file: File,
  documentType: DocumentType,
): Promise<DocumentOut> {
  const form = new FormData()
  form.append('file', file)
  form.append('document_type', documentType)
  return apiRequest<DocumentOut>(`/cases/${caseId}/documents`, { method: 'POST', body: form })
}

export function listDocuments(caseId: string): Promise<DocumentOut[]> {
  return apiRequest<DocumentOut[]>(`/cases/${caseId}/documents`)
}

export function getOfficerCase(caseId: string): Promise<OfficerCaseOut> {
  return apiRequest<OfficerCaseOut>(`/work-queue/${caseId}`)
}
