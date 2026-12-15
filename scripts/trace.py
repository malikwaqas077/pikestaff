#!/usr/bin/env python3
"""Scan tests for requirement IDs and write docs/traceability.md.

Run from the repository root:

    python3 scripts/trace.py
    python3 scripts/trace.py --junit docs/test-report/backend-junit.xml

A test is linked when its name contains an ID such as PRC-08, a pair such as
CFG-02/04, or a range such as WF-01..03. Pass or fail comes from a pytest
JUnit file when one is given. Tests with no JUnit row are listed as "named".
"""

from __future__ import annotations

import argparse
import re
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQS = ROOT / "docs" / "requirements.md"
OUT = ROOT / "docs" / "traceability.md"

# Pytest names use test_PRC_08 (no word boundary before the prefix).
# Playwright titles use PRC-08. The character after the number must not be another digit.
ID_RE = re.compile(r"(CFG|PRC|RUL|QTE|OVR|HIS|ADM|WF|IMP|INT|AI|NFR|APR|ENQ|CHT|REQ|CAP|DSC|ACT|FIX)[-_](\d{2})(?!\d)")
RANGE_RE = re.compile(r"\b(CFG|PRC|RUL|QTE|OVR|HIS|ADM|WF|IMP|INT|AI|NFR|APR|ENQ|CHT|REQ|CAP|DSC|ACT|FIX)-(\d{2})\.\.(\d{2})\b")
PAIR_RE = re.compile(r"\b(CFG|PRC|RUL|QTE|OVR|HIS|ADM|WF|IMP|INT|AI|NFR|APR|ENQ|CHT|REQ|CAP|DSC|ACT|FIX)-(\d{2})/(\d{2})\b")
DEF_RE = re.compile(r"^def (test_\w+)", re.M)
PLAY_RE = re.compile(r"test\(\s*(?:`([^`]*)`|'([^']*)'|\"([^\"]*)\")")
# Tests written on 12 December carry descriptive names, so they are linked here.
LINKS = {
    "APR-01": ["test_normal_quote_issues_directly", "test_override_beyond_threshold_is_flagged_and_cannot_be_issued", "test_low_margin_is_flagged",
               "test_self_approval_is_blocked", "test_editing_an_approved_quote_voids_the_approval", "test_threshold_change_goes_through_approval_and_changes_the_outcome"],
    "ENQ-01": ["test_enquiries", "test_offline_call"],
    "CHT-01": ["test_chat", "test_offline_chat_every_question_has_buttons_or_an_input", "test_chat_works_without_a_model",
               "test_chat_reply_with_money_or_new_numbers_falls_back_to_script"],
    "REQ-01": ["test_new_requests_counter", "test_chat_request_stops_being_new_once_the_quote_moves_on"],
    "CAP-01": ["test_capture", "test_capture_without_ai_rejects_free_text", "test_speech_capture"],
    "DSC-01": ["test_draft_is_validated_and_tried_on_saved_quotes", "test_unknown_option_and_missing_rate_are_reported_not_guessed",
               "test_correction_keeps_the_id_and_sends_the_feedback", "test_garbage_ai_output_is_rejected"],
    "ACT-01": ["test_actuals"],
    "FIX-01": ["test_fixes", "test_cheapest"],
}
ROW_RE = re.compile(r"^\| ([A-Z]{2,3}-\d{2}) \|")


def ids_in(text: str) -> set[str]:
    found: set[str] = set()
    for prefix, start, end in RANGE_RE.findall(text):
        lo, hi = int(start), int(end)
        if lo <= hi <= lo + 20:
            for n in range(lo, hi + 1):
                found.add(f"{prefix}-{n:02d}")
    for prefix, a, b in PAIR_RE.findall(text):
        found.add(f"{prefix}-{a}")
        found.add(f"{prefix}-{b}")
    for prefix, n in ID_RE.findall(text):
        found.add(f"{prefix}-{n}")
    return found


def requirement_rows(text: str) -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    for line in text.splitlines():
        match = ROW_RE.match(line)
        if not match:
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 2:
            continue
        rows.append((cells[0], cells[1]))
    return rows


