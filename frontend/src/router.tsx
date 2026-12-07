import type { QueryClient } from '@tanstack/react-query'
import {
  Outlet,
  createRootRouteWithContext,
  createRoute,
  createRouter,
  redirect,
} from '@tanstack/react-router'
import { setUnauthorizedHandler } from './api/client'
import { decideRoute } from './auth/routeGuard'
import { ME_KEY, meQueryOptions } from './auth/session'
import { Header } from './components/Header'
import { AdminPage } from './pages/AdminPage'
import { CaseDetailPage } from './pages/CaseDetailPage'
import { LoginPage } from './pages/LoginPage'
import { OfficerCaseViewPage } from './pages/OfficerCaseViewPage'
import { MyCasesPage } from './pages/MyCasesPage'
import { WorkQueuePage } from './pages/WorkQueuePage'

export interface RouterContext {
  queryClient: QueryClient
}

/** Shown while the current-user answer is pending. Renders no protected content. */
export function PendingScreen() {
  return (
    <div role="status" aria-live="polite" className="p-4 text-gray-600">
      Loading…
    </div>
  )
}

const rootRoute = createRootRouteWithContext<RouterContext>()({
  component: () => (
    <>
      <Header />
      <Outlet />
    </>
  ),
})

/** Shared guard: waits for `me`, then applies the pure access decision. */
async function guard({
  context,
  location,
}: {
  context: RouterContext
  location: { pathname: string }
}) {
  const user = await context.queryClient.ensureQueryData(meQueryOptions)
  const decision = decideRoute(user, location.pathname)
  if ('redirect' in decision) {
    throw redirect({ to: decision.redirect as '/login' })
  }
  return { user }
}

const indexRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/',
  beforeLoad: guard,
})
const loginRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/login',
  beforeLoad: guard,
  component: LoginPage,
})
const myCasesRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/my-cases',
  beforeLoad: guard,
  component: MyCasesPage,
})
const workQueueRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/work-queue',
  beforeLoad: guard,
  component: WorkQueuePage,
})
const caseDetailRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/my-cases/$caseId',
  beforeLoad: guard,
  component: CaseDetailPage,
})
const officerCaseRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/work-queue/$caseId',
  beforeLoad: guard,
  component: OfficerCaseViewPage,
})
const adminRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/admin',
  beforeLoad: guard,
  component: AdminPage,
})
// Unknown paths: logged-out visitors go to /login, users go to their home.
const unknownRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '$',
  beforeLoad: guard,
})

const routeTree = rootRoute.addChildren([
  indexRoute,
  loginRoute,
  myCasesRoute,
  workQueueRoute,
  caseDetailRoute,
  officerCaseRoute,
  adminRoute,
  unknownRoute,
])

export function createAppRouter(queryClient: QueryClient) {
  const router = createRouter({
    routeTree,
    context: { queryClient },
    defaultPendingComponent: PendingScreen,
    defaultPendingMs: 0,
    defaultPendingMinMs: 0,
  })

  // A 401 on a protected request clears the session state and returns to /login.
  setUnauthorizedHandler(() => {
    queryClient.setQueryData(ME_KEY, null)
    void router.navigate({ to: '/login' })
  })

  return router
}

declare module '@tanstack/react-router' {
  interface Register {
    router: ReturnType<typeof createAppRouter>
  }
}
