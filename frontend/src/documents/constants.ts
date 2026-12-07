import type { DocumentType, FlagKind } from '../api/documents'

export const DOCUMENT_TYPE_LABELS: Record<DocumentType, string> = {
  death_certificate: 'Death certificate',
  ic_copy: 'IC copy',
  other: 'Other',
}

export const DOCUMENT_TYPES: DocumentType[] = ['death_certificate', 'ic_copy', 'other']

/** Lowercase extensions including the dot. */
export const ALLOWED_EXTENSIONS = ['.pdf', '.jpg', '.jpeg', '.png', '.txt'] as const

/** 5 MB. A file of exactly this size is accepted. */
export const MAX_FILE_BYTES = 5 * 1024 * 1024

// Same wording as the backend Upload_Validator.
export const UNSUPPORTED_TYPE_MESSAGE = 'Unsupported file type. Allowed types: PDF, JPG, PNG, TXT.'
export const FILE_TOO_LARGE_MESSAGE = 'File is too large. The limit is 5 MB.'

export const FLAG_LABELS: Record<FlagKind, string> = {
  missing: 'Missing',
  uncertain: 'Uncertain',
  mismatch: 'Does not match case',
  unreadable: 'Unreadable',
}

export const FIELD_LABELS: Record<string, string> = {
  full_name: 'Full name',
  ic_number: 'IC number',
  date_of_death: 'Date of death',
  place_of_death: 'Place of death',
}

export const NO_DOCUMENTS_MESSAGE = 'No documents have been uploaded yet.'
export const NO_ISSUES_MESSAGE = 'No issues found.'
export const NOT_FOUND_TEXT = 'Not found'
export const UNREADABLE_TEXT = 'Could not be read'
export const EXTRACTION_FAILED_NOTICE = 'Extraction failed, officer to review'
