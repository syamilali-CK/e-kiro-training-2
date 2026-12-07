# Design Document

## Overview

This design adds document upload, mock AI extraction and automated checks to e-Faraid UC-01. An Applicant uploads a file to a Submitted_Case. The Backend validates the file, looks the file name up in `sample-data/expected-fields.json` (the mock extractor), runs three checks (missing, uncertain, mismatch) and stores the Document, its Extracted_Fields and its Flags in one transaction. Applicants and Officers read the result. Nobody can edit it.

The design extends the existing `backend/` and `frontend/` code from `login-and-registration` (routers, services, `models.py`, `schemas.py`, `deps.py`, `errors.py`, `logging_utils.py`, TanStack Router and Query). It adds one Alembic migration, one new router, three new backend services, two new Frontend pages and a `sample-data/` folder. Compose gains two mounts.

### Key decisions

| Decision | Choice | Why |
|---|---|---|
| Mock lookup key | Original file name, looked up in `expected-fields.json` | The mock must be deterministic and never read file content. The file name is the only stable key for sample files. The key is used only as a dictionary key, never as a path. |
| Check_Engine shape | A pure function `run_checks(document_type, fields, case) -> list[Flag]` with no database or file access | Pure code is easy to test against a reference model and guarantees the same input gives the same Flags. |
| Flags per field | At most one Flag of each kind per field. A "missing" Flag excludes the other two kinds | A missing field has no value to compare or doubt (Requirements 7.3 and 8.4). A field with a value can be both mismatching and Low confidence, and both findings are real, so the engine emits both (see Check_Engine below). |
| Uncertain definition | Confidence_Label "Low" with a non-empty value | The mock file supplies the label, so no numeric threshold is needed. |
| Name comparison | Trim, collapse whitespace, case-fold both sides, then compare for equality | Matches Requirement 8.1 and avoids false mismatches from spacing and capitalisation. No fuzzy matching, because a fuzzy rule would hide real differences from the officer. |
| IC comparison | Compare digits only | Matches Requirement 8.2. |
| File storage | Files on disk in a named Compose volume at `UPLOAD_DIR`, stored under `<uuid4>` names. The database stores metadata and the storage name | Keeps binary data out of PostgreSQL and survives container restarts (Requirement 11.6). A generated name removes path traversal risk (Requirements 3.10, 11.5). |
| Atomicity | Insert rows and write the file inside one request. On any failure delete the file and roll back | Requirement 3.6 says a rejected upload saves nothing, and 9.7 says flags are stored with the Document. |
| Size check | Read at most `5 MB + 1 byte` from the upload stream, then reject on overflow | Requirement 3.7. The framework still spools the multipart body to a temporary file, which is acceptable for a training prototype. |
| Content check | Verify the leading signature bytes for PDF, JPG and PNG. TXT needs no signature | Requirement 3.5 stops a renamed executable from being stored as `.png`. The check is a signature test only, not a full parse. |
| Expected-file errors | A missing, unreadable or invalid file returns 503 and saves nothing | A configuration fault must not look like an empty extraction. |
| Officer endpoint | `GET /api/work-queue/{case_id}` returns the case details and all documents | Keeps the officer's read path under the existing `/work-queue` prefix and role guard. |

### Out of scope

Real OCR or AI calls, officer corrections and case validation (Module 3), faraid calculation, investigation reports, estate distribution, replacing or deleting a Document, downloading the original file.

## Architecture

```mermaid
flowchart LR
    Browser -->|"multipart POST /api/cases/{id}/documents"| API["backend: Document_API"]
    API --> Val["Upload_Validator"]
    Val --> Ext["Mock_Extractor"]
    Ext -->|"read-only mount /sample-data"| JSON[("expected-fields.json")]
    Ext --> Chk["Check_Engine (pure)"]
    Chk --> Svc["document_service: one transaction"]
    Svc --> DB[("PostgreSQL: documents, document_fields, document_flags")]
    Svc --> Disk[("uploads volume /data/uploads/uuid")]
```

Upload sequence:

