import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useRef, useState } from 'react'
import { useFieldArray, useForm, type Resolver } from 'react-hook-form'
import { createCase, getCase, updateCase, type CaseOut, type CasePayload } from '../api/cases'
import { ApiError } from '../api/client'
import { makeDraftCaseSchema, makeStrictCaseSchema } from './caseSchema'
import { RELATIONSHIPS, STATES, STATUS_LABELS } from './constants'

export interface CaseFormValues {
  deceased_name: string
  deceased_ic: string
  date_of_death: string
  state_of_residence: string
  applicant_relationship: string
  heirs: { name: string; relationship: string }[]
}

type Mode = 'draft' | 'submit'

const EMPTY_HEIR = { name: '', relationship: '' }

const EMPTY_VALUES: CaseFormValues = {
  deceased_name: '',
  deceased_ic: '',
  date_of_death: '',
  state_of_residence: '',
  applicant_relationship: '',
  heirs: [EMPTY_HEIR],
}

function toFormValues(c: CaseOut): CaseFormValues {
  return {
    deceased_name: c.deceased_name,
    deceased_ic: c.deceased_ic ?? '',
    date_of_death: c.date_of_death ?? '',
    state_of_residence: c.state_of_residence ?? '',
    applicant_relationship: c.applicant_relationship ?? '',
    heirs: c.heirs.map((h) => ({ name: h.name ?? '', relationship: h.relationship ?? '' })),
  }
}

/**
 * Builds the request body. Drafts omit empty optional fields and fully empty
 * heir rows, because the backend rejects present-but-empty strings in drafts.
 */
export function buildPayload(values: CaseFormValues, submit: boolean): CasePayload {
  if (submit) {
    return {
      submit: true,
      deceased_name: values.deceased_name.trim(),
      deceased_ic: values.deceased_ic,
      date_of_death: values.date_of_death,
      state_of_residence: values.state_of_residence,
      applicant_relationship: values.applicant_relationship,
      heirs: values.heirs.map((h) => ({ name: h.name.trim(), relationship: h.relationship })),
    }
  }
  const payload: CasePayload = {
    submit: false,
    deceased_name: values.deceased_name.trim(),
    heirs: [],
  }
  if (values.deceased_ic) payload.deceased_ic = values.deceased_ic
  if (values.date_of_death) payload.date_of_death = values.date_of_death
  if (values.state_of_residence) payload.state_of_residence = values.state_of_residence
  if (values.applicant_relationship) payload.applicant_relationship = values.applicant_relationship
  for (const h of values.heirs) {
    const name = (h.name ?? '').trim()
    if (!name && !h.relationship) continue
    const heir: { name?: string; relationship?: string } = {}
    if (name) heir.name = name
    if (h.relationship) heir.relationship = h.relationship
    payload.heirs.push(heir)
  }
  return payload
}

export interface CaseFormProps {
  /** Id of an existing draft to edit; omit for a new case. */
  caseId?: string | null
  onClose: () => void
  /** Called after a successful save or submit. */
  onSaved?: (saved: CaseOut) => void
}

export function CaseForm({ caseId = null, onClose, onSaved }: CaseFormProps) {
  const existing = useQuery({
    queryKey: ['case', caseId],
    queryFn: () => getCase(caseId as string),
    enabled: caseId !== null,
    staleTime: 0,
    gcTime: 0,
  })

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="case-form-title"
        className="max-h-full w-full max-w-2xl overflow-y-auto rounded bg-white p-6 shadow"
      >
        {caseId !== null && existing.isPending ? (
          <p>Loading…</p>
        ) : caseId !== null && existing.isError ? (
          <div>
            <p role="alert" className="text-red-700">
              {existing.error instanceof ApiError && existing.error.status === 404
                ? 'Case not found'
                : 'Could not load the case.'}
            </p>
            <button type="button" onClick={onClose} className="mt-4 rounded border px-3 py-2">
              Close
            </button>
          </div>
        ) : (
          <CaseFormBody
            caseId={caseId}
            initial={existing.data ? toFormValues(existing.data) : EMPTY_VALUES}
            onClose={onClose}
            onSaved={onSaved}
          />
        )}
      </div>
    </div>
  )
}

interface BodyProps {
  caseId: string | null
  initial: CaseFormValues
  onClose: () => void
  onSaved?: (saved: CaseOut) => void
}

const FIELD_NAMES = new Set([
  'deceased_name',
  'deceased_ic',
  'date_of_death',
  'state_of_residence',
  'applicant_relationship',
])

function isFormField(path: string): boolean {
  return FIELD_NAMES.has(path) || /^heirs\.\d+\.(name|relationship)$/.test(path) || path === 'heirs'
}