def collect_tests() -> list[tuple[str, str, set[str]]]:
    """Return (location, name, ids) for every scanned test."""
    found: list[tuple[str, str, set[str]]] = []
    for path in sorted((ROOT / "backend" / "tests").rglob("test_*.py")):
        text = path.read_text(encoding="utf-8")
        rel = path.relative_to(ROOT).as_posix()
        for name in DEF_RE.findall(text):
            # The decorator line is not enough; take the function and the
            # following signature only. The name itself carries the IDs.
            linked = {rid for rid, names in LINKS.items() if name in names}
            found.append((rel, name, ids_in(name) | linked))
    for path in sorted((ROOT / "frontend").rglob("*.spec.ts")):
        text = path.read_text(encoding="utf-8")
        rel = path.relative_to(ROOT).as_posix()
        for groups in PLAY_RE.findall(text):
            title = next(g for g in groups if g)
            found.append((rel, title, ids_in(title)))
    for path in sorted((ROOT / "frontend" / "src").rglob("*.test.ts*")):
        text = path.read_text(encoding="utf-8")
        rel = path.relative_to(ROOT).as_posix()
        for groups in PLAY_RE.findall(text):
            title = next(g for g in groups if g)
            found.append((rel, title, ids_in(title)))
        # describe('condition text (ADM-04)')
        for title in re.findall(r"describe\(\s*'([^']+)'", text):
            ids = ids_in(title)
            if ids:
                found.append((rel, title, ids))
    return found


def junit_status(path: Path) -> dict[str, str]:
    """Map a pytest function name to pass or fail."""
    tree = ET.parse(path)
    status: dict[str, str] = {}
    for case in tree.iter("testcase"):
        name = case.get("name") or ""
        failed = case.find("failure") is not None or case.find("error") is not None
        skipped = case.find("skipped") is not None
        if skipped:
            state = "skipped"
        elif failed:
            state = "fail"
        else:
            state = "pass"
        # A parametrized test reports as name[param]. Fold those into the function.
        base = name.split("[", 1)[0]
        previous = status.get(base)
        if previous == "fail" or state == "fail":
            status[base] = "fail"
        elif previous == "skipped" and state == "pass":
            status[base] = "pass"
        elif previous is None:
            status[base] = state
    return status


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--junit", type=Path, help="pytest JUnit XML for pass or fail")
    args = parser.parse_args()
    if args.junit is not None:
        args.junit = args.junit.expanduser().resolve()
    rows = requirement_rows(REQS.read_text(encoding="utf-8"))
    tests = collect_tests()
    ran = junit_status(args.junit) if args.junit else {}

    by_id: dict[str, list[tuple[str, str, str]]] = {rid: [] for rid, _ in rows}
    for location, name, ids in tests:
        for rid in ids:
            if rid not in by_id:
                by_id.setdefault(rid, [])
            state = ran.get(name, "named" if not ran else "not in this run")
            # Playwright titles are not pytest names.
            if name not in ran and not name.startswith("test_"):
                state = "named"
            by_id[rid].append((location, name, state))

    lines = [
        "# Traceability",
        "",
        "University of Suffolk × Pike Textiles KTP (ref 4856). Generated by `scripts/trace.py` from `docs/requirements.md` and the test names.",
        "",
        "A row is **pass** when every linked pytest in the JUnit file passed. **named** means a test mentions the ID but this run did not execute it (front-end tests, or pytest was not given `--junit`). **none** means no test name mentions the ID.",
        "",
    ]
    if args.junit:
        try:
            shown = args.junit.relative_to(ROOT).as_posix()
        except ValueError:
            shown = str(args.junit)
        lines.append(f"Pytest results: `{shown}`.")
        lines.append("")

    lines += [
        "| ID | Requirement | Tests | Result |",
        "|---|---|---|---|",
    ]
    missing_must = []
    for rid, title in rows:
        linked = by_id.get(rid, [])
        if not linked:
            result = "none"
            cell = ""
            # Must rows are the ones whose requirement line sits in a four-column table.
            # We only flag them when the requirements file marks the priority Must.
            missing_must.append(rid)
        else:
            bits = []
            states = set()
            for location, name, state in linked:
                states.add(state)
                short = name if len(name) < 80 else name[:77] + "..."
                bits.append(f"`{short}` ({location}, {state})")
            if "fail" in states:
                result = "fail"
            elif states <= {"pass"}:
                result = "pass"
            elif "pass" in states and states <= {"pass", "named"}:
                result = "pass + named"
            else:
                result = ", ".join(sorted(states))
            cell = "<br>".join(bits)
        lines.append(f"| {rid} | {title} | {cell} | {result} |")

    lines += [
        "",
        f"{sum(1 for rid, _ in rows if by_id.get(rid))} of {len(rows)} requirements are named in at least one test.",
        "",
    ]
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {OUT} ({len(rows)} requirements)")


if __name__ == "__main__":
    main()