```mermaid
sequenceDiagram
    participant F as Frontend
    participant A as Document_API
    participant V as Upload_Validator
    participant E as Mock_Extractor
    participant C as Check_Engine
    participant D as PostgreSQL
    participant S as Disk
    F->>A: POST multipart (file, document_type)
    A->>A: session, role, document_type, case ownership and status
    A->>V: read up to limit+1 bytes, check type, size, empty, signature
    alt rejected
        A-->>F: 415, 413 or 422, nothing saved
    else accepted
        A->>E: extract(original file name)
        E-->>A: fields (or 503 if the file is unusable)
        A->>C: run_checks(document_type, fields, case)
        C-->>A: flags
        A->>D: insert document, fields, flags (not committed)
        A->>S: write file as uuid name
        A->>D: commit
        A-->>F: 201 Document with fields and flags
    end
```

If the disk write or the commit fails, the service deletes any file it wrote and rolls back, so no half-saved Document exists.

### Repository changes

```
sample-data/
  README.md                       # the fictional case to register, and what each file demonstrates
  expected-fields.json
  death-certificate-clean.pdf
  death-certificate-name-mismatch.jpg
  death-certificate-missing-date.pdf
  ic-copy-clean.png
  ic-copy-ic-mismatch.png
  ic-copy-low-confidence.jpg
  other-letter.txt
backend/
  alembic/versions/0002_documents.py
  app/models.py                   # + Document, DocumentField, DocumentFlag
  app/schemas.py                  # + DocumentOut, FieldOut, FlagOut, OfficerCaseOut
  app/routers/documents.py        # upload + list for applicants
  app/routers/cases.py            # unchanged
  app/routers/work_queue.py       # or existing router: + GET /work-queue/{case_id}
  app/services/upload_validator.py
  app/services/mock_extractor.py
  app/services/check_engine.py
  app/services/document_service.py
  requirements.txt                # + python-multipart
  tests/
frontend/src/
  api/documents.ts
  documents/DocumentsSection.tsx, UploadForm.tsx, DocumentCard.tsx, FlagBadge.tsx, constants.ts
  pages/CaseDetailPage.tsx, OfficerCaseViewPage.tsx
docker-compose.yml                # + two volumes on backend
.env.example                      # + UPLOAD_DIR, SAMPLE_DATA_DIR
```

## Components and Interfaces

### Backend API

All paths are under `/api`. Errors use the existing shape `{ "detail": "...", "errors": [ { "field": "...", "message": "..." } ] }`.

| Method and path | Role | Purpose | Success | Errors |
|---|---|---|---|---|
| `POST /cases/{case_id}/documents` | Applicant, owner | Upload one file (multipart: `file`, `document_type`) | 201 `DocumentOut` | 401, 403, 404, 409, 413, 415, 422, 503 |
| `GET /cases/{case_id}/documents` | Applicant, owner | Documents of the case, newest first | 200 `DocumentOut[]` | 401, 403, 404 |
| `GET /work-queue/{case_id}` | Officer | Case details and all documents | 200 `OfficerCaseOut` | 401, 403, 404 |

No `PUT`, `PATCH` or `DELETE` exists on documents, so they return 405 (Requirements 5.8, 12.3). No route serves stored files (11.4).

Order of checks in the upload handler, so the first failing rule decides the status:

1. Session (401) then role (403).
2. Case lookup. A case that does not exist or belongs to another user returns 404. A Draft returns 409.
3. Form fields: only `file` and `document_type` are allowed, any other field returns 422. `document_type` must be `death_certificate`, `ic_copy` or `other`, else 422.
4. File validation (below).
5. Extraction, then checks, then the transaction.

The Document_Type is sent as the lowercase code and shown to people as "Death certificate", "IC copy" and "Other".

#### Upload_Validator (`services/upload_validator.py`)

`validate_upload(filename, stream) -> bytes` reads at most `MAX_BYTES + 1` bytes (`MAX_BYTES = 5 * 1024 * 1024`) and raises a typed error:

| Condition | Status | Message |
|---|---|---|
| Extension not in `.pdf .jpg .jpeg .png .txt` (case-insensitive) | 415 | "Unsupported file type. Allowed types: PDF, JPG, PNG, TXT." |
| More than `MAX_BYTES` bytes | 413 | "File is too large. The limit is 5 MB." |
| Zero bytes | 422 | "The file is empty." |
| `.pdf` not starting with `%PDF-`; `.jpg` or `.jpeg` not starting with `FF D8 FF`; `.png` not starting with `89 50 4E 47 0D 0A 1A 0A` | 415 | "The file content does not match its type." |

The type check runs first and does not read the body, so an unsupported file never needs to be read in full. The size check runs before the empty and signature checks. A file of exactly `MAX_BYTES` is accepted. The Frontend repeats the type and size rules before sending (Requirement 3.9), using the same messages.

