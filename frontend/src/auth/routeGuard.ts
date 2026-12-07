import type { Role, User } from '../api/auth'

export type RouteDecision = { allow: true } | { redirect: string }

export const ROLE_HOME: Record<Role, string> = {
  applicant: '/my-cases',
  officer: '/work-queue',
  administrator: '/admin',
}

const PATH_ROLE: Record<string, Role> = {
  '/my-cases': 'applicant',
  '/work-queue': 'officer',
  '/admin': 'administrator',
}

export const PUBLIC_PATH = '/login'

function normalise(path: string): string {
  const withoutQuery = path.split(/[?#]/)[0] || '/'
  return withoutQuery.length > 1 ? withoutQuery.replace(/\/+$/, '') || '/' : withoutQuery
}

/** Exact paths, plus one detail segment below /my-cases and /work-queue. */
function ownerOf(p: string): Role | undefined {
  if (Object.prototype.hasOwnProperty.call(PATH_ROLE, p)) return PATH_ROLE[p]
  if (/^\/my-cases\/[^/]+$/.test(p)) return 'applicant'
  if (/^\/work-queue\/[^/]+$/.test(p)) return 'officer'
  return undefined
}

/**
 * Pure access decision. `user` is null when there is no session.
 * - no session: only /login is allowed, everything else goes to /login
 * - session: /login, /, other roles' paths and unknown paths go to the role home
 */
export function decideRoute(user: Pick<User, 'role'> | null, path: string): RouteDecision {
  const p = normalise(path)

  if (!user) {
    return p === PUBLIC_PATH ? { allow: true } : { redirect: PUBLIC_PATH }
  }

  const home = ROLE_HOME[user.role]
  const owner = ownerOf(p)
  return owner === user.role ? { allow: true } : { redirect: home }
}
