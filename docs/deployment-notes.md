# Deployment notes

Changes that deployment needs (environment variables, migrations, dependencies, ports, Docker, seed data, manual steps). Append only.

## Unreleased

- 2026-12-08 pdf-image-extraction: backend/requirements.txt adds pypdf>=6,<7 and Pillow>=11,<13. Run `docker compose build backend` before `docker compose up -d`. No new env vars, migrations or ports.
- 2026-12-08 pdf-image-extraction: new sample files sample-data/trn-0003-death-certificate-scan.pdf and trn-0004-ic-copy-photo.png (plus expected JSON). Regenerate with docker compose run --rm --no-deps -v ./sample-data:/out backend python -m app.tools.generate_trn_samples /out. For live checks set EXTRACTION_PROVIDER=bedrock and suggested BEDROCK_TIMEOUT_SECONDS=60 in .env.
