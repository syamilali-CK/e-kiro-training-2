"""Seed fictional test users. Run: python -m app.seed

Reads passwords from SEED_*_PASSWORD variables, stores only argon2 hashes,
skips users whose email already exists, and prints emails and roles only.
"""

import os
import sys

from sqlalchemy import func, select

from app.db import SessionLocal
from app.models import User
from app.security import hash_password

# (name, email, role, password environment variable)
SEED_USERS: list[tuple[str, str, str, str]] = [
    ("Siti Aminah binti Rahman", "applicant1@example.com", "applicant", "SEED_APPLICANT_PASSWORD"),
    ("Ahmad Faizal bin Hassan", "applicant2@example.com", "applicant", "SEED_APPLICANT2_PASSWORD"),
    ("Nurul Huda binti Karim", "officer@example.com", "officer", "SEED_OFFICER_PASSWORD"),
    ("Lim Wei Jian", "admin@example.com", "administrator", "SEED_ADMIN_PASSWORD"),
]


def seed() -> list[tuple[str, str, bool]]:
    """Insert missing users. Returns (email, role, created) per seed user."""
    missing = [var for *_, var in SEED_USERS if not os.environ.get(var)]
    if missing:
        raise SystemExit("ERROR: Missing required environment variable(s): " + ", ".join(missing))

    results: list[tuple[str, str, bool]] = []
    with SessionLocal() as db:
        for name, email, role, var in SEED_USERS:
            exists = db.scalar(select(User.id).where(func.lower(User.email) == email))
            if exists is not None:
                results.append((email, role, False))
                continue
            db.add(
                User(
                    email=email,
                    name=name,
                    role=role,
                    password_hash=hash_password(os.environ[var]),
                )
            )
            results.append((email, role, True))
        db.commit()
    return results


def main() -> None:
    for email, role, created in seed():
        print(f"{'created' if created else 'exists '}  {email}  {role}")


if __name__ == "__main__":
    main()
    sys.exit(0)