#### Mock_Extractor (`services/mock_extractor.py`)

- `load_expected(path) -> dict` reads and validates `expected-fields.json` on each call (the file is small, and edits show without a restart). It raises `ExpectedFileError` when the file is missing, is not valid JSON, lacks the `documents` object, has a field name outside `full_name`, `ic_number`, `date_of_death`, or has a Confidence_Label outside `High`, `Medium`, `Low`. The router maps `ExpectedFileError` to 503 with a message that names the problem and no stack trace.
- `extract(filename, expected) -> list[ExtractedField]` returns the entry's fields in a fixed order (`full_name`, `ic_number`, `date_of_death`), or an empty list when the name has no entry (Requirement 4.3).
- It imports no HTTP or AI library and opens no socket (Requirement 4.2).

#### Check_Engine (`services/check_engine.py`)

`run_checks(document_type, fields, case) -> list[Flag]` is pure. `fields` maps field name to `(value, source_text, confidence)`. `case` supplies `deceased_name` and `deceased_ic`.

For each field name in the fixed order:

1. **Missing**: the field name is a Required_Field of the Document_Type and the field is absent or its value is empty after trimming. Emit "missing" and skip the other checks for this field.
2. **Mismatch**: the field is `full_name` or `ic_number`, the Document_Type is not "other", the value is non-empty, and the normalised value differs from the case value. Emit "mismatch".
3. **Uncertain**: the value is non-empty and the label is "Low". Emit "uncertain".

Steps 2 and 3 are independent, so one field can carry a "mismatch" and an "uncertain" Flag. A field never carries "missing" together with another Flag. For a field name that is not a Required_Field and is absent, nothing is emitted.

Normalisation: `normalise_name(s) = " ".join(s.split()).casefold()`; `normalise_ic(s) = "".join(ch for ch in s if ch.isdigit())`.

Flag messages are fixed strings built from the Flag_Kind and field label, for example "Required field not found: date of death", "Low confidence: check this value against the document", "Does not match the registered case: IC number". Messages never include the IC_Number or the case value, so they are safe to log.

The "other" Document_Type has no Required_Fields and no comparison (Requirement 8.5), but the "uncertain" check still applies to any fields it returns.

#### Document service (`services/document_service.py`)

`create_document(db, user, case, document_type, filename, content) -> Document`:

1. Call `extract` and `run_checks`.
2. Generate `storage_name = uuid4().hex`; the path is `UPLOAD_DIR / storage_name`, and the code asserts that the resolved path's parent equals the resolved `UPLOAD_DIR`.
3. Insert the `documents`, `document_fields` and `document_flags` rows and `flush`.
4. Write the file to `<path>.tmp`, then `os.replace` to `<path>`.
5. Commit. On any exception, remove the temporary and final files, roll back and re-raise.

`list_documents(db, case_id)` returns documents newest first with fields and flags eager loaded. The officer read path calls the same function, so both roles see identical data.

#### Logging

Document events log `event=document_uploaded|document_rejected`, `document_id` (when one exists), `case_id` and `document_type`. They never log the file name, field values, Source_Text or any IC_Number (Requirements 11.2, 11.3). The existing log filter that redacts IC patterns stays in place as a second layer.

### Frontend

New routes (the existing `decideRoute` must treat `/my-cases/$caseId` as an Applicant path and `/work-queue/$caseId` as an Officer path; extend it to match by prefix if it matches exact paths only):

| Route | Access | Page |
|---|---|---|
| `/my-cases/$caseId` | Applicant | `CaseDetailPage` |
| `/work-queue/$caseId` | Officer | `OfficerCaseViewPage` |

