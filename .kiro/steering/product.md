---
inclusion: always
---

# Product: e-Faraid Inheritance Module (POC UC-01)

A training prototype for MAIS officers and applicants. It is not a production system.

## Scope (UC-01 only)
Applicants register an inheritance case and submit documents. AI extracts and checks document fields. An officer validates every case.

Out of scope: faraid share calculation, investigation reports, estate distribution. Do not add them. They need separate specs and different legal review.

## Users
- Applicant: registers a case and submits documents.
- Officer (MAIS): reviews and validates every case.

## Main flow
Applicant logs in → registers a case → submits documents → AI extracts and checks fields → officer reviews and validates the case.

## Rules that never change
1. AI extracts and checks, and never decides a case or calculates shares. Why: inheritance rulings carry religious and legal weight and need a human decision-maker.
2. Every extracted field shows its source text from the document. Why: the officer must be able to verify each value against the original.
3. Officers validate every case, with no auto-approval path. Why: it keeps accountability with a person.
4. Fictional data only. Never use real names, IC numbers or documents in code, fixtures, tests, logs or docs. Why: this is a training prototype, and real personal data must not enter the repo.
5. Never log a full IC number. Mask it (for example, show only the last 4 digits) in logs, errors and test output. Why: logs travel further than the database and are rarely access-controlled.
