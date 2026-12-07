# Implementation Plan: document-upload

## Overview

Build document upload, the mock extractor and the three checks on top of the existing FastAPI and React code. Backend first (validator, extractor, check engine, service, API), then the Frontend. Sample data comes first because the extractor and the acceptance tests read it. All data is fictional. Run tests inside the containers with `docker compose exec -T backend pytest` and `docker compose exec -T frontend npm run test -- --run`.

## Tasks

- [x] 1. Create the sample data
  - [x] 1.1 Create `sample-data/` with the seven fictional sample files, `expected-fields.json` and `README.md`
    - Write the seven files from the design table. PDF, JPG and PNG files are tiny and start with the correct signature bytes. `other-letter.txt` is plain text.
    - Write `expected-fields.json` with the shape in the design: per file name, `document_type`, `fields` (value, `source_text`, `confidence`) and `expected_flags` (`kind`, `field`).
    - Use only the fictional case: Deceased "Abdul Rahman bin Yusof", IC_Number `500101-14-1234`. Cover each Flag_Kind and at least one entry with no Flag.
    - In `README.md`, give the case values to register and what each file demonstrates.
    - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 1.7_
  - [x] 1.2 Write a schema test for `expected-fields.json`
    - Assert the shape, the allowed field names and labels, coverage of the three Flag_Kinds, one no-Flag entry, every Supported_File_Type present, and the fictional-only values.
    - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 1.6_

- [x] 2. Backend foundation
  - [x] 2.1 Add configuration, dependency, Compose mounts and environment template
    - Add `python-multipart` to `backend/requirements.txt`.
    - Add `UPLOAD_DIR` (default `/data/uploads`) and `SAMPLE_DATA_DIR` (default `/sample-data`) to `config.py` as optional settings.
    - In `docker-compose.yml` add `./sample-data:/sample-data:ro` and an `uploads:/data/uploads` volume to `backend`, and declare the `uploads` volume. Leave `db` and published ports unchanged.
    - Add both variables with comments and fictional values to `.env.example`.
    - _Requirements: 11.4, 11.6, 12.4_
  - [x] 2.2 Add the Alembic migration `0002_documents` and the models
    - Create `documents`, `document_fields` and `document_flags` with the constraints and index from the design.
    - Add `Document`, `DocumentField` and `DocumentFlag` to `models.py` with relationships to `Case` and `User`.
    - _Requirements: 2.5, 4.5, 9.7_
  - [x] 2.3 Add the Pydantic schemas
    - Add `FieldOut`, `FlagOut`, `DocumentOut` and `OfficerCaseOut` to `schemas.py` with the design's fields and human labels for Document_Type and field names.
    - _Requirements: 4.6, 9.1, 10.2_

- [x] 3. Upload validator and mock extractor
  - [x] 3.1 Implement `services/upload_validator.py`
    - Define `MAX_BYTES = 5 * 1024 * 1024`. Check extension (case-insensitive), read at most `MAX_BYTES + 1` bytes, then check size, empty file and signature, in that order, with the exact messages and statuses from the design.
    - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.5, 3.7_
  - [x] 3.2 Write example tests for the validator
    - Cover each Supported_File_Type accepted, an unsupported type, exactly 5 242 880 bytes accepted, 5 242 881 bytes rejected, an empty file, and a signature mismatch for PDF, JPG and PNG.
    - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.5, 13.1_
  - [x] 3.3 Write property test for upload validation
    - **Property 1: Upload validation matches the reference rule**
    - **Validates: Requirements 3.1, 3.2, 3.5**
  - [x] 3.4 Implement `services/mock_extractor.py`
    - Implement `load_expected` with validation and `ExpectedFileError`, and `extract` returning fields in fixed order or an empty list for an unknown file name. Import no HTTP or AI library.
    - _Requirements: 4.1, 4.2, 4.3, 4.4, 4.7, 4.8, 7.4_
  - [x] 3.5 Write example tests for the extractor
    - Cover a known and an unknown file name, a missing file, invalid JSON, a bad Confidence_Label, and a run with `socket.socket` patched to raise.
    - _Requirements: 4.1, 4.2, 4.3, 4.4, 7.4, 13.5_
  - [x] 3.6 Write property test for the extractor
    - **Property 5: The mock extractor returns the entry for the file name, deterministically**
    - **Validates: Requirements 4.1, 4.3, 4.7**

