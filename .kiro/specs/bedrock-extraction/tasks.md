# Implementation Plan: bedrock-extraction

## Overview

Add an optional Amazon Bedrock extractor behind `EXTRACTION_PROVIDER` (default `mock`), a new "unreadable" Flag for `place_of_death`, a "failed" extraction status, the TRN-0002 sample, and the matching Frontend display. Implementation language: Python (FastAPI backend, Hypothesis for property tests) and TypeScript (React, Vitest).

Rules for every task:

- Do not edit any existing test file or `sample-data/expected-fields.json`. Put new tests in new files. Put the shared stub and fixtures in a new helper module that the new tests import.
- No test makes a real Bedrock call. Use the stub client, and patch `socket.socket` to raise in the Bedrock tests.
- Use fictional data only. Never log or print document text, field values, Source_Text, IC numbers or the Bedrock key.
- Never read or commit `.env`. Put new variables in `.env.example` only.
- After the backend dependency change, rebuild once with `docker compose build backend`, then run tests with `docker compose exec -T backend pytest`.

## Tasks

- [x] 1. Configuration and environment
  - [x] 1.1 Add Bedrock settings and the provider switch
    - Add `boto3>=1.39,<2` to `backend/requirements.txt`
    - Add `EXTRACTION_PROVIDER` (default `mock`, empty means `mock`), `AWS_BEARER_TOKEN_BEDROCK` (`SecretStr`), `AWS_REGION`, `BEDROCK_MODEL_ID` and `BEDROCK_TIMEOUT_SECONDS` (1 to 120, default 30) to `Settings` in `backend/app/config.py`
    - Add `ConfigError`. Extend `load_settings()` to turn provider and timeout validation errors into a message that names the variable and never echoes the input, and to list every unset or empty Bedrock variable when the provider is `bedrock`. Make `get_settings()` print the message and exit non-zero for `ConfigError`
    - Add the five variables to `.env.example` with fictional placeholders and the comments from the design
    - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 1.7, 1.8, 2.1, 2.2, 2.3, 2.4, 2.5, 2.6, 2.8_

  - [x] 1.2 Write property test for Bedrock settings validation
    - **Property 2: Bedrock settings validation names exactly what is wrong**
    - **Validates: Requirements 2.2, 2.3, 2.4**

- [x] 2. Check_Engine, data model and API schema
  - [x] 2.1 Add the `place_of_death` rule and the "unreadable" Flag
    - In `backend/app/services/check_engine.py` add `OPTIONAL_FIELD_ORDER`, `KIND_UNREADABLE`, the fixed message and the label. Keep `FIELD_ORDER` unchanged
    - Emit one "unreadable" Flag when `place_of_death` has an empty value and a non-empty Source_Text, and no other Flag for that field. Keep the "uncertain" rule for a non-empty Low value. Never emit "missing" or "mismatch" for it
    - Leave the code path for the three original fields identical
    - _Requirements: 6.1, 6.2, 6.3, 6.4, 6.5, 6.6, 6.7, 6.8_

  - [x] 2.2 Write property test for the place of death rule
    - **Property 7: Place of death follows the reference rule**
    - **Validates: Requirements 6.2, 6.3, 6.4, 6.5, 6.6, 6.7**

  - [x] 2.3 Write property test that original-field Flags are unchanged
    - **Property 8: Flags for the original fields are unchanged**
    - Compare `run_checks` with a frozen copy of the pre-change rule inside the test file
    - **Validates: Requirements 6.8**

  - [x] 2.4 Add the model changes, migration and schema fields
    - Add `Document.extraction_status` and widen the three CHECK constraints in `backend/app/models.py`
    - Write `backend/alembic/versions/0003_bedrock_extraction.py` as designed, with a `downgrade()` that removes rows using the new values first
    - Add `extraction_status` and the computed `extraction_notice` to `DocumentOut`, and the `place_of_death` label ("Place of death") to `FIELD_LABELS` in `backend/app/schemas.py`
    - Add `ALL_FIELD_ORDER` to `backend/app/services/mock_extractor.py` and use it in `extract` and in `load_expected` field-name validation. Keep `FIELD_ORDER` unchanged
    - _Requirements: 5.7, 5.11, 5.12, 6.9, 7.2_

  - [x] 2.5 Write migration test
    - Apply `0003` to a database at `0002`. Check that the new field name, Flag kind and extraction status insert, that other values are rejected, and that existing documents read as "extracted"
    - _Requirements: 6.9_

