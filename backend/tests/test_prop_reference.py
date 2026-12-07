"""Property-based test: reference numbers are well formed, unique and gapless."""
import re
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from unittest import mock

from hypothesis import given, settings, strategies as st
from sqlalchemy import text

from app.config import get_settings
from app.schemas import CaseIn, HeirIn
from app.services import case_service

REF_RE = re.compile(r"^EF-(\d{4})-(\d{4})$")

# Instants chosen to include year boundaries in APP_TIMEZONE (UTC+8): the 16:00 UTC instant
# on 31 Dec is already 1 Jan locally.
INSTANTS = [
    datetime(2024, 6, 15, 4, 0, tzinfo=timezone.utc),
    datetime(2024, 12, 31, 15, 59, tzinfo=timezone.utc),
    datetime(2024, 12, 31, 16, 0, tzinfo=timezone.utc),
    datetime(2025, 6, 15, 4, 0, tzinfo=timezone.utc),
    datetime(2025, 12, 31, 16, 0, tzinfo=timezone.utc),
    datetime(2026, 3, 1, 0, 0, tzinfo=timezone.utc),
]

# (instant index, submit fails midway after the number is allocated)
operations = st.lists(
    st.tuples(st.integers(0, len(INSTANTS) - 1), st.booleans()), min_size=1, max_size=12
)


def _payload() -> CaseIn:
    return CaseIn(
        submit=True,
        deceased_name="Ahmad bin Ali",
        deceased_ic="800101-01-1234",
        date_of_death="2020-01-01",
        state_of_residence="Selangor",
        applicant_relationship="son",
        heirs=[HeirIn(name="Aminah", relationship="daughter")],
    )


_real_next_reference = case_service.next_reference


def _next_reference_maybe_failing(db, year):
    value = _real_next_reference(db, year)  # number allocated inside the transaction
    if db.info.get("fail"):
        raise RuntimeError("simulated failure after next_reference")
    return value


# Feature: login-and-registration, Property 10: Reference numbers are well formed, unique and gapless
# **Validates: Requirements 10.1, 10.2, 10.4, 10.8**
@settings(max_examples=100, deadline=None)
@given(ops=operations, workers=st.sampled_from([1, 4, 8]))
def test_reference_numbers_well_formed_unique_and_gapless(
    session_factory, make_user, ops, workers
):
    with session_factory() as s:
        s.execute(text("TRUNCATE cases, case_sequences RESTART IDENTITY CASCADE"))
        s.commit()
    user = make_user("applicant")
    tz = ZoneInfo(get_settings().APP_TIMEZONE)

    def run(op):
        instant_idx, fail = op
        now = INSTANTS[instant_idx]
        with session_factory() as s:
            s.info["fail"] = fail
            try:
                case = case_service.save(s, user, None, _payload(), now)
            except RuntimeError:
                return (now.astimezone(tz).year, None, True)
            return (now.astimezone(tz).year, case.reference_number, False)

    with mock.patch.object(case_service, "next_reference", _next_reference_maybe_failing):
        with ThreadPoolExecutor(max_workers=workers) as pool:
            results = list(pool.map(run, ops))

    by_year: dict[int, list[int]] = defaultdict(list)
    refs: list[str] = []
    for (_idx, fail), (year, ref, failed) in zip(ops, results):
        assert failed == fail
        if failed:
            continue
        match = REF_RE.match(ref)
        assert match, ref  # EF-YYYY-NNNN
        assert int(match.group(1)) == year
        refs.append(ref)
        by_year[year].append(int(match.group(2)))

    assert len(refs) == len(set(refs))  # unique
    for year, numbers in by_year.items():
        # gapless and restarting at 0001 each year, regardless of failed submissions
        assert sorted(numbers) == list(range(1, len(numbers) + 1)), (year, numbers)

    # Persisted state agrees: failed submits left no case and no consumed number.
    with session_factory() as s:
        stored = [r[0] for r in s.execute(text("SELECT reference_number FROM cases"))]
        sequences = dict(s.execute(text("SELECT year, last_value FROM case_sequences")).all())
    assert sorted(stored) == sorted(refs)
    assert sequences == {y: len(n) for y, n in by_year.items()}
