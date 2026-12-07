// Thin fetch wrapper. All calls use relative /api paths and the HTTP-only
// session cookie (credentials: 'same-origin'). Nothing is stored in
// localStorage or sessionStorage.

export interface FieldError {
  field: string
  message: string
}

export class ApiError extends Error {
  readonly status: number
  readonly errors: FieldError[]
  readonly body: unknown

  constructor(status: number, message: string, errors: FieldError[] = [], body: unknown = null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.errors = errors
    this.body = body
  }
}

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PUT'
  body?: unknown
  /** Do not call the global 401 handler (login, logout and the me lookup). */
  skipUnauthorizedHandler?: boolean
}

let unauthorizedHandler: (() => void) | null = null

/** Registers the function called when a protected request returns 401. */
export function setUnauthorizedHandler(handler: (() => void) | null): void {
  unauthorizedHandler = handler
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

function parseErrors(body: unknown): FieldError[] {
  if (!isRecord(body) || !Array.isArray(body.errors)) return []
  return body.errors.filter(
    (e): e is FieldError =>
      isRecord(e) && typeof e.field === 'string' && typeof e.message === 'string',
  )
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = 'GET', body, skipUnauthorizedHandler = false } = options

  let response: Response
  try {
    // FormData: let the browser set the multipart Content-Type and boundary.
    const isFormData = typeof FormData !== 'undefined' && body instanceof FormData
    response = await fetch(`/api${path}`, {
      method,
      credentials: 'same-origin',
      headers: body !== undefined && !isFormData ? { 'Content-Type': 'application/json' } : undefined,
      body: body === undefined ? undefined : isFormData ? (body as FormData) : JSON.stringify(body),
    })
  } catch {
    throw new ApiError(0, 'Cannot reach the server')
  }

  let data: unknown = null
  if (response.status !== 204) {
    try {
      data = await response.json()
    } catch {
      data = null
    }
  }

  if (!response.ok) {
    if (response.status === 401 && !skipUnauthorizedHandler) {
      unauthorizedHandler?.()
    }
    const detail = isRecord(data) && typeof data.detail === 'string' ? data.detail : response.statusText
    throw new ApiError(response.status, detail, parseErrors(data), data)
  }

  return data as T
}