- [x] 3. Extractor interface and Bedrock extractor
  - [x] 3.1 Create the extractor interface and selector
    - Create `backend/app/services/extractor.py` with `REASONS`, `ExtractionFailed`, the `Extractor` protocol, `MockExtractor` (wraps `load_expected` and `extract`, reads `SAMPLE_DATA_DIR` per call, lets `ExpectedFileError` propagate) and a cached `get_extractor()`
    - _Requirements: 1.1, 1.2, 1.3, 1.5, 1.6, 1.7_

  - [x] 3.2 Implement the Bedrock client factory and extractor
    - Create `backend/app/services/bedrock_client.py` with `make_bedrock_client(settings)` using `region_name`, connect and read timeouts, and one attempt. Pass no credentials
    - Create `backend/app/services/bedrock_extractor.py`: input guards (`.txt`, UTF-8, 50 000 characters), one `converse` call with the system prompt and forced `report_fields` tool, error mapping to `timeout` and `provider_error`, and the strict `parse_response` with the Source_Text substring check, date check and fixed field order
    - Call the factory through the module so tests can replace it. Raise only reason codes, never document text or exception messages
    - _Requirements: 2.1, 2.6, 3.1, 3.2, 3.3, 3.4, 3.5, 3.6, 3.7, 3.8, 3.10, 4.1, 4.2, 4.3, 4.4, 4.5, 4.6, 4.7, 4.8, 5.1, 5.2, 5.3, 5.4, 5.5, 5.9_

  - [x] 3.3 Write property test for provider selection
    - **Property 1: Provider selection follows the reference rule**
    - **Validates: Requirements 1.1, 1.2, 1.3, 1.4**

  - [x] 3.4 Write property test for valid model answers
    - **Property 3: Valid model answers map to the mock's shape**
    - **Validates: Requirements 3.5, 3.6, 4.6, 4.8**

  - [x] 3.5 Write property test for invalid model answers
    - **Property 4: Invalid model answers are rejected**
    - **Validates: Requirements 3.7, 4.1, 4.2, 4.3, 4.4, 4.7**

  - [x] 3.6 Write property test for the input guards
    - **Property 5: Input guards stop the call**
    - **Validates: Requirements 5.4, 5.5**

  - [x] 3.7 Write example tests for the switch and the request
    - Create the shared helper module with `StubBedrockClient` and the fixture that replaces `make_bedrock_client`, clears the `get_extractor` cache and patches `socket.socket` to raise
    - Selector cases: unset, empty, `mock`, `bedrock`, invalid value. With `mock`, assert the factory is never called and no AWS variable is needed. Assert the provider does not change after start
    - Request shape: one call with the configured model ID, forced `report_fields` tool, a system prompt that calls the document data, a schema with only the four fields, and a client built with the configured timeout and one attempt
    - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 1.7, 2.5, 3.1, 3.2, 3.3, 3.4, 10.1, 10.2, 10.3_

- [x] 4. Checkpoint: extractor and Check_Engine
  - Run the full backend suite. All existing tests must pass unchanged. Ask the user if questions arise.

- [x] 5. Integrate with the upload flow
  - [x] 5.1 Add the extraction failure log helper
    - Add `log_extraction_failed(document_id, case_id, provider, reason)` to `backend/app/logging_utils.py`. Replace a reason outside `REASONS` with `provider_error`. Accept no text, exception or value
    - _Requirements: 9.1, 9.2, 9.3_

  - [x] 5.2 Use the selected extractor in the document service
    - In `backend/app/services/document_service.py` call `get_extractor().extract_document(filename, content)`. On `ExtractionFailed` store no fields and no Flags, skip `run_checks` and set `extraction_status` to `failed`. Otherwise set `extracted`. Keep the transaction and file cleanup unchanged
    - Call `log_extraction_failed` after the commit for a failed Document
    - _Requirements: 3.9, 5.1, 5.2, 5.3, 5.6, 5.8, 5.10, 5.11, 5.12, 9.2, 9.4, 9.5_

  - [x] 5.3 Run the upload in a worker thread
    - In `backend/app/routers/documents.py` call `document_service.create_document` through `run_in_threadpool`. Keep the status codes and error mapping, including 503 for `ExpectedFileError`
    - _Requirements: 1.6, 5.6_

  - [x] 5.4 Write property test for failed Documents
    - **Property 6: Every failure is stored as a failed Document**
    - **Validates: Requirements 5.1, 5.2, 5.3, 5.6, 5.7, 5.8**

  - [x] 5.5 Write property test for leak-free logs and responses
    - **Property 9: No document content, key or provider error text leaves the system**
    - **Validates: Requirements 2.7, 9.1, 9.2**

  - [x] 5.6 Write end-to-end example tests
    - TRN-0002 with the stub returning the content of `sample-data/trn-0002-expected.json`: 201, status `extracted`, three read fields with Source_Text, `place_of_death` with an empty value, and exactly one Flag, `unreadable` on `place_of_death`. The same upload under `mock` returns no fields
    - Each failure path through the endpoint: client error, read timeout, truncated answer, unknown field, unsupported Source_Text, bad date, `.pdf` upload, invalid UTF-8, 50 001 characters. Assert 201, `failed`, the notice, no field rows, no Flag rows, the file stored, the Case unchanged, one stub call (none for input guards), and no fallback to `expected-fields.json`
    - Assert under `mock` that every Document has status `extracted` and that the stub factory is not called
    - Assert that no captured log record contains the document text, a value, a Source_Text or the bearer key value
    - _Requirements: 3.8, 3.9, 5.1, 5.2, 5.3, 5.4, 5.5, 5.6, 5.7, 5.8, 5.9, 5.10, 5.11, 5.12, 8.6, 8.7, 9.1, 9.2, 10.2, 10.4, 10.5, 10.6, 10.7_

