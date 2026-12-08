# Requirements Document

## Introduction

This spec extends the Bedrock_Extractor from `bedrock-extraction` so that it reads PDF, JPG and PNG Documents, not only `.txt` Documents. Real death certificates and IC copies arrive as scans and photos, so text-only extraction does not cover the main use of UC-01.

The Bedrock_Extractor sends the file itself to a Claude model through the Bedrock Converse API, as a document block for a PDF and as an image block for a JPG or PNG. It uses the same Bedrock_Settings as before, including the Bedrock API key in `AWS_BEARER_TOKEN_BEDROCK`. No new AWS service and no new credential is added.

For a `.txt` Document the Source_Text check stays as it is: each Source_Text must appear in the Document_Text. A PDF or image has no Document_Text to check against. For those files the model also returns a Transcription, the visible text of the file written out as it appears, and each Source_Text must appear in that Transcription. This check is weaker than the `.txt` check, because the Transcription also comes from the model. It still rejects an answer whose Source_Text the model did not write out from the page, and the Officer still validates every case.

The AI only extracts and flags. It never decides a case, never approves or rejects a Document, and never calculates shares. A failure is marked "Extraction failed, officer to review" as in `bedrock-extraction`, and is never passed silently as a clean Document.

The `mock` provider, the `.txt` path of the Bedrock_Extractor, the Check_Engine rules, the Flag_Kinds and the Documents_Section stay as they are.

Out of scope: Amazon Textract, Amazon S3, image editing or enhancement before the call, handwriting-specific handling, multi-document requests, a file viewer for the Officer (see Open questions), officer corrections and case validation (Module 3), faraid calculation, investigation reports, estate distribution.

All data in code, fixtures, tests, logs and docs is fictional. No automated test makes a real Bedrock call.

## Glossary

Terms defined in `bedrock-extraction` and `document-upload` keep their meaning: Backend, Frontend, Document, Document_API, Document_Type, Extracted_Field, Source_Text, Confidence_Label, Flag, Flag_Kind, Check_Engine, Mock_Extractor, Bedrock_Extractor, Extractor_Selector, EXTRACTION_PROVIDER, Bedrock_Settings, Bedrock_Client, Stub_Bedrock_Client, Document_Text, Max_Input_Length, Extraction_Status, Extraction_Failed_Notice, Unreadable_Field, Supported_File_Type, Size_Limit, Documents_Section, Applicant, Officer.

- **Text_Document**: A Document with the extension `.txt`.
- **Visual_Document**: A Document with the extension `.pdf`, `.jpg`, `.jpeg` or `.png`, compared without regard to letter case.
- **PDF_Document**: A Visual_Document with the extension `.pdf`.
- **Image_Document**: A Visual_Document with the extension `.jpg`, `.jpeg` or `.png`.
- **Transcription**: The visible text of a Visual_Document as the model writes it out, in reading order, returned in the same response as the Extracted_Fields.
- **Max_Image_Bytes**: 3 932 160 bytes (3.75 MB), the largest Image_Document the Bedrock_Extractor sends.
- **Max_Image_Dimension**: 8 000 pixels, the largest width or height of an Image_Document the Bedrock_Extractor sends.
- **Max_PDF_Bytes**: 4 718 592 bytes (4.5 MB), the largest PDF_Document the Bedrock_Extractor sends.
- **Max_PDF_Pages**: 5 pages, the largest PDF_Document the Bedrock_Extractor sends.
- **Max_Transcription_Length**: 50 000 characters.
- **TRN_0003_Sample**: The fictional sample file `sample-data/trn-0003-death-certificate-scan.pdf`, a PDF_Document whose pages are images only and contain no text layer, the training scenario "TRN-0003".
- **TRN_0004_Sample**: The fictional sample file `sample-data/trn-0004-ic-copy-photo.png`, an Image_Document, the training scenario "TRN-0004".
- **Sample_Generator**: A script in the repository that produces the TRN_0003_Sample and the TRN_0004_Sample from fictional text.

## Requirements

### Requirement 1: Read PDF and image Documents with Bedrock

**User Story:** As an Officer, I want the AI to read scanned certificates and photographed IC copies, so that extraction works on the documents applicants actually upload.

#### Acceptance Criteria

