import { queryOptions, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { getMe, login, logout, type User } from '../api/auth'

export const ME_KEY = ['me'] as const

/** The session state: the current user, or null when logged out. */
export const meQueryOptions = queryOptions<User | null>({
  queryKey: ME_KEY,
  queryFn: getMe,
  staleTime: 30_000,
  retry: false,
})

export function useMe() {
  return useQuery(meQueryOptions)
}

export function useLogin() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: login,
    onSuccess: (user) => {
      queryClient.setQueryData<User | null>(ME_KEY, user)
    },
  })
}

/**
 * Logs out on the server. On success or failure the whole cache is cleared and
 * `me` is set to null. The caller navigates to /login.
 */
export function useLogout() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: logout,
    onSettled: () => {
      queryClient.clear()
      queryClient.setQueryData<User | null>(ME_KEY, null)
    },
  })
}