- `MyCasesPage`: a submitted case row links to its detail page. Drafts keep opening the Case_Form as before.
- `WorkQueuePage`: each row links to `/work-queue/$caseId`. The page keeps its read-only behaviour.
- `CaseDetailPage`: case summary, `UploadForm` and `DocumentsSection`.
- `UploadForm`: a file input, a Document_Type select with three options and an "Upload" button. It validates presence of both and the type and size rules before sending, using `FormData` with `fetch` (the API client must not set a JSON `Content-Type` for `FormData`, so the browser sets the multipart boundary). While the request runs the button is disabled. On error it shows the returned message and keeps the chosen type. On success it invalidates the `['documents', caseId]` query.
- `DocumentsSection`: lists `DocumentCard`s newest first, or "No documents have been uploaded yet." Each card shows type, file name, upload time and a table of fields (label, value, Source_Text, Confidence_Label) with a `FlagBadge` beside the field it concerns. A "missing" Flag renders a row for the field with the text "Not found". A document with no Flags shows "No issues found." The component has no edit, delete or dismiss control and no wording that approves or rejects the case.
- `OfficerCaseViewPage`: shows the registered Deceased name and IC_Number (full number, for comparison) next to the same `DocumentsSection` in read-only mode, plus the empty message when there are no documents.
- Flag labels: missing "Missing", uncertain "Uncertain", mismatch "Does not match case".
- Source_Text is rendered as plain text (React escapes it). It is never inserted as HTML.

### Compose and environment

- `docker-compose.yml` `backend` service gets `- ./sample-data:/sample-data:ro` and `- uploads:/data/uploads`, and a top-level `uploads:` volume. The existing `db` service and port rules are unchanged.
- `.env.example` adds `UPLOAD_DIR=/data/uploads` and `SAMPLE_DATA_DIR=/sample-data` with comments. `config.py` reads both with those defaults, so no new variable is required to start. Tests override both with a temporary directory and a fixture copy of the sample data.
- `requirements.txt` adds `python-multipart` (FastAPI needs it for form uploads).
- `.gitignore` already excludes `.env`. No new port is opened, so `.devcontainer` stays unchanged.

## Data Models

```mermaid
erDiagram
    cases ||--o{ documents : has
    users ||--o{ documents : uploads
    documents ||--o{ document_fields : has
    documents ||--o{ document_flags : has
    documents {
        uuid id PK
        uuid case_id FK
        text document_type "death_certificate|ic_copy|other"
        text original_filename
        text storage_name UK "generated uuid hex"
        int size_bytes
        uuid uploaded_by FK
        timestamptz uploaded_at
    }
    document_fields {
        uuid id PK
        uuid document_id FK
        text field_name "full_name|ic_number|date_of_death"
        text value
        text source_text
        text confidence "High|Medium|Low"
    }
    document_flags {
        uuid id PK
        uuid document_id FK
        text kind "missing|uncertain|mismatch"
        text field_name
        text message
    }
```

- Constraints: `CHECK` on `document_type`, `field_name`, `confidence` and `kind`; unique `(document_id, field_name)` on `document_fields`; unique `(document_id, kind, field_name)` on `document_flags`; index on `documents(case_id, uploaded_at DESC)`. Foreign keys do not cascade deletes because this spec never deletes.
- `uploaded_by` and `uploaded_at` are set on insert from the Session user and the server clock.
- `original_filename` is stored for display only. It is trimmed to 255 characters and rendered as text.
- A missing field has no `document_fields` row, only a Flag. A field returned by the extractor with an empty value has a row with `value = ""` and a "missing" Flag if it is required.

### `sample-data/expected-fields.json`

```json
{
  "documents": {
    "death-certificate-clean.pdf": {
      "document_type": "death_certificate",
      "fields": {
        "full_name":     { "value": "Abdul Rahman bin Yusof", "source_text": "Name of deceased: ABDUL RAHMAN BIN YUSOF", "confidence": "High" },
        "ic_number":     { "value": "500101-14-1234", "source_text": "IC No: 500101-14-1234", "confidence": "High" },
        "date_of_death": { "value": "2026-03-14", "source_text": "Date of death: 14 March 2026", "confidence": "Medium" }
      },
      "expected_flags": []
    },
    "ic-copy-low-confidence.jpg": {
      "document_type": "ic_copy",
      "fields": { "full_name": { "value": "Abdul Rahman bin Yusof", "source_text": "ABDUL RAHMAN B YUS0F", "confidence": "Low" },
                  "ic_number": { "value": "500101-14-1234", "source_text": "500101-14-1234", "confidence": "High" } },
      "expected_flags": [ { "kind": "uncertain", "field": "full_name" } ]
    }
  }
}
```

The two entries above show the shape. The implementation task writes all seven entries listed under Repository changes. The registered case that the samples describe is: Deceased "Abdul Rahman bin Yusof", IC_Number `500101-14-1234` (both fictional), documented in `sample-data/README.md`. Required entries and their expected Flags:

