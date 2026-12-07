# Requirements Document

## Introduction

This spec replaces the mock AI extractor from `document-upload` with an optional Amazon Bedrock extractor, behind a switch. The environment variable `EXTRACTION_PROVIDER` selects `mock` or `bedrock`. `mock` is the default, so the application and all existing tests behave as before unless someone opts in.

The Bedrock_Extractor reads the text of a plain text Document, asks a Claude model through the Bedrock Converse API for the Extracted_Fields, and returns them in exactly the shape the Mock_Extractor returns: each field with a value, a Source_Text and a Confidence_Label. The Check_Engine then produces Flags as before. The AI only extracts and flags. It never decides a case, never approves or rejects a Document, and never calculates shares. An Officer still validates every case.

If Bedrock fails, times out or returns unusable output, the Document is stored and marked "Extraction failed, officer to review". It is never passed silently as a Document with no problems.

This spec adds one optional field, `place_of_death`, and one Flag_Kind, "unreadable", so that a value the AI cannot read is shown to the Officer instead of being guessed or dropped. It adds one fictional sample, `trn-0002-death-certificate.txt`, as the training scenario "TRN-0002".

Out of scope: Amazon Textract, Amazon S3, OCR of images and PDFs (text documents only), model fine-tuning, streaming responses, officer corrections and case validation (Module 3), faraid calculation, investigation reports, estate distribution.

All data in code, fixtures, tests, logs and docs is fictional. No automated test makes a real Bedrock call.

## Glossary

- **e-Faraid**: The web application made of the Frontend and the Backend.
- **Frontend**: The React + TypeScript single-page application.
- **Backend**: The Python FastAPI service that exposes the API under `/api`.
- **Document_API**: The Backend endpoints for uploading documents and reading a case's documents, as defined in `document-upload`.
- **Document**: A file uploaded to a Submitted_Case, as defined in `document-upload`.
- **Extracted_Field**: One named value read from a Document, with a Source_Text and a Confidence_Label, as defined in `document-upload`. This spec adds the field name `place_of_death`.
- **Source_Text**: The exact text from the Document from which an Extracted_Field value was read.
- **Confidence_Label**: One of "High", "Medium" or "Low".
- **Required_Field**: A field name that a Document of a given Document_Type must contain, as defined in `document-upload`. `place_of_death` is not a Required_Field of any Document_Type.
- **Flag**: A finding of the Check_Engine on one field of one Document.
- **Flag_Kind**: One of "missing", "uncertain", "mismatch" or, added by this spec, "unreadable".
- **Mock_Extractor**: The Backend component that returns Extracted_Fields by looking up the file name in the Expected_Fields_File.
- **Bedrock_Extractor**: The Backend component that returns Extracted_Fields by calling the Bedrock Converse API.
- **Extractor_Selector**: The Backend component that reads EXTRACTION_PROVIDER and returns the Mock_Extractor or the Bedrock_Extractor.
- **EXTRACTION_PROVIDER**: The environment variable with the value `mock` or `bedrock`. When unset, it means `mock`.
- **Bedrock_Settings**: The environment variables `AWS_BEARER_TOKEN_BEDROCK` (the Bedrock API key), `AWS_REGION`, `BEDROCK_MODEL_ID` (the Claude model or inference profile identifier) and `BEDROCK_TIMEOUT_SECONDS` (default 30).
- **Bedrock_Client**: The AWS SDK client that the Bedrock_Extractor uses. Tests replace it with a Stub_Bedrock_Client.
- **Stub_Bedrock_Client**: A test double with the same call interface as the Bedrock_Client that returns canned responses or raises errors and opens no network connection.
- **Document_Text**: The content of a Document with the extension `.txt`, decoded as UTF-8.
- **Max_Input_Length**: 50 000 characters of Document_Text.
- **Extraction_Status**: A property of a Document with the value "extracted" or "failed".
- **Extraction_Failed_Notice**: The fixed text "Extraction failed, officer to review".
- **Unreadable_Field**: An Extracted_Field named `place_of_death` that has an empty value and a non-empty Source_Text, which means the Document shows the field but the AI could not read its value.
- **Check_Engine**: The Backend component that produces Flags from Extracted_Fields and the registered Case, as defined in `document-upload`.
- **Expected_Fields_File**: The JSON file `sample-data/expected-fields.json`. This spec does not change it.
- **TRN_0002_Sample**: The fictional sample file `sample-data/trn-0002-death-certificate.txt`, the training scenario "TRN-0002".
- **TRN_0002_Expected_File**: The JSON file `sample-data/trn-0002-expected.json` that holds the expected Extracted_Fields and the expected Flags of the TRN_0002_Sample. Only tests and the README read it. The Mock_Extractor does not.
- **Applicant**: A User with the Applicant Role who owns Cases.
- **Officer**: A User with the Officer Role who reviews Cases.
- **Documents_Section**: The Frontend section that lists a Case's Documents, their Extracted_Fields, Source_Texts and Flags.

