import { describe, expect, it } from 'vitest'
import { decideRoute } from './routeGuard'

describe('decideRoute for case detail paths', () => {
  it('lets an Applicant open /my-cases/<id> and sends others home', () => {
    expect(decideRoute({ role: 'applicant' }, '/my-cases/abc-123')).toEqual({ allow: true })
    expect(decideRoute({ role: 'officer' }, '/my-cases/abc-123')).toEqual({ redirect: '/work-queue' })
    expect(decideRoute({ role: 'administrator' }, '/my-cases/abc-123')).toEqual({ redirect: '/admin' })
    expect(decideRoute(null, '/my-cases/abc-123')).toEqual({ redirect: '/login' })
  })

  it('lets an Officer open /work-queue/<id> and sends others home', () => {
    expect(decideRoute({ role: 'officer' }, '/work-queue/abc-123')).toEqual({ allow: true })
    expect(decideRoute({ role: 'applicant' }, '/work-queue/abc-123')).toEqual({ redirect: '/my-cases' })
    expect(decideRoute({ role: 'administrator' }, '/work-queue/abc-123')).toEqual({ redirect: '/admin' })
    expect(decideRoute(null, '/work-queue/abc-123')).toEqual({ redirect: '/login' })
  })

  it('does not allow deeper or look-alike paths', () => {
    expect(decideRoute({ role: 'applicant' }, '/my-cases/a/b')).toEqual({ redirect: '/my-cases' })
    expect(decideRoute({ role: 'officer' }, '/work-queue/a/b')).toEqual({ redirect: '/work-queue' })
    expect(decideRoute({ role: 'applicant' }, '/my-casesx')).toEqual({ redirect: '/my-cases' })
  })
})