- [x] 4. Check engine
  - [x] 4.1 Implement `services/check_engine.py`
    - Implement the pure `run_checks`, `normalise_name`, `normalise_ic`, the Required_Field table and the fixed Flag messages. Order: missing, then mismatch and uncertain independently.
    - _Requirements: 6.1, 6.2, 6.3, 6.4, 6.5, 7.1, 7.2, 7.3, 8.1, 8.2, 8.3, 8.4, 8.5, 8.6, 8.7, 9.6_
  - [x] 4.2 Write example tests for the three checks
    - For each of missing, uncertain and mismatch, include one example that produces a Flag and one that produces none. Add examples for name spacing and case, IC hyphens, the "other" type, and a field that is both Low confidence and mismatching.
    - _Requirements: 6.1, 6.4, 7.1, 7.2, 8.1, 8.2, 8.5, 13.3_
  - [x] 4.3 Write property test for missing flags
    - **Property 6: Missing flags equal the required fields that are absent or empty**
    - **Validates: Requirements 6.1, 6.2, 6.3, 6.4**
  - [x] 4.4 Write property test for uncertain flags
    - **Property 7: Uncertain flags equal low-confidence non-empty fields**
    - **Validates: Requirements 7.1, 7.2, 7.3**
  - [x] 4.5 Write property test for mismatch flags
    - **Property 8: Mismatch flags follow the normalised comparison**
    - **Validates: Requirements 8.1, 8.2, 8.3, 8.4, 8.5, 8.7**
  - [x] 4.6 Write property test for purity and flag uniqueness
    - **Property 9: The Check_Engine is pure and flags each field at most once per kind**
    - **Validates: Requirements 6.5, 8.6, 9.6**

- [x] 5. Checkpoint: validator, extractor and check engine
  - Run `docker compose exec -T backend pytest` and make sure all tests pass. Ask the user if questions arise.

- [x] 6. Document service and API
  - [x] 6.1 Implement `services/document_service.py`
    - Implement `create_document` (extract, check, insert rows, write temp file, `os.replace`, commit, clean up on failure, generated storage name with a parent-directory assertion) and `list_documents` (newest first, eager loaded).
    - _Requirements: 2.5, 2.6, 2.7, 2.8, 3.6, 3.10, 4.5, 9.7, 11.5, 12.1_
  - [x] 6.2 Add `routers/documents.py` and register it in `main.py`
    - `POST /api/cases/{case_id}/documents` (multipart `file`, `document_type`) and `GET /api/cases/{case_id}/documents`, with the check order from the design: session, role, case lookup (404, 409), form fields (422), file validation (413, 415, 422), extraction (503).
    - Expose no `PUT`, `PATCH` or `DELETE` and no file-serving route.
    - _Requirements: 2.5, 2.8, 2.9, 2.10, 2.11, 2.12, 2.13, 3.2, 3.3, 3.4, 3.5, 3.6, 4.4, 5.3, 5.8, 11.1, 11.4, 11.7, 12.2, 12.3_
  - [x] 6.3 Add `GET /api/work-queue/{case_id}` for Officers
    - Return `OfficerCaseOut` using `list_documents`. Return 404 for a Draft or an unknown case and 403 for non-officers. Add no Officer upload endpoint.
    - _Requirements: 10.2, 10.5, 10.7, 10.8, 10.10_
  - [x] 6.4 Add document event logging
    - Log `document_uploaded` and `document_rejected` with only the document id, case id and Document_Type. Never log the file name, values, Source_Text or IC_Number.
    - _Requirements: 11.2, 11.3_
  - [x] 6.5 Write API example tests
    - Cover upload to a Draft (409), to another applicant's case (404), as an Officer (403), without a session (401), an invalid `document_type` and an unknown form field (422), 405 on `PUT`, `PATCH` and `DELETE`, 503 for an unusable expected file, an unknown file name saving a Document with "missing" Flags, and the Officer read path including 404 for a Draft.
    - Assert every rejected upload leaves zero new Document records, zero stored files and an unchanged Case.
    - _Requirements: 2.9, 2.10, 2.11, 2.12, 2.13, 3.6, 4.3, 4.4, 5.8, 10.7, 10.8, 11.7, 13.1, 13.2_
  - [x] 6.6 Write the sample document test
    - Parametrise over every entry of the real `expected-fields.json`: register a matching case, upload the sample with its type and assert the returned Flags equal `expected_flags` exactly.
    - _Requirements: 13.4, 13.10_
  - [x] 6.7 Write property test for rejected uploads
    - **Property 2: Rejected uploads leave no trace**
    - **Validates: Requirements 2.9, 2.10, 2.13, 3.6, 4.4, 11.7**
  - [x] 6.8 Write property test for the upload round trip
    - **Property 3: Accepted uploads round trip and keep the case unchanged**
    - **Validates: Requirements 2.5, 2.6, 2.7, 4.5, 4.6, 5.3, 5.6, 9.1, 12.1**
  - [x] 6.9 Write property test for stored file paths
    - **Property 4: Stored file paths are generated and stay inside the upload directory**
    - **Validates: Requirements 3.10, 11.5**
  - [x] 6.10 Write property test for access control
    - **Property 10: Only the owner and officers can read a case's documents**
    - **Validates: Requirements 2.10, 10.2, 10.7, 11.1**
  - [x] 6.11 Write property test for log content
    - **Property 11: Logs never contain IC numbers, field values or source text**
    - **Validates: Requirements 11.2, 11.3**

