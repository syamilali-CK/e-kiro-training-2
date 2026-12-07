# Requirements Document

## Introduction

This spec covers the second step of POC use case UC-01 in the e-Faraid Inheritance Module: an Applicant uploads supporting documents to a Submitted_Case, a mock AI extractor reads the fields of each document, and automated checks flag fields that are missing, uncertain, or different from the registered Case. An Officer can open a case from the work queue and read each document's fields, source text and flags.

It builds on the `login-and-registration` spec, which already provides users, roles, sessions, cases, the My_Cases_Page and the Work_Queue_Page.

The extractor is a mock. It reads the Expected_Fields_File and never calls a real OCR or AI service. The extractor and the checks only extract and flag. They never decide a case and never calculate shares.

Out of scope: real OCR or AI calls, officer corrections and case validation (Module 3), faraid calculation, investigation reports, estate distribution, deleting or replacing an uploaded document, and downloading the original file.

All data in code, fixtures, tests, logs and docs is fictional.

## Glossary

- **e-Faraid**: The web application made of the Frontend and the Backend, as defined in `login-and-registration`.
- **Frontend**: The React + TypeScript single-page application.
- **Backend**: The Python FastAPI service that exposes the API under `/api`.
- **Document_API**: The Backend endpoints for uploading documents and reading a case's documents.
- **Upload_Validator**: The Backend component that checks the file type, file size and file content of an upload.
- **Mock_Extractor**: The Backend component that returns Extracted_Fields for an uploaded Document by looking it up in the Expected_Fields_File. It makes no network call.
- **Check_Engine**: The Backend component that produces Flags for a Document from its Extracted_Fields and the registered Case.
- **Expected_Fields_File**: The JSON file `sample-data/expected-fields.json` that holds, for each fictional sample document, its Extracted_Fields and the Flags the Check_Engine must produce.
- **Sample_Documents**: The fictional files in `sample-data/` that the Expected_Fields_File describes.
- **Applicant**: A User with the Applicant Role who owns Cases.
- **Officer**: A User with the Officer Role who reviews Cases.
- **Case**: An inheritance case record, as defined in `login-and-registration`.
- **Submitted_Case**: A Case with the status "Submitted - awaiting documents".
- **Draft**: A Case with the status "Draft".
- **IC_Number**: A Malaysian identity card number in the format `000000-00-0000`.
- **Document**: A file uploaded to a Submitted_Case, together with its Document_Type, its upload time and its Extracted_Fields.
- **Document_Type**: One of "Death certificate", "IC copy" or "Other".
- **Supported_File_Type**: A file whose extension is `.pdf`, `.jpg`, `.jpeg`, `.png` or `.txt`, compared without regard to letter case.
- **Size_Limit**: 5 MB, which is 5 242 880 bytes.
- **Extracted_Field**: One named value read from a Document, with a Source_Text and a Confidence_Label. The field names are `full_name`, `ic_number` and `date_of_death`.
- **Source_Text**: The exact text from the Document from which an Extracted_Field value was read.
- **Confidence_Label**: One of "High", "Medium" or "Low".
- **Required_Field**: A field name that a Document of a given Document_Type must contain. For "Death certificate" they are `full_name`, `ic_number` and `date_of_death`. For "IC copy" they are `full_name` and `ic_number`. "Other" has none.
- **Flag**: A finding of the Check_Engine on one field of one Document. A Flag has a Flag_Kind, a field name and a message.
- **Flag_Kind**: One of "missing", "uncertain" or "mismatch".
- **Documents_Section**: The Frontend section that lists a Case's Documents, their Extracted_Fields, Source_Texts and Flags.
- **Upload_Form**: The Frontend form in the Documents_Section for choosing a file and a Document_Type.
- **Case_Detail_Page**: The Frontend page that an Applicant opens from `/my-cases` for a Submitted_Case.
- **Officer_Case_View**: The read-only Frontend page that an Officer opens from `/work-queue` for a Case.

## Requirements

