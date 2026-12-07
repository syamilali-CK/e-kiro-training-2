import { zodResolver } from '@hookform/resolvers/zod'
import { useNavigate } from '@tanstack/react-router'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { z } from 'zod'
import { ApiError } from '../api/client'
import { ROLE_HOME } from '../auth/routeGuard'
import { useLogin } from '../auth/session'

const loginSchema = z.object({
  email: z.string().trim().min(1, 'Email is required').email('Enter a valid email address'),
  password: z.string().min(1, 'Password is required'),
})

type LoginValues = z.infer<typeof loginSchema>

/** Formats the lock end time as a local HH:MM string. */
export function formatLockMessage(lockedUntil: unknown): string {
  if (typeof lockedUntil === 'string') {
    const date = new Date(lockedUntil)
    if (!Number.isNaN(date.getTime())) {
      const time = date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false })
      return `This account is locked. Try again after ${time}.`
    }
  }
  return 'This account is locked. Try again later.'
}

export function LoginPage() {
  const navigate = useNavigate()
  const loginMutation = useLogin()
  const [formError, setFormError] = useState<string | null>(null)

  const {
    register,
    handleSubmit,
    setError,
    formState: { errors },
  } = useForm<LoginValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: '', password: '' },
  })

  const onSubmit = handleSubmit(async (values) => {
    setFormError(null)
    try {
      const user = await loginMutation.mutateAsync(values)
      await navigate({ to: ROLE_HOME[user.role] as '/my-cases' })
    } catch (error) {
      if (!(error instanceof ApiError)) {
        setFormError('Something went wrong. Try again.')
        return
      }
      if (error.status === 401) {
        setFormError(error.message || 'Invalid email or password')
      } else if (error.status === 423) {
        const body = error.body as { locked_until?: unknown } | null
        setFormError(formatLockMessage(body?.locked_until))
      } else if (error.status === 422) {
        let mapped = false
        for (const e of error.errors) {
          if (e.field === 'email' || e.field === 'password') {
            setError(e.field, { type: 'server', message: e.message })
            mapped = true
          }
        }
        if (!mapped) setFormError('Check the form and try again.')
      } else if (error.status === 0) {
        setFormError('Cannot reach the server')
      } else {
        setFormError('Something went wrong. Try again.')
      }
    }
  })

  return (
    <main className="mx-auto mt-16 max-w-sm p-4">
      <h1 className="mb-4 text-2xl font-semibold">Log in</h1>
      <form onSubmit={onSubmit} noValidate className="space-y-4">
        {formError && (
          <div role="alert" data-testid="form-error" className="rounded bg-red-50 p-3 text-red-700">
            {formError}
          </div>
        )}
        <div>
          <label htmlFor="email" className="block text-sm font-medium">
            Email
          </label>
          <input
            id="email"
            type="email"
            autoComplete="username"
            aria-invalid={errors.email ? 'true' : 'false'}
            aria-describedby={errors.email ? 'email-error' : undefined}
            className="mt-1 w-full rounded border p-2"
            {...register('email')}
          />
          {errors.email && (
            <p id="email-error" role="alert" className="mt-1 text-sm text-red-700">
              {errors.email.message}
            </p>
          )}
        </div>
        <div>
          <label htmlFor="password" className="block text-sm font-medium">
            Password
          </label>
          <input
            id="password"
            type="password"
            autoComplete="current-password"
            aria-invalid={errors.password ? 'true' : 'false'}
            aria-describedby={errors.password ? 'password-error' : undefined}
            className="mt-1 w-full rounded border p-2"
            {...register('password')}
          />
          {errors.password && (
            <p id="password-error" role="alert" className="mt-1 text-sm text-red-700">
              {errors.password.message}
            </p>
          )}
        </div>
        <button
          type="submit"
          disabled={loginMutation.isPending}
          className="w-full rounded bg-blue-700 p-2 text-white disabled:opacity-60"
        >
          Log in
        </button>
      </form>
    </main>
  )
}