| File | Type | Expected Flags |
|---|---|---|
| `death-certificate-clean.pdf` | death_certificate | none |
| `death-certificate-name-mismatch.jpg` | death_certificate | mismatch `full_name` |
| `death-certificate-missing-date.pdf` | death_certificate | missing `date_of_death` |
| `ic-copy-clean.png` | ic_copy | none |
| `ic-copy-ic-mismatch.png` | ic_copy | mismatch `ic_number` |
| `ic-copy-low-confidence.jpg` | ic_copy | uncertain `full_name` |
| `other-letter.txt` | other | none |

Sample files are tiny, fictional and start with valid signature bytes for their type, so they pass the Upload_Validator.

### Response models

```text
FieldOut     { field_name, label, value, source_text, confidence }
FlagOut      { kind, field_name, message }
DocumentOut  { id, case_id, document_type, document_type_label, original_filename,
               uploaded_at, fields: FieldOut[], flags: FlagOut[] }
OfficerCaseOut { case: { id, reference_number, status_label, deceased_name, deceased_ic,
                         applicant_name }, documents: DocumentOut[] }
```

`DocumentOut` has no storage name and no uploader identifier beyond what the case already shows.

## Error Handling

| Situation | Backend | Frontend |
|---|---|---|
| No or expired session | 401 | Existing handler clears `me` and goes to `/login` |
| Non-applicant uploads, non-officer reads officer view | 403 | "You do not have access" |
| Case missing or owned by another user | 404 | "Case not found" |
| Upload to a Draft | 409 | "Documents can only be added to a submitted case" |
| Unknown or missing `document_type`, unknown form field | 422 | Message next to the type select |
| Unsupported type or signature mismatch | 415 with message | Message under the file input, type choice kept |
| File over 5 MB | 413 with message | Same |
| Empty file | 422 with message | Same |
| Expected file missing, invalid or with a bad label | 503 with message naming the problem | "Document checking is unavailable. Try again later." |
| Disk write or database failure | 500 generic body, file and rows removed | "Could not save the document. Try again." |
| Network error | n/a | "Cannot reach the server" |

In every error row nothing is saved: no row, no file, and the Case is unchanged.

## Testing Strategy

Tests run inside the containers with the commands already recorded in `tech.md`:

```
docker compose exec -T backend pytest
docker compose exec -T frontend npm run test -- --run
```

**Backend** (pytest, FastAPI `TestClient`, Hypothesis with `max_examples=100`, `deadline=None`). Tests use the separate test database from `login-and-registration`. A fixture points `UPLOAD_DIR` at a temporary directory and `SAMPLE_DATA_DIR` at a copy of the real `sample-data/` (or a generated one for property tests).

- Property tests as listed under Correctness Properties.
- Example tests: each Supported_File_Type accepted; unsupported type; exactly 5 242 880 bytes accepted and 5 242 881 rejected; empty file; signature mismatch; upload to a Draft, to another applicant's case and as an Officer; no session; invalid `document_type`; unknown form field; 405 on `PUT`, `PATCH` and `DELETE` for documents; no route serves files; unreadable and invalid `expected-fields.json` return 503 and save nothing; an unknown file name saves a Document with no fields and "missing" Flags for required fields; the extractor runs with `socket.socket` patched to raise.
- A **sample document test** parametrised over every entry of the real `expected-fields.json`: register a matching case, upload the sample with its type, and assert the returned Flags equal `expected_flags` exactly (Requirement 13.4).
- A schema test over the real `expected-fields.json` (shape, Flag_Kind coverage, at least one no-Flag entry, every Supported_File_Type present, fictional IC and names only).

**Frontend** (Vitest, React Testing Library, MSW): Upload form (missing file, missing type, unsupported type and oversize messages without a request, server error message shown with the type kept, button disabled during upload); Documents section (fields with Source_Text and label, each Flag kind beside its field, missing row, empty message, "No issues found.", no edit controls, newest first); officer view (case details, read-only, empty message); route guard for the two new paths.

**Not property-tested**: UI rendering and layout (component tests), Compose mounts and the persistent volume (a smoke check that a file survives `docker compose restart backend`), static fixture contents (schema test), route table checks (example tests).

## Correctness Properties

Backend property tests use Hypothesis. Each runs at least 100 generated cases and carries the comment `Feature: document-upload, Property N: <title>`.

### Property 1: Upload validation matches the reference rule

