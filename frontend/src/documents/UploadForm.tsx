import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { ApiError } from '../api/client'
import { uploadDocument, type DocumentType } from '../api/documents'
import {
  ALLOWED_EXTENSIONS,
  DOCUMENT_TYPES,
  DOCUMENT_TYPE_LABELS,
  FILE_TOO_LARGE_MESSAGE,
  MAX_FILE_BYTES,
  UNSUPPORTED_TYPE_MESSAGE,
} from './constants'

export interface UploadFormProps {
  caseId: string
}

/** Returns an error message for a file the backend would reject, or null. */
export function validateFile(file: File): string | null {
  const name = file.name.toLowerCase()
  if (!ALLOWED_EXTENSIONS.some((ext) => name.endsWith(ext))) return UNSUPPORTED_TYPE_MESSAGE
  if (file.size > MAX_FILE_BYTES) return FILE_TOO_LARGE_MESSAGE
  return null
}

interface Errors {
  file?: string
  type?: string
  form?: string
}

function mapServerError(error: unknown): Errors {
  if (!(error instanceof ApiError)) return { form: 'Could not save the document. Try again.' }
  switch (error.status) {
    case 0:
      return { form: 'Cannot reach the server' }
    case 403:
      return { form: 'You do not have access' }
    case 404:
      return { form: 'Case not found' }
    case 409:
      return { form: 'Documents can only be added to a submitted case' }
    case 413:
    case 415:
      return { file: error.message }
    case 422: {
      const typeError = error.errors.find((e) => e.field === 'document_type')
      if (typeError) return { type: typeError.message }
      return { file: error.message }
    }
    case 503:
      return { form: 'Document checking is unavailable. Try again later.' }
    default:
      return { form: 'Could not save the document. Try again.' }
  }
}

export function UploadForm({ caseId }: UploadFormProps) {
  const queryClient = useQueryClient()
  const [file, setFile] = useState<File | null>(null)
  const [documentType, setDocumentType] = useState<DocumentType | ''>('')
  const [errors, setErrors] = useState<Errors>({})
  // Changing the key resets the uncontrolled file input after a successful upload.
  const [inputKey, setInputKey] = useState(0)

  const upload = useMutation({
    mutationFn: ({ f, t }: { f: File; t: DocumentType }) => uploadDocument(caseId, f, t),
  })

  const onSubmit = async (event: React.FormEvent) => {
    event.preventDefault()
    if (upload.isPending) return
    const next: Errors = {}
    if (!file) next.file = 'Choose a file to upload'
    else {
      const fileError = validateFile(file)
      if (fileError) next.file = fileError
    }
    if (!documentType) next.type = 'Select a document type'
    setErrors(next)
    if (next.file || next.type || !file || !documentType) return

    try {
      await upload.mutateAsync({ f: file, t: documentType })
      await queryClient.invalidateQueries({ queryKey: ['documents', caseId] })
      setFile(null)
      setInputKey((k) => k + 1)
    } catch (error) {
      setErrors(mapServerError(error))
    }
  }

  const fieldError = (id: string, message?: string) =>
    message ? (
      <p id={`${id}-error`} role="alert" className="mt-1 text-sm text-red-700">
        {message}
      </p>
    ) : null

  return (
    <form onSubmit={onSubmit} noValidate className="space-y-4" aria-label="Upload a document">
      {errors.form && (
        <div role="alert" data-testid="form-error" className="rounded bg-red-50 p-3 text-red-700">
          {errors.form}
        </div>
      )}

      <div>
        <label htmlFor="document_file" className="block text-sm font-medium">
          File
        </label>
        <input
          key={inputKey}
          id="document_file"
          type="file"
          accept={ALLOWED_EXTENSIONS.join(',')}
          aria-invalid={errors.file ? 'true' : 'false'}
          aria-describedby={errors.file ? 'document_file-error' : undefined}
          className="mt-1 w-full rounded border p-2"
          onChange={(e) => setFile(e.target.files?.[0] ?? null)}
        />
        {fieldError('document_file', errors.file)}
      </div>

      <div>
        <label htmlFor="document_type" className="block text-sm font-medium">
          Document type
        </label>
        <select
          id="document_type"
          value={documentType}
          aria-invalid={errors.type ? 'true' : 'false'}
          aria-describedby={errors.type ? 'document_type-error' : undefined}
          className="mt-1 w-full rounded border p-2"
          onChange={(e) => setDocumentType(e.target.value as DocumentType | '')}
        >
          <option value="">Select a document type</option>
          {DOCUMENT_TYPES.map((t) => (
            <option key={t} value={t}>
              {DOCUMENT_TYPE_LABELS[t]}
            </option>
          ))}
        </select>
        {fieldError('document_type', errors.type)}
      </div>

      <button
        type="submit"
        disabled={upload.isPending}
        className="rounded bg-blue-700 px-4 py-2 text-white disabled:opacity-60"
      >
        Upload
      </button>
    </form>
  )
}
