# Implementation Plan: pdf-image-extraction

## Overview

Let the Bedrock_Extractor read PDF, JPG and PNG Documents. It sends the file as a Converse `document` or `image` block, asks for a Transcription in the forced `report_fields` tool, and checks each Source_Text against it. Local guards using `pypdf` and Pillow run before any call. The task also generates the fictional TRN-0003 and TRN-0004 samples. Implementation language: Python (FastAPI backend, Hypothesis for property tests). No Frontend, schema or migration change.

Rules for every task:

- Do not edit any existing test file, `tests/bedrock_helpers.py` or `sample-data/expected-fields.json`. Put new tests in new files named `tests/test_visual_*.py`. Shared helpers for the new tests go in a new module, `tests/visual_helpers.py`.
- No test makes a real Bedrock call. Use `StubBedrockClient` and the `bedrock_harness` fixture, which patches `socket.socket` to raise.
- Build oversized, encrypted, mismatched and broken test files inside the tests with Pillow and `pypdf`. Never add them to `sample-data`.
- Use fictional data only. Never log or print file bytes, the Transcription, field values, Source_Text, IC numbers or the Bedrock key.
- Never read or commit `.env`.
- After the dependency change, rebuild once with `docker compose build backend`, then run tests with `docker compose exec -T backend pytest`. The existing suite must pass unchanged after every task.

## Tasks

- [x] 1. Dependencies and visual guards
  - [x] 1.1 Add the dependencies
    - Add `pypdf>=6,<7` and `Pillow>=11,<13` to `backend/requirements.txt`
    - Rebuild the backend image and confirm the existing suite still passes
    - _Requirements: 2.5_

  - [x] 1.2 Implement `backend/app/services/visual_guards.py`
    - Add the constants `MAX_IMAGE_BYTES`, `MAX_IMAGE_DIMENSION`, `MAX_PDF_BYTES`, `MAX_PDF_PAGES`, `IMAGE_FORMATS` and `PIL_FORMATS` from the design
    - `check_pdf(content)`: byte limit, open with `PdfReader`, reject encrypted files, then the page count (0 pages gives `unsupported_file`, more than 5 gives `input_too_large`), in that order
    - `check_image(content, ext)`: byte limit, `Image.open` (header only, `DecompressionBombWarning` as error), format matches the extension, largest side at most 8 000 px, `verify()`, in that order. Return the Converse format
    - Raise only `ExtractionFailed` with `unsupported_file` or `input_too_large`, using `from None`. Log nothing
    - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.5, 3.6_

  - [x] 1.3 Write property test for the guards
    - **Property 2: Guards stop the call**
    - Generate valid and invalid PDFs (`PdfWriter` blank pages, 1 to 7 pages, optional `encrypt`) and images (Pillow, PNG and JPEG, varied sizes, optionally saved under the wrong extension or truncated)
    - **Validates: Requirements 3.1, 3.2, 3.3, 3.4, 3.5**

- [x] 2. Visual request and parser in the Bedrock extractor
  - [x] 2.1 Refactor the existing call without changing behaviour
    - In `backend/app/services/bedrock_extractor.py`, move the current `.txt` body into `_extract_text(content)`, and the client creation, `converse` call and error mapping into `_converse(system, content, schema, max_tokens)`
    - The `.txt` request must stay identical: same system prompt, `<document>` text block, `TOOL_SCHEMA` and `maxTokens` 1024
    - Run the existing suite. It must pass unchanged before the next task starts
    - _Requirements: 2.2, 2.5_

  - [x] 2.2 Add the visual branch
    - Branch on `Path(filename.lower()).suffix`: `.txt` goes to `_extract_text`, `.pdf` to `check_pdf` and a `document` block (`format` `pdf`, `name` `uploaded-document`), `.jpg`, `.jpeg` and `.png` to `check_image` and an `image` block, and anything else raises `unsupported_file`
    - Send the stored bytes unchanged, followed by the `VISUAL_INSTRUCTION` text block. Use `VISUAL_SYSTEM_PROMPT`, `VISUAL_TOOL_SCHEMA` (`TOOL_SCHEMA` plus a required `transcription` string) and `maxTokens` 8192
    - Never pass the uploaded file name to the model
    - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 1.7, 1.8, 1.10, 1.11, 1.12, 3.7_

  - [x] 2.3 Add `parse_visual_response(response)`
    - Find the `report_fields` tool input with the same rules as `parse_response`. Check that `transcription` is a string, non-blank, and at most `MAX_TRANSCRIPTION_CHARS = 50_000` characters
    - Remove `transcription` from a shallow copy of the response and return `parse_response(copy, transcription)`. Do not store, log or return the Transcription
    - _Requirements: 1.9, 4.1, 4.2, 4.3, 4.4, 4.5_

  - [x] 2.4 Write property test for the request shape
    - **Property 1: The file type picks the request**
    - Include an assertion that the `.txt` call arguments equal the `bedrock-extraction` request and that its schema has no `transcription`
    - **Validates: Requirements 1.1, 1.2, 1.7, 2.2, 3.7**

  - [x] 2.5 Write property test for the transcription check
    - **Property 3: Source_Text must come from the transcription**
    - Compare `parse_visual_response` with `parse_response` on the same fields, using the transcription as the document text
    - **Validates: Requirements 4.1, 4.2, 4.3, 4.5**