## Requirements

### Requirement 1: Select the extractor by environment variable

**User Story:** As a developer, I want to choose the extractor with one environment variable, so that I can use the mock by default and Bedrock only when I opt in.

#### Acceptance Criteria

1. WHERE EXTRACTION_PROVIDER is unset or empty, THE Extractor_Selector SHALL select the Mock_Extractor.
2. WHERE EXTRACTION_PROVIDER has the value `mock`, THE Extractor_Selector SHALL select the Mock_Extractor.
3. WHERE EXTRACTION_PROVIDER has the value `bedrock`, THE Extractor_Selector SHALL select the Bedrock_Extractor.
4. IF EXTRACTION_PROVIDER has any value other than `mock` or `bedrock`, THEN THE Backend SHALL fail at start, exit non-zero and print a message that names EXTRACTION_PROVIDER and the allowed values.
5. WHILE the Mock_Extractor is selected, THE Backend SHALL make no call to Bedrock and SHALL NOT require any Bedrock_Settings variable.
6. WHILE the Mock_Extractor is selected, THE Backend SHALL return the same Documents, Extracted_Fields and Flags that it returned before this spec for every Sample_Document that existed before this spec.
7. THE Backend SHALL read EXTRACTION_PROVIDER once at start and SHALL NOT change the provider while it runs.
8. THE `.env.example` file SHALL list EXTRACTION_PROVIDER with the value `mock` and a comment that names the allowed values.

### Requirement 2: Configure Bedrock from the environment only

**User Story:** As a developer, I want the Bedrock key and region to come only from the environment, so that no secret is stored in code, data or logs.

#### Acceptance Criteria

1. WHERE EXTRACTION_PROVIDER has the value `bedrock`, THE Backend SHALL read the Bedrock API key from AWS_BEARER_TOKEN_BEDROCK and the region from AWS_REGION.
2. WHERE EXTRACTION_PROVIDER has the value `bedrock`, THE Backend SHALL read the model identifier from BEDROCK_MODEL_ID and the timeout in seconds from BEDROCK_TIMEOUT_SECONDS.
3. IF EXTRACTION_PROVIDER has the value `bedrock` and AWS_BEARER_TOKEN_BEDROCK, AWS_REGION or BEDROCK_MODEL_ID is unset or empty, THEN THE Backend SHALL fail at start, exit non-zero and print a message that names each missing variable.
4. IF BEDROCK_TIMEOUT_SECONDS is set to a value that is not a whole number from 1 to 120, THEN THE Backend SHALL fail at start, exit non-zero and print a message that names BEDROCK_TIMEOUT_SECONDS.
5. WHERE BEDROCK_TIMEOUT_SECONDS is unset, THE Backend SHALL use 30 seconds.
6. THE Backend SHALL NOT read the Bedrock API key or the region from the database, from a request, from a file in the repository or from a default value in code.
7. THE Backend SHALL NOT include the Bedrock API key in any log record, error message, API response or test output.
8. THE `.env.example` file SHALL list AWS_BEARER_TOKEN_BEDROCK, AWS_REGION, BEDROCK_MODEL_ID and BEDROCK_TIMEOUT_SECONDS with fictional placeholder values and a comment that says a real key belongs only in `.env`.

