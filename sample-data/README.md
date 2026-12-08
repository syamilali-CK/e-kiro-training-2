# Sample data (fictional)

All names, IC numbers and documents here are fictional. They exist only to test the mock extractor and the checks in the `document-upload` spec.

## Case to register

Register and submit a case with these values, so that the "no flag" and "mismatch" samples behave as listed.

| Field | Value |
|---|---|
| Deceased name | Abdul Rahman bin Yusof |
| Deceased IC number | 500101-14-1234 |
| Date of death | 2026-03-14 (optional, not compared) |

Other case fields (state, relationship, heirs) can be any fictional values.

## Files

The mock extractor looks up the file name in `expected-fields.json`. It never reads the file content. Upload each file with the Document type shown.

| File | Document type | Expected flags | What it demonstrates |
|---|---|---|---|
| `death-certificate-clean.pdf` | Death certificate | none | All fields match the case. |
| `death-certificate-name-mismatch.jpg` | Death certificate | mismatch `full_name` | Name differs from the case (Ahmad Faizal bin Hassan). |
| `death-certificate-missing-date.pdf` | Death certificate | missing `date_of_death` | A required field is not found. |
| `ic-copy-clean.png` | IC copy | none | Name and IC number match the case. |
| `ic-copy-ic-mismatch.png` | IC copy | mismatch `ic_number` | IC number differs from the case (600202-10-5678). |
| `ic-copy-low-confidence.jpg` | IC copy | uncertain `full_name` | Value matches the case but has Low confidence. |
| `other-letter.txt` | Other | none | Plain text file, no required fields, no comparison. |

The PDF, JPG and PNG files are tiny placeholders that carry the correct signature bytes so they pass upload validation. They are not real documents. A file name with no entry in `expected-fields.json` returns no fields, so every required field is flagged "missing".

## TRN-0002: unreadable place of death (Bedrock)

This scenario needs the optional Bedrock extractor from the `bedrock-extraction` spec. The file is plain text with a fictional certificate. The place of death is smudged on purpose.

| Item | Value |
|---|---|
| Case to register | The same case as above (Abdul Rahman bin Yusof, 500101-14-1234) |
| File | `trn-0002-death-certificate.txt` |
| Document type | Death certificate |
| Expected flag | unreadable `place_of_death` (no other flag) |
| Expected fields | `trn-0002-expected.json` |

Steps:

1. In `.env`, set `EXTRACTION_PROVIDER=bedrock` and the Bedrock variables (`AWS_BEARER_TOKEN_BEDROCK`, `AWS_REGION`, `BEDROCK_MODEL_ID`). Never commit `.env` or write the key anywhere else.
2. Restart the backend: `docker compose up -d backend`.
3. Register and submit the case above.
4. Upload `trn-0002-death-certificate.txt` as "Death certificate".
5. Expect three read fields (name, IC number, date of death) with their Source_Text, and an "Unreadable" flag on place of death that shows its Source_Text and "Could not be read".

With `EXTRACTION_PROVIDER=mock` (the default) this file returns no fields, like any file name with no entry in `expected-fields.json`, so every required field is flagged "missing".

The model's reading is not deterministic. The Source_Text wording can differ slightly between runs, but it always stays inside the document text.

## TRN-0003 and TRN-0004: scanned PDF and photo (Bedrock)

These scenarios need the optional Bedrock extractor. `trn-0003-death-certificate-scan.pdf` is a one-page scanned certificate (an image with no text layer). `trn-0004-ic-copy-photo.png` is a photo of a fictional identity card. Both are marked `FICTIONAL - TRAINING ONLY`. On TRN-0003 the place of death is covered by a smudge on purpose.

| Item | TRN-0003 | TRN-0004 |
|---|---|---|
| Case to register | The same case as above (Abdul Rahman bin Yusof, 500101-14-1234) | The same case |
| File | `trn-0003-death-certificate-scan.pdf` | `trn-0004-ic-copy-photo.png` |
| Document type | Death certificate | IC copy |
| Expected fields | Three: name, IC number, date of death | Two: name, IC number |
| Expected flag | unreadable `place_of_death` | none |
| Expected details | `trn-0003-expected.json` | `trn-0004-expected.json` |

Steps:

1. In `.env`, set `EXTRACTION_PROVIDER=bedrock` and the Bedrock variables (`AWS_BEARER_TOKEN_BEDROCK`, `AWS_REGION`, `BEDROCK_MODEL_ID`). Also set `BEDROCK_TIMEOUT_SECONDS=60`, because reading an image takes longer than reading text. Never commit `.env` or write the key anywhere else.
2. Restart the backend: `docker compose up -d backend`.
3. Register and submit the case above.
4. Upload `trn-0003-death-certificate-scan.pdf` as "Death certificate". Expect three read fields with their Source_Text, and an "Unreadable" flag on place of death.
5. Upload `trn-0004-ic-copy-photo.png` as "IC copy". Expect two read fields with their Source_Text and no flag.

With `EXTRACTION_PROVIDER=mock` (the default) both files return no fields, like any file name with no entry in `expected-fields.json`, so every required field is flagged "missing".

The model's reading is not deterministic. The Source_Text wording can differ slightly between runs, but it always stays inside the text the model read from the file.

The two sample files are generated, not drawn by hand. To regenerate them (only needed if a sample changes), run:

```
docker compose run --rm --no-deps -v ./sample-data:/out backend python -m app.tools.generate_trn_samples /out
```

The existing placeholder PDF and image samples in the Files table (`.pdf`, `.jpg`, `.png`) are not real files. Under `EXTRACTION_PROVIDER=bedrock` they fail with "Extraction failed, officer to review". Use them with `mock`.