function CaseFormBody({ caseId, initial, onClose, onSaved }: BodyProps) {
  const queryClient = useQueryClient()
  const modeRef = useRef<Mode>('submit')
  const [formError, setFormError] = useState<string | null>(null)
  const [confirmed, setConfirmed] = useState<CaseOut | null>(null)

  const resolver: Resolver<CaseFormValues> = (values, context, options) => {
    const schema = modeRef.current === 'draft' ? makeDraftCaseSchema() : makeStrictCaseSchema()
    return zodResolver(schema)(values, context, options) as ReturnType<Resolver<CaseFormValues>>
  }

  const {
    register,
    control,
    handleSubmit,
    setError,
    formState: { errors },
  } = useForm<CaseFormValues>({ resolver, defaultValues: initial })

  const { fields, append, remove } = useFieldArray({ control, name: 'heirs' })

  const save = useMutation({
    mutationFn: ({ payload }: { payload: CasePayload }) =>
      caseId ? updateCase(caseId, payload) : createCase(payload),
  })

  const send = (mode: Mode) => {
    const run = handleSubmit(async (values) => {
      setFormError(null)
      try {
        const saved = await save.mutateAsync({ payload: buildPayload(values, mode === 'submit') })
        await queryClient.invalidateQueries({ queryKey: ['cases'] })
        onSaved?.(saved)
        if (mode === 'submit') setConfirmed(saved)
        else onClose()
      } catch (error) {
        if (!(error instanceof ApiError)) {
          setFormError('Could not save. Try again.')
        } else if (error.status === 422) {
          let unmapped = false
          for (const e of error.errors) {
            if (isFormField(e.field)) {
              setError(e.field as never, { type: 'server', message: e.message })
            } else {
              unmapped = true
            }
          }
          if (unmapped || error.errors.length === 0) setFormError('Check the form and try again.')
        } else if (error.status === 409) {
          setFormError('This case can no longer be edited')
          await queryClient.invalidateQueries({ queryKey: ['cases'] })
        } else if (error.status === 404) {
          setFormError('Case not found')
        } else if (error.status === 0) {
          setFormError('Cannot reach the server')
        } else {
          setFormError('Could not save. Try again.')
        }
      }
    })
    return (event?: React.BaseSyntheticEvent) => {
      modeRef.current = mode
      return run(event)
    }
  }

  if (confirmed) {
    return (
      <div data-testid="case-confirmation">
        <h2 id="case-form-title" className="mb-4 text-xl font-semibold">
          Case submitted
        </h2>
        <dl className="space-y-2">
          <div>
            <dt className="text-sm font-medium">Reference number</dt>
            <dd data-testid="reference-number">{confirmed.reference_number}</dd>
          </div>
          <div>
            <dt className="text-sm font-medium">Status</dt>
            <dd data-testid="case-status">{confirmed.status_label || STATUS_LABELS[confirmed.status]}</dd>
          </div>
        </dl>
        <button type="button" onClick={onClose} className="mt-6 rounded bg-blue-700 px-4 py-2 text-white">
          Close
        </button>
      </div>
    )
  }

  const heirsErrors = errors.heirs as
    | ({ message?: string; root?: { message?: string } } & Record<number, unknown>)
    | undefined
  const heirsRootMessage = heirsErrors?.root?.message ?? heirsErrors?.message

  const fieldError = (id: string, message?: string) =>
    message ? (
      <p id={`${id}-error`} role="alert" className="mt-1 text-sm text-red-700">
        {message}
      </p>
    ) : null

  const inputClass = 'mt-1 w-full rounded border p-2'

  return (
    <form onSubmit={send('submit')} noValidate className="space-y-4">
      <h2 id="case-form-title" className="text-xl font-semibold">
        {caseId ? 'Edit draft case' : 'Register a new case'}
      </h2>

      {formError && (
        <div role="alert" data-testid="form-error" className="rounded bg-red-50 p-3 text-red-700">
          {formError}
        </div>
      )}

      <div>
        <label htmlFor="deceased_name" className="block text-sm font-medium">
          Deceased full name
        </label>
        <input
          id="deceased_name"
          type="text"
          aria-invalid={errors.deceased_name ? 'true' : 'false'}
          aria-describedby={errors.deceased_name ? 'deceased_name-error' : undefined}
          className={inputClass}
          {...register('deceased_name')}
        />
        {fieldError('deceased_name', errors.deceased_name?.message)}
      </div>

      <div>
        <label htmlFor="deceased_ic" className="block text-sm font-medium">
          Deceased IC number
        </label>
        <input
          id="deceased_ic"
          type="text"
          placeholder="000000-00-0000"
          aria-invalid={errors.deceased_ic ? 'true' : 'false'}
          aria-describedby={errors.deceased_ic ? 'deceased_ic-error' : undefined}
          className={inputClass}
          {...register('deceased_ic')}
        />
        {fieldError('deceased_ic', errors.deceased_ic?.message)}
      </div>

      <div>
        <label htmlFor="date_of_death" className="block text-sm font-medium">
          Date of death
        </label>
        <input
          id="date_of_death"
          type="date"
          aria-invalid={errors.date_of_death ? 'true' : 'false'}
          aria-describedby={errors.date_of_death ? 'date_of_death-error' : undefined}
          className={inputClass}
          {...register('date_of_death')}
        />
        {fieldError('date_of_death', errors.date_of_death?.message)}
      </div>

      <div>
        <label htmlFor="state_of_residence" className="block text-sm font-medium">
          State of last residence
        </label>
        <select
          id="state_of_residence"
          aria-invalid={errors.state_of_residence ? 'true' : 'false'}
          aria-describedby={errors.state_of_residence ? 'state_of_residence-error' : undefined}
          className={inputClass}
          {...register('state_of_residence')}
        >
          <option value="">Select a state</option>
          {STATES.map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>
        {fieldError('state_of_residence', errors.state_of_residence?.message)}
      </div>

      <div>
        <label htmlFor="applicant_relationship" className="block text-sm font-medium">
          Your relationship to the deceased
        </label>
        <select
          id="applicant_relationship"
          aria-invalid={errors.applicant_relationship ? 'true' : 'false'}
          aria-describedby={errors.applicant_relationship ? 'applicant_relationship-error' : undefined}
          className={inputClass}
          {...register('applicant_relationship')}
        >
          <option value="">Select a relationship</option>
          {RELATIONSHIPS.map((r) => (
            <option key={r} value={r}>
              {r}
            </option>
          ))}
        </select>
        {fieldError('applicant_relationship', errors.applicant_relationship?.message)}
      </div>

      <fieldset className="space-y-3">
        <legend className="text-sm font-medium">Declared heirs</legend>
        {heirsRootMessage && (
          <p role="alert" data-testid="heirs-error" className="text-sm text-red-700">
            {heirsRootMessage}
          </p>
        )}
        {fields.map((field, index) => {
          const rowErrors = errors.heirs?.[index]
          return (
            <div key={field.id} data-testid="heir-row" className="flex flex-wrap items-start gap-2">
              <div className="flex-1">
                <label htmlFor={`heirs.${index}.name`} className="block text-sm">
                  Heir {index + 1} name
                </label>
                <input
                  id={`heirs.${index}.name`}
                  type="text"
                  aria-invalid={rowErrors?.name ? 'true' : 'false'}
                  aria-describedby={rowErrors?.name ? `heirs.${index}.name-error` : undefined}
                  className={inputClass}
                  {...register(`heirs.${index}.name` as const)}
                />
                {fieldError(`heirs.${index}.name`, rowErrors?.name?.message)}
              </div>
              <div className="flex-1">
                <label htmlFor={`heirs.${index}.relationship`} className="block text-sm">
                  Heir {index + 1} relationship
                </label>
                <select
                  id={`heirs.${index}.relationship`}
                  aria-invalid={rowErrors?.relationship ? 'true' : 'false'}
                  aria-describedby={
                    rowErrors?.relationship ? `heirs.${index}.relationship-error` : undefined
                  }
                  className={inputClass}
                  {...register(`heirs.${index}.relationship` as const)}
                >
                  <option value="">Select a relationship</option>
                  {RELATIONSHIPS.map((r) => (
                    <option key={r} value={r}>
                      {r}
                    </option>
                  ))}
                </select>
                {fieldError(`heirs.${index}.relationship`, rowErrors?.relationship?.message)}
              </div>
              <button
                type="button"
                onClick={() => remove(index)}
                aria-label={`Remove heir ${index + 1}`}
                className="mt-6 rounded border px-3 py-2"
              >
                Remove
              </button>
            </div>
          )
        })}
        <button type="button" onClick={() => append({ ...EMPTY_HEIR })} className="rounded border px-3 py-2">
          Add heir
        </button>
      </fieldset>

      <div className="flex justify-end gap-2 pt-2">
        <button type="button" onClick={onClose} className="rounded border px-4 py-2">
          Cancel
        </button>
        <button
          type="button"
          onClick={() => void send('draft')()}
          disabled={save.isPending}
          className="rounded border px-4 py-2 disabled:opacity-60"
        >
          Save as draft
        </button>
        <button
          type="submit"
          disabled={save.isPending}
          className="rounded bg-blue-700 px-4 py-2 text-white disabled:opacity-60"
        >
          Submit
        </button>
      </div>
    </form>
  )
}