### Requirement 1: Provide sample documents and expected results

**User Story:** As a developer, I want fictional sample documents with a file of expected results, so that the mock extractor and the checks can be tested against known answers.

#### Acceptance Criteria

1. THE Expected_Fields_File SHALL be a JSON file at `sample-data/expected-fields.json`.
2. THE Expected_Fields_File SHALL contain one entry per Sample_Document, identified by the file name of that Sample_Document.
3. THE Expected_Fields_File SHALL give each entry its Document_Type, its Extracted_Fields (value, Source_Text and Confidence_Label per field) and its expected Flags (Flag_Kind and field name).
4. THE Expected_Fields_File SHALL contain at least one Sample_Document for each Flag_Kind and at least one Sample_Document that produces no Flag.
5. THE Sample_Documents and the Expected_Fields_File SHALL contain only fictional names and IC_Numbers.
6. THE Sample_Documents SHALL include at least one file of each Supported_File_Type that the Mock_Extractor is expected to handle.
7. WHERE a Sample_Document is described for the Case registered by the seed or test data, THE Expected_Fields_File SHALL use the Deceased name and IC_Number of that Case so that "no Flag" and "mismatch" entries can both be produced.

### Requirement 2: Upload a document to a submitted case

**User Story:** As an Applicant, I want to upload a document to my submitted case and say what kind of document it is, so that the officer can review it.

#### Acceptance Criteria

1. WHILE an Applicant views a Submitted_Case that the Applicant created, THE Case_Detail_Page SHALL show the Upload_Form.
2. THE Upload_Form SHALL offer a file chooser and a choice of exactly three Document_Types: "Death certificate", "IC copy" and "Other".
3. WHEN an Applicant selects a file and a Document_Type and submits the Upload_Form, THE Frontend SHALL send both to the Document_API.
4. IF the Applicant submits the Upload_Form without a file or without a Document_Type, THEN THE Upload_Form SHALL show an error next to the missing item and send no request.
5. WHEN the Document_API receives a valid upload for a Submitted_Case that the Applicant created, THE Document_API SHALL store the file, the Document_Type, the original file name, the upload time and the uploading User, and SHALL respond with status 201 and the Document with its Extracted_Fields and Flags.
6. WHEN a Document is stored, THE Document_API SHALL leave the Case status unchanged.
7. THE Document_API SHALL allow more than one Document on the same Case.
8. THE Document_API SHALL take the uploading User from the Session and SHALL ignore any uploader value in the request.
9. IF an Applicant uploads to a Draft, THEN THE Document_API SHALL respond with status 409 and SHALL NOT save anything.
10. IF an Applicant uploads to a Case that another User created, THEN THE Document_API SHALL respond with status 404 and SHALL NOT save anything.
11. IF a User who is not an Applicant calls the upload endpoint, THEN THE Document_API SHALL respond with status 403 and SHALL NOT save anything.
12. IF a request to the Document_API carries no Session or an expired Session, THEN THE Document_API SHALL respond with status 401.
13. THE Document_API SHALL reject a request with a Document_Type outside the three allowed values with status 422 and SHALL NOT save anything.

### Requirement 3: Validate the uploaded file

**User Story:** As an Applicant, I want a clear message when my file cannot be accepted, so that I can choose another file.

#### Acceptance Criteria

