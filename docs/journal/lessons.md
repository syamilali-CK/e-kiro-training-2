# Lessons

Entries about what went wrong during development, why, the fix, and a suggested steering rule. Append only.


## 2026-12-08: pdf-image-extraction task 2.5, flaky existing test
- Working on: Property 3 test; the full suite failed on tests/test_prop_bedrock_input_guards.py::test_invalid_utf8_stops_the_call.
- What went wrong: Hypothesis drew b'\xc2\x80(', which is valid UTF-8, so the test's precondition (decode raises UnicodeDecodeError) failed.
- Why: the generator replaces only \xff in the random prefix, so a random lead byte plus the fixed \x80 marker can form a valid character.
- Fix: not applied. The spec forbids editing existing tests. Proposed: also replace \xc2-\xf4 bytes in the prefix. Awaiting user approval.
- Suggested steering rule: property tests that need invalid input must construct it by design, not by random bytes plus a marker.

## 2026-12-08: pdf-image-extraction task 1.2/1.3, JPEG truncation not caught
- Working on: check_image in backend/app/services/visual_guards.py and its property test.
- What went wrong: the design assumed Image.verify() rejects broken images, but Pillow's verify() does nothing for JPEG, so a truncated JPEG body passes the guard.
- Why: verify() is implemented per format and is a no-op for JPEG.
- Fix: not applied. The test covers body truncation for PNG only. A JPEG with a damaged body reaches Bedrock and fails as provider_error. Needs a decision: accept, or load() the image after verify().
- Suggested steering rule: when a design relies on a library check, confirm it per file format with a quick experiment before writing the spec.
- Also: sub-agent for task 2.5 was cancelled mid-run, so the task is in progress and its test file is unverified.
## 2026-12-08: pdf-image-extraction task 6, sub-agent connection failure
- Working on: final checkpoint (full backend and frontend test runs).
- What went wrong: the sub-agent failed with getaddrinfo ENOTFOUND oidc.us-east-1.amazonaws.com before running anything. Task 6 was reset to not_started.
- Why: no network access to the AWS sign-in endpoint from the host (cause not confirmed).
- Fix: none yet. Rerun task 6 once the connection works.
- Also: checkpoint 3 hit the known flaky test (see the earlier entry). The user chose to continue without editing it, so it may fail again in task 6.
- Suggested steering rule: record known flaky tests in tech.md so checkpoints can treat them as known failures.
## 2026-12-08: pdf-image-extraction task 6, known flaky test failed the final checkpoint
- Working on: final checkpoint (backend and frontend test runs).
- What went wrong: test_invalid_utf8_stops_the_call in tests/test_prop_bedrock_input_guards.py failed. Hypothesis found b'\xc2\x80(' , which is valid UTF-8, so no UnicodeDecodeError was raised.
- Why: the existing test's generator can produce valid UTF-8 and treat it as invalid. Not confirmed as pre-existing by a run on the earlier commit.
- Fix: not applied. The no-edit rule for existing tests blocks it. Task 6 stays in progress until the user picks: fix the generator, re-run, or accept.
- Suggested steering rule: list known flaky tests in tech.md, and let a spec allow a named exception for fixing a broken existing test.

## 2026-12-08: pdf-image-extraction task 6, flaky test fixed with user approval
- Working on: final checkpoint, after the user chose "Fix the generator".
- What went wrong: the orchestrator dispatched the sub-agent while task 6 was already in_progress, and the dispatch was rejected until the status was set again.
- Fix: added _is_invalid_utf8 and .filter() to _invalid_utf8 in tests/test_prop_bedrock_input_guards.py (only edit to an existing test). Backend 248 passed, 3 skipped; frontend 54 passed. The earlier "fix not applied" entries are now resolved.
- Suggested steering rule: re-send task_update(in_progress) before every sub-agent dispatch, including re-dispatches of the same task.

## 2026-12-08 - Setup instructions given in the wrong shell
- Working on: telling the user how to start the stack after pushing the repo to GitHub.
- What went wrong: I gave only PowerShell commands (`Copy-Item`). The user ran them in a Codespaces bash terminal and got `command not found`.
- Why: I assumed the shell from the local Windows session. The user said they had pushed to GitHub and could be in Codespaces.
- Fix: gave the bash equivalents (`cp .env.example .env`, `bash scripts/smoke-check.sh`).
- Suggested steering rule: when giving run commands, show both the PowerShell and Bash versions, or ask which environment the user is in.

## 2026-12-08 - Failed extraction leaves no cause in the logs
- Working on: diagnosing `extraction_status: failed` on uploaded death certificate images (Bedrock provider).
- What went wrong: I told the user the backend log would show the Bedrock error. It showed only `201 Created` for the uploads and no error line.
- Why: I assumed the extraction code logs the exception. It catches the failure and sets `failed` silently. I had not checked the code.
- Fix: asked the user to check the provider, model and region values and whether the key is set (names only) inside the container. Offered to add logging of the exception class and error code only.
- Suggested steering rule: any failure path that sets a `failed` status must log the exception class and error code, never document text, IC numbers or keys.

## 2026-12-08 - Correction: extraction failures are logged, but not visible
- Working on: the same failed-extraction diagnosis (Bedrock provider).
- What went wrong: my earlier lesson says the extraction code fails silently. That was wrong. `document_service.py` calls `log_extraction_failed`, which logs a reason code on the `app.documents` logger at INFO.
- Why: I made the claim without reading the code. The line probably does not reach the container logs because only uvicorn's own logging is configured to print. This is unconfirmed.
- Fix: read `logging_utils.py` and `document_service.py`, then told the user. Offered to make the `app.documents` INFO lines print in `docker compose logs backend`.
- Suggested steering rule: read the code path before telling the user what the logs will or will not show.

## 2026-12-08 - Bedrock extraction failed: temperature rejected by Haiku 5.5
- Working on: image extractions stuck at `extraction_status: failed` with `BEDROCK_MODEL_ID=global.anthropic.claude-haiku-5-5`.
- What went wrong: every Converse call sent `inferenceConfig.temperature = 0`. Bedrock returned `ValidationException: temperature is deprecated for this model`. The extractor maps all Bedrock errors to `provider_error`, so the cause was hidden.
- Why: the bedrock-extraction design copied `temperature: 0` from older Claude models. A plain text test call without it passed, which hid the problem until I replayed the real request settings.
- Fix: removed `temperature` from `_converse` in `bedrock_extractor.py`. Not yet re-tested with a real upload.
- Suggested steering rule: when switching `BEDROCK_MODEL_ID`, replay the exact production request settings (inference config and tool config) once and read the raw AWS error before assuming the model works.
