import { describe, expect, it } from 'vitest'
import fc from 'fast-check'
import type { Role } from '../api/auth'
import { decideRoute } from './routeGuard'

const HOME: Record<Role, string> = {
  applicant: '/my-cases',
  officer: '/work-queue',
  administrator: '/admin',
}
const OWN: Record<Role, string> = HOME

const roleArb = fc.constantFrom<Role>('applicant', 'officer', 'administrator')
const pathArb = fc.oneof(
  fc.constantFrom('/', '/login', '/my-cases', '/work-queue', '/admin'),
  // other strings: no '/', '?' or '#', so they never normalise to a known path
  fc.string().filter((s) => !/[/?#]/.test(s)),
)

describe('decideRoute', () => {
  // Feature: login-and-registration, Property 5: Route decisions follow the access table
  // **Validates: Requirements 4.1, 4.2, 4.3, 4.4, 4.5, 4.7, 4.8, 4.9**
  it('follows the access table for every session state and path', () => {
    fc.assert(
      fc.property(fc.option(roleArb, { nil: null }), pathArb, (role, path) => {
        const result = decideRoute(role ? { role } : null, path)
        if (!role) {
          expect(result).toEqual(path === '/login' ? { allow: true } : { redirect: '/login' })
        } else if (path === OWN[role]) {
          expect(result).toEqual({ allow: true })
        } else {
          expect(result).toEqual({ redirect: HOME[role] })
        }
      }),
      { numRuns: 200 },
    )
  })
})