1. WHEN the Upload_Validator receives a file, THE Upload_Validator SHALL accept it only if it is a Supported_File_Type and its size does not exceed the Size_Limit.
2. IF the file is not a Supported_File_Type, THEN THE Document_API SHALL respond with status 415 and an error whose message names the allowed types (PDF, JPG, PNG, TXT).
3. IF the file is larger than the Size_Limit, THEN THE Document_API SHALL respond with status 413 and an error whose message states the 5 MB limit.
4. IF the file is empty, THEN THE Document_API SHALL respond with status 422 and an error whose message states that the file is empty.
5. IF the content of a `.pdf`, `.jpg`, `.jpeg` or `.png` file does not start with the signature of that format, THEN THE Document_API SHALL respond with status 415 and an error whose message states that the file content does not match its type.
6. IF the Upload_Validator rejects an upload, THEN THE Document_API SHALL NOT store the file, SHALL NOT create a Document, SHALL NOT create any Extracted_Field or Flag, and SHALL leave the Case unchanged.
7. THE Document_API SHALL read at most the Size_Limit plus one byte of an upload body before it decides on a size rejection.
8. WHEN the Document_API rejects an upload, THE Upload_Form SHALL show the returned message, keep the chosen Document_Type, and show the Case and its existing Documents as they were.
9. WHEN the Frontend has a chosen file that is not a Supported_File_Type or is larger than the Size_Limit, THE Upload_Form SHALL show the same message before sending a request.
10. THE Document_API SHALL ignore the file name of an upload for the storage location and SHALL NOT use it to build a file system path.

### Requirement 4: Extract fields with the mock extractor

**User Story:** As an Applicant, I want to see the fields the system read from my document, so that I can tell whether the document was understood.

#### Acceptance Criteria

1. WHEN a valid upload is stored, THE Mock_Extractor SHALL look up the original file name in the Expected_Fields_File and return the Extracted_Fields of that entry.
2. THE Mock_Extractor SHALL make no network call and SHALL NOT call any OCR or AI service.
3. IF the original file name has no entry in the Expected_Fields_File, THEN THE Mock_Extractor SHALL return no Extracted_Fields, and THE Document_API SHALL still store the Document.
4. IF the Expected_Fields_File cannot be read or is not valid JSON, THEN THE Document_API SHALL respond with status 503 and an error that names the problem, and SHALL NOT save anything.
5. THE Document_API SHALL store, for each Extracted_Field, the field name, the value, the Source_Text and the Confidence_Label.
6. THE Document_API SHALL return every Extracted_Field together with its Source_Text and Confidence_Label.
7. THE Mock_Extractor SHALL return the same Extracted_Fields every time it is given the same file name.
8. THE Mock_Extractor SHALL NOT decide a Case, approve a Case or calculate shares.

### Requirement 5: Show extracted fields to the applicant

**User Story:** As an Applicant, I want to see each extracted value with its source text and a confidence label, so that I can see what the system understood.

#### Acceptance Criteria

1. WHEN an upload succeeds, THE Documents_Section SHALL show the new Document with its Document_Type, original file name and upload time.
2. THE Documents_Section SHALL show, for each Extracted_Field of a Document, the field label, the value, the Source_Text and the Confidence_Label.
3. WHEN an Applicant opens the Case_Detail_Page, THE Documents_Section SHALL list the Documents of that Case, newest first.
4. WHILE a Case has no Documents, THE Documents_Section SHALL show a message that no documents have been uploaded yet.
5. WHILE an upload request is in progress, THE Upload_Form SHALL disable its submit button.
6. WHEN an Applicant refreshes the page after an upload, THE Documents_Section SHALL still list the Document with the same Extracted_Fields and Flags.
7. THE Documents_Section SHALL show an Applicant no control that edits, replaces or deletes an Extracted_Field value.
8. THE Document_API SHALL provide no endpoint that changes an Extracted_Field value.

### Requirement 6: Flag missing fields

**User Story:** As an Applicant, I want to be told which required fields the system could not find, so that I can upload a clearer document.

#### Acceptance Criteria

1. WHEN the Check_Engine checks a Document, THE Check_Engine SHALL create a "missing" Flag for each Required_Field of the Document's Document_Type that has no Extracted_Field.
2. WHEN the Check_Engine checks a Document, THE Check_Engine SHALL create a "missing" Flag for each Required_Field whose Extracted_Field has an empty value.
3. WHEN the Check_Engine checks a Document that has no Extracted_Fields, THE Check_Engine SHALL create a "missing" Flag for every Required_Field of its Document_Type.
4. WHERE the Document_Type is "Other", THE Check_Engine SHALL create no "missing" Flag.
5. THE Check_Engine SHALL create at most one "missing" Flag for each field of a Document.