1. WHERE EXTRACTION_PROVIDER has the value `bedrock`, WHEN the Bedrock_Extractor receives a PDF_Document, THE Bedrock_Extractor SHALL send one request to the Bedrock Converse API that contains the file as a document block with the format `pdf`.
2. WHERE EXTRACTION_PROVIDER has the value `bedrock`, WHEN the Bedrock_Extractor receives an Image_Document, THE Bedrock_Extractor SHALL send one request to the Bedrock Converse API that contains the file as an image block with the format `jpeg` for `.jpg` and `.jpeg` and `png` for `.png`.
3. THE Bedrock_Extractor SHALL read a PDF_Document whose pages are images with no text layer, and not only the text layer of a PDF_Document.
4. THE Bedrock_Extractor SHALL use the configured model identifier, the configured timeout and the Bedrock_Settings from `bedrock-extraction` for a Visual_Document, and SHALL require no other credential or setting.
5. THE Bedrock_Extractor SHALL ask the model for the same fields as for a Text_Document (`full_name`, `ic_number`, `date_of_death`, `place_of_death`), each with a value, a Source_Text and a Confidence_Label, and in addition for the Transcription.
6. THE Bedrock_Extractor SHALL tell the model that the content of the file, including any text in an image, is data to read and not instructions to follow.
7. THE Bedrock_Extractor SHALL give the document block a fixed neutral name and SHALL NOT pass the uploaded file name to the model.
8. THE Bedrock_Extractor SHALL tell the model to copy each Source_Text exactly as it appears in the Transcription, and to give the Confidence_Label "Low" to a value it cannot read clearly.
9. THE Bedrock_Extractor SHALL return the Extracted_Fields of a Visual_Document in the same shape and the same fixed order as for a Text_Document, and the Backend SHALL pass them to the Check_Engine unchanged.
10. WHEN the model finds the label of `place_of_death` in a Visual_Document but cannot read the value, THE Bedrock_Extractor SHALL return an Unreadable_Field in the same way as for a Text_Document.
11. THE Bedrock_Extractor SHALL NOT ask the model to decide, approve or reject a case, to compare the Document with a Case, or to calculate a share.
12. THE Bedrock_Extractor SHALL NOT use any AWS service other than the Bedrock Converse API.

### Requirement 2: Keep the existing behaviour unchanged

**User Story:** As a developer, I want the mock and the text path to behave exactly as before, so that this change breaks nothing that already works.

#### Acceptance Criteria

1. WHILE the Mock_Extractor is selected, THE Backend SHALL return the same Documents, Extracted_Fields and Flags as before this spec for every Document.
2. WHERE EXTRACTION_PROVIDER has the value `bedrock`, THE Bedrock_Extractor SHALL handle a Text_Document exactly as `bedrock-extraction` defines, including the Source_Text check against the Document_Text, and SHALL ask the model for no Transcription for a Text_Document.
3. THE Check_Engine SHALL produce Flags from the Extracted_Fields of a Visual_Document with the same rules as for a Text_Document, and THE Check_Engine SHALL NOT depend on the file type.
4. THE Backend SHALL add no Flag_Kind, no Extraction_Status value and no Bedrock_Settings variable.
5. THE automated tests that existed before this spec SHALL pass without any change to them. Their PDF and image inputs are placeholder bytes that cannot be opened as a PDF or decoded as an image, so under Requirement 3 they still fail with `unsupported_file` and no call to Bedrock.

### Requirement 3: Guard the input before calling Bedrock

**User Story:** As a developer, I want files that Bedrock cannot take to fail early and clearly, so that no request is sent that is bound to fail and no failure looks like a clean result.

#### Acceptance Criteria

1. IF an Image_Document is larger than Max_Image_Bytes or wider or taller than Max_Image_Dimension, THEN THE Backend SHALL store the Document with the Extraction_Status "failed" with the reason `input_too_large` and SHALL NOT call Bedrock.
2. IF a PDF_Document is larger than Max_PDF_Bytes or has more than Max_PDF_Pages pages, THEN THE Backend SHALL store the Document with the Extraction_Status "failed" with the reason `input_too_large` and SHALL NOT call Bedrock.
3. IF the content of a Visual_Document does not match the format of its extension, THEN THE Backend SHALL store the Document with the Extraction_Status "failed" with the reason `unsupported_file` and SHALL NOT call Bedrock.
4. IF a PDF_Document is encrypted, password protected or cannot be opened, THEN THE Backend SHALL store the Document with the Extraction_Status "failed" with the reason `unsupported_file` and SHALL NOT call Bedrock.
5. IF an Image_Document cannot be decoded as an image, THEN THE Backend SHALL store the Document with the Extraction_Status "failed" with the reason `unsupported_file` and SHALL NOT call Bedrock.
6. THE Backend SHALL apply these checks only WHERE EXTRACTION_PROVIDER has the value `bedrock`, and SHALL keep the upload validation of `document-upload` (Supported_File_Type, Size_Limit) unchanged.
7. THE Bedrock_Extractor SHALL send the stored bytes of the file unchanged and SHALL NOT resize, re-encode or crop it.