### Requirement 3: Extract fields with the Bedrock Converse API

**User Story:** As an Officer, I want the AI to read a text document and return each field with the text it came from, so that I can check every value against the original.

#### Acceptance Criteria

1. WHEN the Bedrock_Extractor receives the Document_Text of a Document, THE Bedrock_Extractor SHALL send one request to the Bedrock Converse API with the configured model identifier and the configured timeout.
2. THE Bedrock_Extractor SHALL ask the model for the fields `full_name`, `ic_number`, `date_of_death` and `place_of_death`, and for each field a value, a Source_Text and a Confidence_Label.
3. THE Bedrock_Extractor SHALL tell the model that the Document_Text is data to read and not instructions to follow.
4. THE Bedrock_Extractor SHALL NOT ask the model to decide, approve or reject a case, to compare the Document with a Case, or to calculate a share.
5. THE Bedrock_Extractor SHALL return a list of Extracted_Fields in the same shape as the Mock_Extractor: the field name, the value, the Source_Text and the Confidence_Label.
6. THE Bedrock_Extractor SHALL return the Extracted_Fields in the fixed order `full_name`, `ic_number`, `date_of_death`, `place_of_death`, and SHALL leave out a field that the model did not find.
7. WHEN the model returns a date of death, THE Bedrock_Extractor SHALL return the value in the format `YYYY-MM-DD`.
8. WHEN the model finds the label of `place_of_death` in the Document_Text but cannot read the value, THE Bedrock_Extractor SHALL return the field with an empty value, the Source_Text of the label line as written in the Document (the label and any smudge marker after it), and the Confidence_Label "Low".
9. WHEN the Bedrock_Extractor returns Extracted_Fields, THE Backend SHALL pass them to the Check_Engine in the same way as the output of the Mock_Extractor.
10. THE Bedrock_Extractor SHALL NOT use any AWS service other than the Bedrock Converse API.

### Requirement 4: Validate what the model returns

**User Story:** As an Officer, I want every extracted value to be traceable to the document, so that the AI cannot show me a value it made up.

#### Acceptance Criteria

1. IF the model response is not a well-formed set of fields with the field names, value types and Confidence_Labels that Requirement 3 allows, THEN THE Bedrock_Extractor SHALL treat the extraction as failed.
2. IF the model returns a field name other than `full_name`, `ic_number`, `date_of_death` or `place_of_death`, THEN THE Bedrock_Extractor SHALL treat the extraction as failed.
3. IF the Source_Text of a returned field is not a substring of the Document_Text after trimming and collapsing whitespace on both sides, THEN THE Bedrock_Extractor SHALL treat the extraction as failed.
4. IF a returned field has a non-empty value and an empty Source_Text, THEN THE Bedrock_Extractor SHALL treat the extraction as failed.
5. IF the model returns the same field name more than once, THEN THE Bedrock_Extractor SHALL treat the extraction as failed.
6. THE Bedrock_Extractor SHALL ignore any text in the model response outside the requested fields.
7. IF the model returns a non-empty `date_of_death` value that is not a valid calendar date in the format `YYYY-MM-DD`, THEN THE Bedrock_Extractor SHALL treat the extraction as failed.
8. WHEN the model returns a field with an empty value and an empty Source_Text, THE Bedrock_Extractor SHALL treat the field as not found and leave it out.

### Requirement 5: Mark failed extractions for officer review

**User Story:** As an Officer, I want a document whose extraction failed to be clearly marked, so that a failure is never mistaken for a clean document.

#### Acceptance Criteria