### Requirement 7: Flag uncertain fields

**User Story:** As an Applicant, I want to see which extracted values the system is unsure about, so that I know which values to double-check.

#### Acceptance Criteria

1. WHEN the Check_Engine checks a Document, THE Check_Engine SHALL create an "uncertain" Flag for each Extracted_Field with a non-empty value and the Confidence_Label "Low".
2. THE Check_Engine SHALL NOT create an "uncertain" Flag for an Extracted_Field with the Confidence_Label "High" or "Medium".
3. THE Check_Engine SHALL NOT create an "uncertain" Flag for a field that already has a "missing" Flag.
4. THE Check_Engine SHALL treat a Confidence_Label other than "High", "Medium" or "Low" in the Expected_Fields_File as invalid, and THE Document_API SHALL respond with status 503 and an error that names the problem.

### Requirement 8: Flag fields that do not match the case

**User Story:** As an Applicant, I want to be told when a document's name or IC number differs from the case I registered, so that I can find out whether I uploaded the wrong document.

#### Acceptance Criteria

1. WHEN the Check_Engine checks an Extracted_Field `full_name` with a non-empty value, THE Check_Engine SHALL compare it with the Deceased's full name of the Case after trimming, collapsing repeated spaces and ignoring letter case on both sides.
2. WHEN the Check_Engine checks an Extracted_Field `ic_number` with a non-empty value, THE Check_Engine SHALL compare its digits with the digits of the Deceased's IC_Number of the Case, ignoring hyphens and spaces.
3. IF the compared values differ, THEN THE Check_Engine SHALL create a "mismatch" Flag for that field.
4. THE Check_Engine SHALL NOT create a "mismatch" Flag for a field that already has a "missing" Flag.
5. THE Check_Engine SHALL compare only `full_name` and `ic_number` with the Case, and SHALL NOT create a "mismatch" Flag for `date_of_death` or for any field of a Document whose Document_Type is "Other".
6. THE Check_Engine SHALL NOT change the Case or the Extracted_Fields when it creates a Flag.
7. THE Check_Engine SHALL NOT create a "mismatch" Flag for a field that matches the Case.

### Requirement 9: Report flags

**User Story:** As an Applicant, I want to see the flags next to the fields they concern, so that I understand what needs attention.

#### Acceptance Criteria

1. THE Document_API SHALL return the Flags of a Document with the Flag_Kind, the field name and a message for each Flag.
2. THE Documents_Section SHALL show each Flag next to the field it concerns, with a label for its Flag_Kind and its message.
3. WHERE a Flag is of kind "missing", THE Documents_Section SHALL show the Flag in a row for the missing field even though the field has no value.
4. WHILE a Document has no Flags, THE Documents_Section SHALL show a note that no issues were found.
5. THE Documents_Section SHALL show the Flags to an Applicant as information only and SHALL offer no way to dismiss, change or override a Flag.
6. THE Check_Engine SHALL produce the same Flags every time it is given the same Document and the same Case.
7. WHEN the Document_API stores a Document, THE Document_API SHALL store its Flags with the Document in the same transaction.
8. THE Documents_Section SHALL NOT show any text that approves or rejects the Case.

### Requirement 10: Officer review of documents (read-only)

**User Story:** As an Officer, I want to open a case from the work queue and see each document's fields, source text and flags, so that I can verify the values against the documents.

#### Acceptance Criteria