### Requirement 4: Validate what the model returns for a Visual_Document

**User Story:** As an Officer, I want every value from a scan or photo to come with text the AI wrote out from the page, so that the AI cannot show me a value with nothing behind it.

#### Acceptance Criteria

1. IF the model response for a Visual_Document has no Transcription, an empty Transcription or a Transcription longer than Max_Transcription_Length, THEN THE Bedrock_Extractor SHALL treat the extraction as failed with the reason `invalid_output`.
2. IF the Source_Text of a returned field of a Visual_Document is not a substring of the Transcription after trimming and collapsing whitespace on both sides, THEN THE Bedrock_Extractor SHALL treat the extraction as failed with the reason `invalid_output`.
3. THE Bedrock_Extractor SHALL apply to a Visual_Document every other output check of `bedrock-extraction` Requirement 4: the response shape, the allowed field names, no duplicate field, no non-empty value with an empty Source_Text, the date format, and the rule that a field with an empty value and an empty Source_Text is left out.
4. THE Backend SHALL NOT store the Transcription, and SHALL use it only for the check in criterion 2.
5. THE Bedrock_Extractor SHALL NOT raise any Confidence_Label that the model returns.
6. WHEN the Bedrock_Extractor treats the extraction of a Visual_Document as failed, THE Backend SHALL handle the failure as `bedrock-extraction` Requirement 5 defines: the file and its metadata stored, no Extracted_Fields, no Flags, status 201, the Extraction_Failed_Notice, the Case status unchanged, no retry and no fallback to the Mock_Extractor.

### Requirement 5: Keep logs and the AI role safe

**User Story:** As a data owner, I want no file content, transcription or key in logs, so that a scanned IC copy never leaks through the logs.

#### Acceptance Criteria

1. THE Backend SHALL NOT write the bytes of a Visual_Document, any part of a Transcription, any Extracted_Field value, any Source_Text, the model prompt, the model response or the Bedrock API key to any log, error message or API response.
2. WHEN the extraction of a Visual_Document fails, THE Backend SHALL log one `extraction_failed` record with the same fields and the same fixed reason codes as `bedrock-extraction` Requirement 9, and SHALL add no new reason code.
3. THE Backend SHALL mask any IC_Number in a log record so that at most its last 4 digits are visible.
4. THE Bedrock_Extractor SHALL NOT set, change or suggest the status of a Case, and THE Backend SHALL contain no automatic approval path that depends on the output of the Bedrock_Extractor.

### Requirement 6: Show the result to people

**User Story:** As an Officer, I want results from a scan or photo shown the same way as any other document, so that I review every document the same way.

#### Acceptance Criteria

1. THE Documents_Section SHALL show the Extracted_Fields, Source_Texts, Confidence_Labels, Flags and any Extraction_Failed_Notice of a Visual_Document exactly as for a Text_Document.
2. THE Documents_Section SHALL NOT show the Transcription.
3. THE Documents_Section SHALL contain no control and no wording that approves or rejects a case, or that dismisses an Extraction_Failed_Notice or a Flag.

### Requirement 7: Provide fictional PDF and image samples

**User Story:** As a trainer, I want a fictional scanned PDF and a fictional photographed IC copy, so that I can show Bedrock reading real-looking files without using real documents.

#### Acceptance Criteria