*For any* file name, byte content and declared size, the Upload_Validator accepts the upload if and only if the extension is a Supported_File_Type (ignoring letter case), the content is not empty, the size does not exceed 5 242 880 bytes and, for `.pdf`, `.jpg`, `.jpeg` and `.png`, the content starts with the signature of that format. When it rejects, the status and message are the ones in the table for the first failing rule.

**Validates: Requirements 3.1, 3.2, 3.5**

### Property 2: Rejected uploads leave no trace

*For any* upload that the Document_API rejects (a file rule, an unknown Document_Type, an unknown form field, an upload to a Draft, to another User's Case, or with an unusable Expected_Fields_File), the number of Document, field and Flag rows, the files in `UPLOAD_DIR` and every stored column of the Case are identical before and after.

**Validates: Requirements 2.9, 2.10, 2.13, 3.6, 4.4, 11.7**

### Property 3: Accepted uploads round trip and keep the case unchanged

*For any* sequence of valid uploads by the owning Applicant to a Submitted_Case, each response is 201, and `GET /cases/{id}/documents` then returns exactly those Documents newest first, each with the same Document_Type, original file name, uploader (taken from the Session), Extracted_Fields (value, Source_Text, Confidence_Label) and Flags as the upload response. The Case status and every other Case column are identical before and after.

**Validates: Requirements 2.5, 2.6, 2.7, 4.5, 4.6, 5.3, 5.6, 9.1, 12.1**

### Property 4: Stored file paths are generated and stay inside the upload directory

*For any* original file name, including names with path separators, `..` segments, null bytes and very long strings, the stored file lies directly inside `UPLOAD_DIR` under a generated name that does not depend on the original name.

**Validates: Requirements 3.10, 11.5**

### Property 5: The mock extractor returns the entry for the file name, deterministically

*For any* generated `expected-fields.json` and any file name, `extract` returns exactly the fields of the entry with that name, or no fields when there is none, and calling it twice with the same inputs returns equal results.

**Validates: Requirements 4.1, 4.3, 4.7**

### Property 6: Missing flags equal the required fields that are absent or empty

*For any* Document_Type and any set of Extracted_Fields (each field present or absent, with a value that is empty, whitespace or non-empty), the set of fields with a "missing" Flag equals the Required_Fields of that type that are absent or have an empty value after trimming. For "other" the set is empty, and with no fields at all it equals all Required_Fields of the type.

**Validates: Requirements 6.1, 6.2, 6.3, 6.4**

### Property 7: Uncertain flags equal low-confidence non-empty fields

*For any* set of Extracted_Fields with any Confidence_Labels, the set of fields with an "uncertain" Flag equals the fields with a non-empty value and the label "Low". A field with a "missing" Flag never has an "uncertain" Flag.

**Validates: Requirements 7.1, 7.2, 7.3**

### Property 8: Mismatch flags follow the normalised comparison

*For any* case name and IC_Number and any document `full_name` and `ic_number` values, a "mismatch" Flag exists for `full_name` if and only if the value is non-empty, the Document_Type is not "other", and the normalised name differs from the normalised case name. The same holds for `ic_number` using digits only. Changing the letter case, the spacing of a name, or the hyphens and spaces of an IC_Number never changes the result. No "mismatch" Flag exists for `date_of_death` and none for a field with a "missing" Flag.

**Validates: Requirements 8.1, 8.2, 8.3, 8.4, 8.5, 8.7**

### Property 9: The Check_Engine is pure and flags each field at most once per kind

*For any* Document_Type, Extracted_Fields and case, running `run_checks` twice returns equal Flag lists, leaves its inputs unchanged, and yields no two Flags with the same Flag_Kind and field name.

**Validates: Requirements 6.5, 8.6, 9.6**

### Property 10: Only the owner and officers can read a case's documents

*For any* pair of Applicants and any Case owned by the first, the second Applicant receives 404 from both the upload and the list endpoints, and an Officer receives the same Documents, fields and Flags as the owner from `GET /work-queue/{case_id}` (and 404 for a Draft).

**Validates: Requirements 2.10, 10.2, 10.7, 11.1**

### Property 11: Logs never contain IC numbers, field values or source text

*For any* upload of a Sample-style document with a generated IC_Number, name and Source_Text, no captured log record from the request (including rejected requests) contains the full IC_Number, any extracted value or any Source_Text.

**Validates: Requirements 11.2, 11.3**