- [x] 3. Checkpoint
  - Run `docker compose exec -T backend pytest`. Every existing and new test passes. Ask the user if anything is unclear before continuing

- [x] 4. Fictional samples
  - [x] 4.1 Implement the Sample_Generator
    - Create `backend/app/tools/__init__.py` and `backend/app/tools/generate_trn_samples.py` as designed: Pillow only, `ImageFont.load_default(size=...)`, the fixed fictional text, the `FICTIONAL - TRAINING ONLY` marker, a fixed-seed smudge over the TRN-0003 place-of-death value, the PNG for TRN-0004, and a one-page image-only PDF for TRN-0003
    - Take the output directory as the only argument. Read no file from outside the repository
    - _Requirements: 7.1, 7.2, 7.3, 7.4_

  - [x] 4.2 Generate and add the samples and expected files
    - Run `docker compose run --rm --no-deps -v ./sample-data:/out backend python -m app.tools.generate_trn_samples /out`
    - Add `sample-data/trn-0003-expected.json` and `sample-data/trn-0004-expected.json` with the content in the design, including the `transcription` key used by the tests
    - Leave every existing sample file unchanged
    - _Requirements: 7.1, 7.2, 7.3, 7.5, 7.7, 7.8_

  - [x] 4.3 Update `sample-data/README.md`
    - Add the "TRN-0003 and TRN-0004: scanned PDF and photo (Bedrock)" section from the design: the Document_Type for each upload, the expected Flags, how to run them with `EXTRACTION_PROVIDER=bedrock`, the suggested `BEDROCK_TIMEOUT_SECONDS=60`, that the mock returns no fields for them, how to regenerate them, and that the placeholder samples fail under `bedrock`
    - _Requirements: 7.6_

  - [x] 4.4 Write sample smoke tests
    - Both files exist and open. TRN-0003 has one page and `pypdf` extracts no text from it. TRN-0004 is a PNG. Both pass `visual_guards`. Both expected files use the README case name and IC number and list the expected Flags. The generator source contains the marker and no path outside the repository
    - _Requirements: 7.1, 7.2, 7.3, 7.4, 7.5_

- [x] 5. End-to-end and safety tests
  - [x] 5.1 Write end-to-end example tests
    - Upload the real TRN-0003 and TRN-0004 files through the endpoint, with a stub that answers from the expected files. Expect 201, `extracted`, the expected fields with their Source_Texts, and exactly the expected Flags. With `mock`, both return no fields
    - Run each failure path from the design through the endpoint and assert 201, `failed`, the notice, no fields, no Flags, the reason code in the `extraction_failed` log record, and no stub call for the guards
    - _Requirements: 4.6, 5.2, 6.1, 7.7, 8.2, 8.3, 8.4, 8.5_

  - [x] 5.2 Write property test for failed visual Documents
    - **Property 4: Visual failures are stored as failed Documents**
    - **Validates: Requirements 4.6**

  - [x] 5.3 Write property test for log safety
    - **Property 5: Nothing from the file leaks into logs**
    - Assert that no captured record contains any transcription line, field value, Source_Text, the fictional key, or any 32-byte run of the uploaded file
    - **Validates: Requirements 5.1, 5.3, 8.6**

- [x] 6. Final checkpoint
  - Run `docker compose exec -T backend pytest` and `docker compose exec -T frontend npm run test -- --run`. Every test passes, and no existing test file has changed (`git diff --stat -- backend/tests frontend/src` lists only new files)
  - Ask the user if anything is unclear

- [~] 7. Live check with real Bedrock (manual, by the user)
  - With `EXTRACTION_PROVIDER=bedrock` and a real key in `.env` only, restart the backend and upload TRN-0003 as "Death certificate" and TRN-0004 as "IC copy" to the sample Case
  - Expected: TRN-0003 shows three fields and "Unreadable" on place of death. TRN-0004 shows two fields and no Flag
  - If TRN-0003 fails, note the reason code and stop. Converse may not read image-only PDF pages (open question 2), and the fix needs a requirements change before any code change
  - If Bedrock rejects a file within the limits, adjust the constants in `visual_guards.py` only, then rerun the tests
  - _Requirements: 1.3_

## Notes

- Task 2.1 is a pure refactor and must not change any `.txt` behaviour. Do it and run the suite before adding the visual branch.
- Task 7 is the only real proof that scanned PDFs work. The automated tests prove the request shape and the checks, not what the model reads.
- Open question 1 (a file viewer for Officers) is not part of this plan.