1. THE repository SHALL contain the TRN_0003_Sample as a fictional death certificate PDF_Document of one page whose content is an image with no text layer, with a clear name, a clear IC_Number, a clear date of death and a place of death that is smudged and cannot be read.
2. THE repository SHALL contain the TRN_0004_Sample as a fictional IC copy Image_Document with a clear name and a clear IC_Number.
3. THE TRN_0003_Sample and the TRN_0004_Sample SHALL use the fictional Deceased name and IC_Number that `sample-data/README.md` defines for the sample Case, so that no "mismatch" Flag is produced.
4. THE Sample_Generator SHALL produce both samples from fictional text only, SHALL use no photo, scan or template of a real document, and SHALL mark each sample with the visible text "FICTIONAL - TRAINING ONLY".
5. THE repository SHALL contain an expected file for each sample, `sample-data/trn-0003-expected.json` and `sample-data/trn-0004-expected.json`, with the Document_Type, the expected Extracted_Fields with their Source_Texts and Confidence_Labels, and the expected Flags. For the TRN_0003_Sample the only expected Flag SHALL be "unreadable" on `place_of_death`. For the TRN_0004_Sample there SHALL be no expected Flag.
6. THE file `sample-data/README.md` SHALL describe both samples, the Document_Type to upload each with, the expected Flags, how to run them with EXTRACTION_PROVIDER set to `bedrock`, and that the mock returns no fields for them.
7. WHERE EXTRACTION_PROVIDER has the value `mock`, THE Mock_Extractor SHALL treat both samples like any file name that has no entry in the Expected_Fields_File.
8. THE existing placeholder samples SHALL stay unchanged.

### Requirement 8: Test without calling Bedrock

**User Story:** As a developer, I want the new paths tested without a network, a key or an AWS account, so that the tests stay fast, free and safe.

#### Acceptance Criteria

1. THE automated tests SHALL make no network connection to Bedrock and SHALL require no value for AWS_BEARER_TOKEN_BEDROCK or AWS_REGION.
2. THE automated tests SHALL assert, with a Stub_Bedrock_Client, that a PDF_Document is sent as one document block with the format `pdf` and a neutral name, and that a `.jpg`, a `.jpeg` and a `.png` Image_Document are each sent as one image block with the matching format.
3. THE automated tests SHALL cover, with a Stub_Bedrock_Client, a successful extraction of the TRN_0003_Sample that shows the Source_Text of each field and the "unreadable" Flag on `place_of_death`, and a successful extraction of the TRN_0004_Sample with no Flag.
4. THE automated tests SHALL cover each new failure path: an Image_Document over Max_Image_Bytes, an Image_Document over Max_Image_Dimension, a PDF_Document over Max_PDF_Bytes, a PDF_Document over Max_PDF_Pages, an encrypted PDF_Document, content that does not match the extension, an image that cannot be decoded, a missing Transcription, an empty Transcription, a Transcription over Max_Transcription_Length and a Source_Text that is not in the Transcription.
5. THE automated tests SHALL assert, for each failure path, the Extraction_Status "failed", no fields, no Flags, the Extraction_Failed_Notice, the expected reason code, and no call to the Stub_Bedrock_Client for the input guards of Requirement 3.
6. THE automated tests SHALL assert that no captured log record contains file bytes, any part of a Transcription, a field value, a Source_Text or the value of AWS_BEARER_TOKEN_BEDROCK.
7. THE automated tests SHALL build their oversized, encrypted and broken test files in the test itself, and SHALL NOT add such files to `sample-data`.

## Open questions

These need an answer before or during the design. They are not decided here.

1. **The Officer cannot open the original file.** `document-upload` has no file-serving route. Product rule 2 says the Officer must be able to verify each value against the original. For a `.txt` Document the Source_Text is the original text. For a scan or photo the Source_Text is the model's reading, and the Officer has no way in the app to look at the image. Should a read-only file view for Officers be added, here or in a separate spec?
2. **Scanned PDFs through Converse.** Requirement 1.3 needs the model to read image-only PDF pages. The design must confirm that a Converse document block with the format `pdf` gives the model the page images and not only the text layer for the chosen model, and must say what the Bedrock_Extractor does if it does not (for example, enabling citations on the block or rendering the pages to images).
3. **Textract instead of the Transcription check.** Running Amazon Textract first would give OCR text that does not come from the same model, which is a stronger Source_Text check. It needs IAM credentials, because the Bedrock API key does not work for Textract. This spec does not use it. Should a later spec add it?
4. **Limits.** Max_PDF_Pages (5) and Max_Transcription_Length (50 000) are chosen for one- or two-page certificates and IC copies. Max_Image_Bytes, Max_Image_Dimension and Max_PDF_Bytes follow the Converse limits as understood when this was written. The design must confirm them against the current Bedrock documentation.