- [x] 7. Checkpoint: backend complete
  - Run `docker compose exec -T backend pytest` and make sure all tests pass. Ask the user if questions arise.

- [x] 8. Frontend
  - [x] 8.1 Add `api/documents.ts` and `FormData` support in the API client
    - Add `uploadDocument`, `listDocuments` and `getOfficerCase`. Make the client skip the JSON `Content-Type` for `FormData`. Keep the 401 handling.
    - _Requirements: 2.3, 5.3, 10.2_
  - [x] 8.2 Build `UploadForm`
    - File input, Document_Type select (Death certificate, IC copy, Other), "Upload" button disabled while a request runs. Validate presence of file and type, supported extension and 5 MB size before sending. Show server messages, keep the chosen type, and invalidate the documents query on success.
    - _Requirements: 2.2, 2.3, 2.4, 3.8, 3.9, 5.5_
  - [x] 8.3 Build `DocumentsSection`, `DocumentCard` and `FlagBadge`
    - Newest first; fields with label, value, Source_Text and Confidence_Label; Flag labels beside their field; a "Not found" row for missing fields; "No issues found."; the empty message; a read-only mode. No edit, delete or dismiss control and no approve or reject wording. Render Source_Text as plain text.
    - _Requirements: 5.1, 5.2, 5.3, 5.4, 5.7, 9.2, 9.3, 9.4, 9.5, 9.8, 10.3, 10.4, 10.6, 10.9_
  - [x] 8.4 Add `CaseDetailPage`, `OfficerCaseViewPage` and the routes
    - Add `/my-cases/$caseId` (Applicant) and `/work-queue/$caseId` (Officer). Show the upload form only for a Submitted_Case the Applicant owns. Show the registered Deceased name and IC_Number on the officer page. Extend `decideRoute` to match these paths by prefix if it matches only exact paths.
    - _Requirements: 2.1, 10.1, 10.5, 10.6_
  - [x] 8.5 Link the case lists to the new pages
    - Submitted rows in `MyCasesPage` link to the detail page (Drafts keep opening the form). Rows in `WorkQueuePage` link to the officer view and the page stays read-only.
    - _Requirements: 2.1, 10.1_
  - [x] 8.6 Write Frontend tests
    - Upload form: missing file, missing type, unsupported type and oversize messages without a request, server message shown with the type kept, button disabled during upload. Documents section: fields with Source_Text and label, each Flag kind beside its field, missing row, empty message, "No issues found.", no edit controls, newest first. Officer view: case details and read-only. Route guard for the two new paths.
    - _Requirements: 2.4, 3.8, 3.9, 5.2, 5.4, 5.5, 5.7, 9.2, 9.3, 9.4, 10.3, 10.6, 13.8_

- [x] 9. Final checkpoint: acceptance
  - Run both test commands from the Tech steering file and make sure they pass. Then register the sample case, upload each sample document and confirm the Flags match `expected-fields.json`, and confirm that an unsupported type and a file over 5 MB are rejected and nothing is saved. Ask the user if questions arise.
  - _Requirements: 13.6, 13.9, 13.10_

## Task Dependency Graph

```json
{
"waves": [
  { "id": 0, "tasks": ["1.1", "2.1", "3.1", "4.1"] },
  { "id": 1, "tasks": ["1.2", "2.2", "3.2", "3.3", "3.4", "4.2", "4.3", "4.4", "4.5", "4.6"] },
  { "id": 2, "tasks": ["2.3", "3.5", "3.6"] },
  { "id": 3, "tasks": ["5"] },
  { "id": 4, "tasks": ["6.1", "6.4"] },
  { "id": 5, "tasks": ["6.2", "6.3"] },
  { "id": 6, "tasks": ["6.5", "6.6", "6.7", "6.8", "6.9", "6.10", "6.11"] },
  { "id": 7, "tasks": ["7"] },
  { "id": 8, "tasks": ["8.1"] },
  { "id": 9, "tasks": ["8.2", "8.3"] },
  { "id": 10, "tasks": ["8.4"] },
  { "id": 11, "tasks": ["8.5", "8.6"] },
  { "id": 12, "tasks": ["9"] }
]
}
```
