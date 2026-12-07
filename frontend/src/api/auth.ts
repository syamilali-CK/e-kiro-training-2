import { ApiError, apiRequest } from './client'

export type Role = 'applicant' | 'officer' | 'administrator'

export interface User {
  id: string
  name: string
  email: string
  role: Role
}

export interface LoginInput {
  email: string
  password: string
}

/** Returns the current user, or null when there is no valid session (401). */
export async function getMe(): Promise<User | null> {
  try {
    return await apiRequest<User>('/auth/me', { skipUnauthorizedHandler: true })
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) return null
    throw error
  }
}

export function login(input: LoginInput): Promise<User> {
  return apiRequest<User>('/auth/login', {
    method: 'POST',
    body: input,
    skipUnauthorizedHandler: true,
  })
}

export function logout(): Promise<void> {
  return apiRequest<void>('/auth/logout', { method: 'POST', skipUnauthorizedHandler: true })
}