1. WHEN an Officer selects a Case in the Work_Queue_Page, THE Frontend SHALL open the Officer_Case_View for that Case.
2. WHEN an Officer opens the Officer_Case_View, THE Document_API SHALL return the Case's registered details and all its Documents with their Extracted_Fields and Flags.
3. THE Officer_Case_View SHALL show, for each Document, its Document_Type, original file name, upload time, and for each Extracted_Field the value, the Source_Text and the Confidence_Label.
4. THE Officer_Case_View SHALL show each Flag next to the field it concerns.
5. THE Officer_Case_View SHALL show the registered Deceased name and IC_Number of the Case next to the Documents so that the Officer can compare them.
6. THE Officer_Case_View SHALL provide no control that changes a Case, a Document, an Extracted_Field or a Flag.
7. IF an Officer requests a Draft, THEN THE Document_API SHALL respond with status 404.
8. IF a User who is not an Officer calls an Officer-only Document_API endpoint, THEN THE Document_API SHALL respond with status 403.
9. WHILE a Case has no Documents, THE Officer_Case_View SHALL show a message that no documents have been uploaded yet.
10. THE Document_API SHALL provide no endpoint through which an Officer can upload a Document.

### Requirement 11: Ownership and data protection

**User Story:** As a data protection reviewer, I want documents to be visible only to their owner and to officers, and IC numbers kept out of logs, so that personal data is not leaked.

#### Acceptance Criteria

1. IF an Applicant requests the Documents of a Case that another User created, THEN THE Document_API SHALL respond with status 404.
2. THE Document_API SHALL NOT write a full IC_Number, an Extracted_Field value of `ic_number`, or a Source_Text to any log.
3. WHEN the Backend logs a document event, THE Backend SHALL log only the event type, the Document identifier, the Case identifier and the Document_Type.
4. THE Backend SHALL store uploaded files in a location that no route of the Backend or the Frontend serves.
5. THE Backend SHALL store uploaded files under a name generated by the Backend and SHALL NOT trust the original file name.
6. THE Backend SHALL keep stored uploaded files across a restart of the `backend` container.
7. THE Document_API SHALL reject unknown fields in the upload request with status 422 and SHALL NOT save anything.

### Requirement 12: Scope limits

**User Story:** As a project owner, I want the AI to extract and check only, so that every decision stays with an officer.

#### Acceptance Criteria

1. THE e-Faraid SHALL NOT change the status of a Case as a result of an upload, an extraction or a check.
2. THE e-Faraid SHALL provide no endpoint or page that calculates faraid shares, creates investigation reports or distributes an estate.
3. THE e-Faraid SHALL provide no endpoint or page that lets an Officer correct a value or validate a Case in this spec.
4. THE e-Faraid SHALL call no external OCR or AI service from the Backend or the Frontend.

### Requirement 13: Automated tests and acceptance

**User Story:** As a developer, I want automated tests that run inside the containers, so that I can trust the upload rules and the checks.

#### Acceptance Criteria

1. THE Backend SHALL include automated tests for upload validation covering: each Supported_File_Type accepted, an unsupported type rejected, a file of exactly the Size_Limit accepted, a file of the Size_Limit plus one byte rejected, an empty file rejected, a signature mismatch rejected, and upload to a Draft or to another User's Case rejected.
2. THE Backend tests SHALL assert that every rejected upload leaves zero new Document records, zero stored files and an unchanged Case.
3. THE Backend SHALL include automated tests for the "missing" check, the "uncertain" check and the "mismatch" check, each with at least one example that produces a Flag and one that produces none.
4. THE Backend tests SHALL run the Mock_Extractor and the Check_Engine on each Sample_Document and assert that the Flags equal the expected Flags in the Expected_Fields_File.
5. THE Backend tests SHALL assert that the Mock_Extractor makes no network call.
6. WHEN a developer runs `docker compose exec -T backend pytest`, THE Backend tests SHALL run inside the `backend` container and pass.
7. THE Backend tests SHALL use the test database that is separate from the development database.
8. THE Frontend SHALL include automated tests for the Upload_Form (missing file, missing type, rejected file message) and the Documents_Section (fields, source text, confidence label and flags shown).
9. WHEN a developer runs `docker compose exec -T frontend npm run test -- --run`, THE Frontend tests SHALL run inside the `frontend` container and pass.
10. WHEN an Applicant uploads each Sample_Document to a Submitted_Case that matches the sample data, THE e-Faraid SHALL show the Flags listed for that Sample_Document in the Expected_Fields_File.