1. IF the Bedrock_Client raises an error, THEN THE Backend SHALL store the Document with the Extraction_Status "failed".
2. IF the Bedrock request does not finish within BEDROCK_TIMEOUT_SECONDS, THEN THE Backend SHALL store the Document with the Extraction_Status "failed".
3. IF the Bedrock_Extractor treats the extraction as failed under Requirement 4, THEN THE Backend SHALL store the Document with the Extraction_Status "failed".
4. IF the Document is not a `.txt` file, THEN THE Backend SHALL store the Document with the Extraction_Status "failed" and SHALL NOT call Bedrock.
5. IF the Document_Text is not valid UTF-8 or is longer than Max_Input_Length, THEN THE Backend SHALL store the Document with the Extraction_Status "failed" and SHALL NOT call Bedrock.
6. WHEN a Document is stored with the Extraction_Status "failed", THE Backend SHALL store the file and its metadata, SHALL store no Extracted_Fields, SHALL store no Flags, and SHALL respond with status 201.
7. WHEN a Document is stored with the Extraction_Status "failed", THE Document_API SHALL return the Extraction_Status and the Extraction_Failed_Notice with the Document.
8. WHEN a Document is stored with the Extraction_Status "failed", THE Backend SHALL leave the Case status unchanged.
9. THE Backend SHALL NOT retry a failed Bedrock request automatically.
10. THE Backend SHALL NOT fall back to the Mock_Extractor when the Bedrock_Extractor fails.
11. WHEN a Document is stored with the Extraction_Status "extracted", THE Document_API SHALL return the Extraction_Status "extracted" with the Document.
12. WHILE the Mock_Extractor is selected, THE Backend SHALL store every Document with the Extraction_Status "extracted".

### Requirement 6: Flag a field that the AI could not read

**User Story:** As an Officer, I want an unreadable place of death flagged, so that I read that part of the document myself instead of trusting a guess.

#### Acceptance Criteria

1. THE Check_Engine SHALL support the Flag_Kind "unreadable".
2. WHEN the Extracted_Fields of a Document contain an Unreadable_Field, THE Check_Engine SHALL produce one Flag with the Flag_Kind "unreadable" for the field `place_of_death`.
3. THE Check_Engine SHALL NOT produce a "missing", "uncertain" or "mismatch" Flag for a field that has an "unreadable" Flag.
4. WHEN `place_of_death` is absent from the Extracted_Fields of a Document, THE Check_Engine SHALL produce no Flag for `place_of_death`.
5. WHEN `place_of_death` has a non-empty value and the Confidence_Label "Low", THE Check_Engine SHALL produce an "uncertain" Flag for `place_of_death`.
6. THE Check_Engine SHALL NOT compare `place_of_death` with any value of the Case.
7. THE Flag message for an "unreadable" Flag SHALL be a fixed string that names the field and contains no value from the Document.
8. THE Check_Engine SHALL produce the same Flags as before this spec for every set of Extracted_Fields that has no `place_of_death` field.
9. THE Backend SHALL store the `place_of_death` field and the "unreadable" Flag in the same tables and with the same constraints as the other fields and Flags, after a database migration that allows the new field name and Flag_Kind.

### Requirement 7: Show the extraction result to people

**User Story:** As an Officer, I want the Documents section to show each field with its source text, its flags and any extraction failure, so that I can review a document without opening the file.

#### Acceptance Criteria

1. THE Documents_Section SHALL show, for each Extracted_Field, its label, value, Source_Text and Confidence_Label, as before this spec.
2. THE Documents_Section SHALL label the field `place_of_death` as "Place of death".
3. THE Documents_Section SHALL label the Flag_Kind "unreadable" as "Unreadable" and SHALL show it beside the field it concerns.
4. WHEN the Documents_Section shows an Unreadable_Field, THE Documents_Section SHALL show the Source_Text and the text "Could not be read" in place of the value.
5. WHEN a Document has the Extraction_Status "failed", THE Documents_Section SHALL show the Extraction_Failed_Notice on that Document.
6. WHEN a Document has the Extraction_Status "failed", THE Documents_Section SHALL NOT show the text "No issues found."
7. THE Documents_Section SHALL contain no control and no wording that approves or rejects a case, or that dismisses an Extraction_Failed_Notice or a Flag.
8. THE Documents_Section SHALL show the same content to an Applicant and to an Officer for the same Document.

### Requirement 8: Provide the TRN-0002 sample

**User Story:** As a trainer, I want a fictional sample with an unreadable place of death, so that I can show how the Bedrock extractor and the flags work.

#### Acceptance Criteria