- [x] 6. Sample data and documentation
  - [x] 6.1 Add the TRN-0002 sample
    - Create `sample-data/trn-0002-death-certificate.txt` and `sample-data/trn-0002-expected.json` with the content in the design
    - Add a TRN-0002 section to `sample-data/README.md`: the case to register, the Document type, the expected Flag, the steps to run with `bedrock`, the note that the mock returns no fields for this file, and the note that the Source_Text wording can vary slightly
    - Do not edit `sample-data/expected-fields.json`
    - _Requirements: 8.1, 8.2, 8.3, 8.4, 8.5, 8.6_

  - [x] 6.2 Write smoke tests for files and configuration
    - Check that `.env.example` lists the five variables with `EXTRACTION_PROVIDER=mock` and no real key, that both TRN-0002 files exist, use the README case values and only fictional names and IC numbers, and that the code creates only a `bedrock-runtime` client
    - _Requirements: 1.8, 2.8, 3.10, 8.1, 8.2, 8.3, 8.4_

- [x] 7. Frontend display
  - [x] 7.1 Show failed extraction, place of death and the unreadable Flag
    - Add optional `extraction_status` and `extraction_notice` to the document type in `frontend/src/api/documents.ts`. Treat a missing status as `extracted`
    - Add the "Unreadable" label to `FlagBadge.tsx` and `constants.ts`
    - In `DocumentCard.tsx` show the notice instead of the field table and instead of "No issues found." for a failed Document, and show the Source_Text with "Could not be read" for an unreadable `place_of_death`
    - Add no edit, dismiss, approve or reject control
    - _Requirements: 7.1, 7.2, 7.3, 7.4, 7.5, 7.6, 7.7, 7.8_

  - [x] 7.2 Write component tests
    - Cover: the failed card, the unreadable row with its badge, the "Place of death" label, the absence of approve, reject, edit and dismiss controls, identical output for applicant and officer views, and a Document with no `extraction_status` rendering as before
    - _Requirements: 7.1, 7.2, 7.3, 7.4, 7.5, 7.6, 7.7, 7.8_

- [x] 8. Final checkpoint
  - Run `docker compose exec -T backend pytest` and `docker compose exec -T frontend npm run test -- --run`. Confirm no existing test file changed (`git diff --stat` on `backend/tests` and `frontend/src` test files shows additions only). Ask the user if questions arise.

## Notes

- Tasks marked `*` are optional property tests. The example tests in 3.7 and 5.6 are required and already cover the switch and the failure path.
- Each property test carries the comment `Feature: bedrock-extraction, Property N: <title>` and runs at least 100 examples.
- The model's wording in a real Bedrock run is not deterministic, so the TRN-0002 check against real Bedrock is a manual step described in `sample-data/README.md`.

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1", "2.1", "2.4", "6.1"] },
    { "id": 1, "tasks": ["1.2", "2.2", "2.3", "2.5", "3.1", "5.1", "7.1"] },
    { "id": 2, "tasks": ["3.2", "7.2"] },
    { "id": 3, "tasks": ["3.3", "3.4", "3.5", "3.6", "3.7"] },
    { "id": 4, "tasks": ["4", "5.2"] },
    { "id": 5, "tasks": ["5.3"] },
    { "id": 6, "tasks": ["5.4", "5.5", "5.6", "6.2"] },
    { "id": 7, "tasks": ["8"] }
  ]
}
```
