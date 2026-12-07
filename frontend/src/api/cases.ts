import { apiRequest } from './client'
import type { CaseStatus } from '../cases/constants'

export interface HeirPayload {
  name?: string | null
  relationship?: string | null
}

/** Request body for POST /cases and PUT /cases/{id}. */
export interface CasePayload {
  submit: boolean
  deceased_name: string
  deceased_ic?: string
  date_of_death?: string
  state_of_residence?: string
  applicant_relationship?: string
  heirs: HeirPayload[]
}

export interface CaseOut {
  id: string
  reference_number: string | null
  status: CaseStatus
  status_label: string
  deceased_name: string
  deceased_ic: string | null
  date_of_death: string | null
  state_of_residence: string | null
  applicant_relationship: string | null
  heirs: { name: string | null; relationship: string | null }[]
  created_at: string
  updated_at: string
  submitted_at: string | null
}

export function getCase(id: string): Promise<CaseOut> {
  return apiRequest<CaseOut>(`/cases/${id}`)
}

export function createCase(payload: CasePayload): Promise<CaseOut> {
  return apiRequest<CaseOut>('/cases', { method: 'POST', body: payload })
}

export function updateCase(id: string, payload: CasePayload): Promise<CaseOut> {
  return apiRequest<CaseOut>(`/cases/${id}`, { method: 'PUT', body: payload })
}

export interface CaseSummary {
  id: string
  reference_number: string | null
  status: CaseStatus
  status_label: string
  deceased_name: string
  created_at: string
  submitted_at: string | null
}

export interface QueueItem {
  id: string
  reference_number: string
  status: CaseStatus
  status_label: string
  deceased_name: string
  applicant_name: string
  submitted_at: string
}

export function listCases(): Promise<CaseSummary[]> {
  return apiRequest<CaseSummary[]>('/cases')
}

export function listWorkQueue(): Promise<QueueItem[]> {
  return apiRequest<QueueItem[]>('/work-queue')
}
