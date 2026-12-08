# LLM test documents (fictional)

Real-looking scans and phone photos for testing the **Bedrock** extractor. Every file is fictional and marked "SPECIMEN - FICTIONAL". None of them copies a real government design.

Set `EXTRACTION_PROVIDER=bedrock` in `.env`, then `docker compose restart backend`.

> With the **mock** extractor these files return no fields, because the mock only knows the file names in `../expected-fields.json`. Every required field then shows as "missing". That's expected.

## Case to register first

| Field | Value |
|---|---|
| Deceased name | Abdul Rahman bin Yusof |
| Deceased IC number | 500101-14-1234 |
| Date of death | 2026-03-14 |

## Files

| # | File | Upload as | Expected flags | What it tests |
|---|---|---|---|---|
| 01 | `01-death-certificate-clean-scan.pdf` | Death certificate | none | Scanned PDF with no text layer. Bilingual labels, and a Malay date ("14 Mac 2026"). |
| 02 | `02-death-certificate-name-mismatch-photo.jpg` | Death certificate | mismatch `full_name` | Phone photo. The certificate is for Ahmad Faizal bin Hassan. |
| 03 | `03-death-certificate-missing-date-scan.pdf` | Death certificate | missing `date_of_death` | The date-of-death line is blank. |
| 04 | `04-death-certificate-smudged-place-photo.jpg` | Death certificate | unreadable `place_of_death` | The place of death is smudged. The AI should say it can't read it, not guess. |
| 05 | `05-ic-copy-clean.png` | IC copy | none | Clear IC copy. The name is split over two lines. |
| 06 | `06-ic-copy-ic-mismatch-photo.jpg` | IC copy | mismatch `ic_number` | IC number is 600202-10-5678. |
| 07 | `07-ic-copy-blurry-photo.jpg` | IC copy | uncertain `full_name`, `ic_number` (or extraction failed) | Dark, blurry, low-resolution photo. This one varies the most between runs. |

Each file has a `NN-....expected.json` with the expected fields, `source_text` and confidence. The model may word `source_text` or pick a confidence level a little differently. Check the **flags** first.

## Good things to show in class

- **04:** does the AI leave the place of death empty, or does it invent a hospital? Inventing one is the risk the officer check is there for.
- **07:** Low confidence becomes an "uncertain" flag, and the officer decides. If the AI reads it with High confidence, that's a talking point too.
- **01 and 03:** the PDFs are images only. The AI has to read the picture; there is no text to copy.