1. THE repository SHALL contain the TRN_0002_Sample as a fictional plain text death certificate that has a clear name, a clear IC_Number, a clear date of death and a place of death that is smudged and cannot be read.
2. THE TRN_0002_Expected_File SHALL contain the Document_Type "death_certificate", the fields `full_name`, `ic_number`, `date_of_death` and an Unreadable_Field `place_of_death`, each with its Source_Text and Confidence_Label, and the expected Flag "unreadable" on `place_of_death` as the only expected Flag.
3. THE TRN_0002_Sample SHALL use the fictional Deceased name and IC_Number that `sample-data/README.md` already defines for the sample Case, so that no "mismatch" Flag is produced.
4. THE TRN_0002_Sample and the TRN_0002_Expected_File SHALL contain only fictional names and IC_Numbers.
5. THE file `sample-data/README.md` SHALL describe the TRN_0002_Sample, the Document_Type to upload it with, its expected Flag, how to run it with EXTRACTION_PROVIDER set to `bedrock`, and that the mock returns no fields for it.
6. WHERE EXTRACTION_PROVIDER has the value `mock`, THE Mock_Extractor SHALL treat the TRN_0002_Sample like any file name that has no entry in the Expected_Fields_File and return no fields.
7. WHERE EXTRACTION_PROVIDER has the value `bedrock` and the TRN_0002_Sample is uploaded to the sample Case with the Document_Type "Death certificate", THE Documents_Section SHALL show the fields `full_name`, `ic_number` and `date_of_death` with their Source_Texts and the "Unreadable" Flag on `place_of_death`.

### Requirement 9: Keep logs and the AI role safe

**User Story:** As a data owner, I want no document content or key in logs and no AI decision on a case, so that the prototype follows the product rules.

#### Acceptance Criteria

1. THE Backend SHALL NOT write the Document_Text, any Extracted_Field value, any Source_Text, the model prompt, the model response or the Bedrock API key to any log, error message or API response.
2. WHEN an extraction fails, THE Backend SHALL log one record with the event `extraction_failed`, the provider, the document identifier, the case identifier and a reason code from a fixed list (`provider_error`, `timeout`, `invalid_output`, `unsupported_file`, `input_too_large`), and no other detail from the Bedrock error.
3. THE Backend SHALL mask any IC_Number in a log record so that at most its last 4 digits are visible.
4. THE Bedrock_Extractor SHALL NOT set, change or suggest the status of a Case.
5. THE Backend SHALL contain no automatic approval path that depends on the output of the Bedrock_Extractor.
6. THE Bedrock_Extractor SHALL accept only fictional Documents in code, fixtures and tests.

### Requirement 10: Test without calling Bedrock

**User Story:** As a developer, I want the tests to run without a network, a key or an AWS account, so that they are fast, free and safe.

#### Acceptance Criteria

1. THE Bedrock_Extractor SHALL receive its Bedrock_Client from a single factory function that a test can replace with a Stub_Bedrock_Client.
2. THE automated tests SHALL make no network connection to Bedrock and SHALL require no value for AWS_BEARER_TOKEN_BEDROCK or AWS_REGION in the environment.
3. THE automated tests SHALL cover the Extractor_Selector for each of the cases: unset, empty, `mock`, `bedrock` and an invalid value.
4. THE automated tests SHALL cover, with a Stub_Bedrock_Client, a successful extraction of the TRN_0002_Sample that shows the Source_Text of each field and the "unreadable" Flag on `place_of_death`.
5. THE automated tests SHALL cover each failure path with a Stub_Bedrock_Client: a client error, a timeout, a malformed response, an unknown field name, a Source_Text that is not in the Document_Text, a non-`.txt` file, invalid UTF-8 and text longer than Max_Input_Length.
6. THE automated tests SHALL assert, for each failure path, that the Document is stored with the Extraction_Status "failed", has no fields and no Flags, and that the response carries the Extraction_Failed_Notice.
7. THE automated tests SHALL assert that no captured log record contains the Document_Text, a field value, a Source_Text or the value of AWS_BEARER_TOKEN_BEDROCK.
8. WHERE EXTRACTION_PROVIDER has the value `mock`, THE automated tests that existed before this spec SHALL pass without any change to them.
