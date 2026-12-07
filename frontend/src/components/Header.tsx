import { useNavigate } from '@tanstack/react-router'
import { useLogout, useMe } from '../auth/session'

/** Shown on every page while a session exists. */
export function Header() {
  const { data: user } = useMe()
  const navigate = useNavigate()
  const logoutMutation = useLogout()

  if (!user) return null

  const onLogout = async () => {
    try {
      await logoutMutation.mutateAsync()
    } catch {
      // The hook's onSettled already cleared the cache; navigate regardless.
    }
    await navigate({ to: '/login' })
  }

  return (
    <header className="flex items-center justify-between border-b bg-white p-3">
      <span className="font-medium">{user.name}</span>
      <button type="button" onClick={() => void onLogout()} className="rounded border px-3 py-1">
        Log out
      </button>
    </header>
  )
}
