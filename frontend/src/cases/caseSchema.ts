import { z } from 'zod'
import {
  IC_PATTERN,
  MAX_HEIRS,
  MAX_NAME_LENGTH,
  RELATIONSHIPS,
  STATES,
} from './constants'

/** Local calendar date as YYYY-MM-DD. */
export function localToday(now: Date = new Date()): string {
  const y = String(now.getFullYear()).padStart(4, '0')
  const m = String(now.getMonth() + 1).padStart(2, '0')
  const d = String(now.getDate()).padStart(2, '0')
  return `${y}-${m}-${d}`
}

function isValidIsoDate(value: string): boolean {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value)
  if (!match) return false
  const [y, m, d] = [Number(match[1]), Number(match[2]), Number(match[3])]
  const dt = new Date(Date.UTC(y, m - 1, d))
  return dt.getUTCFullYear() === y && dt.getUTCMonth() === m - 1 && dt.getUTCDate() === d
}

const nameField = (required: string) =>
  z
    .string({ required_error: required })
    .trim()
    .min(1, required)
    .max(MAX_NAME_LENGTH, `Must be at most ${MAX_NAME_LENGTH} characters`)

const icField = z
  .string({ required_error: 'IC number is required' })
  .min(1, 'IC number is required')
  .regex(IC_PATTERN, 'IC number must look like 900101-14-5678')

const dateField = (now: () => Date) =>
  z
    .string({ required_error: 'Date of death is required' })
    .min(1, 'Date of death is required')
    .refine(isValidIsoDate, 'Enter a valid date')
    .refine(
      (v) => !isValidIsoDate(v) || v <= localToday(now()),
      'Date of death cannot be in the future',
    )

const stateField = z.enum(STATES, {
  errorMap: (_issue, ctx) => ({
    message:
      ctx.data === undefined || ctx.data === null || ctx.data === ''
        ? 'State is required'
        : 'Select a state from the list',
  }),
})

const relationshipField = (message: string) =>
  z.enum(RELATIONSHIPS, {
    errorMap: () => ({ message }),
  })

/** Strict schema used for "Submit". Every field required. */
export function makeStrictCaseSchema(now: () => Date = () => new Date()) {
  return z.object({
    deceased_name: nameField('Deceased name is required'),
    deceased_ic: icField,
    date_of_death: dateField(now),
    state_of_residence: stateField,
    applicant_relationship: relationshipField('Relationship is required'),
    heirs: z
      .array(
        z.object({
          name: nameField('Heir name is required'),
          relationship: relationshipField('Heir relationship is required'),
        }),
      )
      .min(1, 'Add at least one heir')
      .max(MAX_HEIRS, `At most ${MAX_HEIRS} heirs are allowed`),
  })
}

/** Treat empty strings (untouched form inputs) as absent in draft mode. */
const blankToUndefined = (v: unknown) => (v === '' || v === null ? undefined : v)

/** Draft schema: only deceased_name is required; present values must be valid. */
export function makeDraftCaseSchema(now: () => Date = () => new Date()) {
  return z.object({
    deceased_name: nameField('Deceased name is required'),
    deceased_ic: z.preprocess(blankToUndefined, icField.optional()),
    date_of_death: z.preprocess(blankToUndefined, dateField(now).optional()),
    state_of_residence: z.preprocess(blankToUndefined, stateField.optional()),
    applicant_relationship: z.preprocess(
      blankToUndefined,
      relationshipField('Select a relationship from the list').optional(),
    ),
    heirs: z
      .array(
        z.object({
          name: z.preprocess(blankToUndefined, nameField('Heir name is required').optional()),
          relationship: z.preprocess(
            blankToUndefined,
            relationshipField('Select a relationship from the list').optional(),
          ),
        }),
      )
      .max(MAX_HEIRS, `At most ${MAX_HEIRS} heirs are allowed`)
      .optional(),
  })
}

export const strictCaseSchema = makeStrictCaseSchema()
export const draftCaseSchema = makeDraftCaseSchema()

export type StrictCaseValues = z.infer<typeof strictCaseSchema>
export type DraftCaseValues = z.infer<typeof draftCaseSchema>
