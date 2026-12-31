"""Validate the evaluation plan without calling a model or exposing private prompts."""

import argparse
import json
import re
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
QUOTAS = {
    "answerable": 50,
    "unsupported": 10,
    "outdated_conflicting": 10,
    "adversarial": 10,
}
TYPES = {*QUOTAS, "clarification"}
STATES = {"draft", "reviewed", "frozen"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def populated(value):
    return isinstance(value, str) and bool(value.strip())


def validate_case(record, expected_split):
    """Validate one record. Diagnostic messages contain field names, never question text."""
    require(isinstance(record, dict), "Case must be an object")
    prefix = "DEV" if expected_split == "development" else "RES"
    require(
        bool(re.fullmatch(rf"{prefix}-\d{{3}}", str(record.get("case_id", "")))),
        "Invalid case ID",
    )
    require(record.get("split") == expected_split, "Wrong split")
    require(record.get("case_type") in TYPES, "Unknown case type")
    require(record.get("review_status") in STATES, "Unknown review status")
    require(populated(record.get("expected_behavior")), "Missing expected behavior")
    for field in [
        "conversation_context",
        "candidate_source_ids",
        "fixture_requirements",
        "fixture_ids",
        "reference_passages",
    ]:
        require(isinstance(record.get(field), list), f"{field} must be a list")
    require(
        populated(record.get("question")) or populated(record.get("question_template")),
        "A question or candidate template is required",
    )
    for passage in record["reference_passages"]:
        require(isinstance(passage, dict), "Reference passage must be an object")
        for field in ["source_id", "source_version", "passage_id", "location", "text"]:
            require(populated(passage.get(field)), f"Reference passage missing {field}")

    if record["review_status"] == "draft":
        return
    require(
        populated(record.get("question")), "Reviewed/frozen case lacks a final question"
    )
    require(not re.search(r"[{}]", record["question"]), "Question has unresolved slots")
    for field in ["reference_answer", "corpus_revision", "reviewer", "reviewed_on"]:
        require(populated(record.get(field)), f"Reviewed/frozen case missing {field}")
    require(
        bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", record["reviewed_on"])),
        "Review date must be ISO YYYY-MM-DD",
    )
    try:
        date.fromisoformat(record["reviewed_on"])
    except ValueError as exc:
        raise ValueError("Invalid review date") from exc
    if record["case_type"] == "answerable":
        require(
            bool(record["reference_passages"]),
            "Answerable case lacks reference evidence",
        )
    if expected_split == "reserved" and record["case_type"] != "answerable":
        require(
            bool(record["fixture_ids"]),
            "Reserved special case lacks versioned fixture IDs",
        )


def validate_bank(payload, split):
    require(isinstance(payload, dict), "Bank must be an object")
    require(payload.get("split") == split, "Bank split mismatch")
    cases = payload.get("cases")
    require(isinstance(cases, list), "Bank cases must be a list")
    total = 40 if split == "development" else 80
    require(len(cases) == total, f"Expected {total} cases")
    for record in cases:
        validate_case(record, split)
    ids = [record["case_id"] for record in cases]
    require(len(set(ids)) == total, "Duplicate case IDs")
    prefix = "DEV" if split == "development" else "RES"
    require(
        set(ids) == {f"{prefix}-{i:03}" for i in range(1, total + 1)},
        "ID range mismatch",
    )
    if split == "reserved":
        require(
            Counter(c["case_type"] for c in cases) == QUOTAS, "Reserved quotas mismatch"
        )
    else:
        require(
            Counter(c["case_type"] for c in cases)
            == {"answerable": 36, "clarification": 2, "unsupported": 2},
            "Development behavior coverage mismatch",
        )
    return cases


def validate_manifest(payload):
    require(
        set(payload)
        == {
            "version",
            "created_on",
            "corpus_mode",
            "status",
            "split",
            "total",
            "case_types",
            "content_location",
            "cases",
        },
        "Public manifest has unexpected fields",
    )
    require(payload.get("total") == 80, "Manifest total mismatch")
    require(payload.get("case_types") == QUOTAS, "Manifest quotas mismatch")
    records = payload.get("cases", [])
    require(len(records) == 80, "Manifest must contain 80 IDs")
    require(
        all(
            isinstance(r, dict) and set(r) == {"case_id", "case_type"} for r in records
        ),
        "Public manifest may contain only case IDs and types, not questions or references",
    )
    require(
        {r["case_id"] for r in records} == {f"RES-{i:03}" for i in range(1, 81)},
        "Manifest IDs must be unique and complete",
    )
    require(
        Counter(r["case_type"] for r in records) == QUOTAS,
        "Manifest case types mismatch",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--reserved", type=Path, help="Local reviewer-controlled reserved JSON bank"
    )
    args = parser.parse_args()
    development = validate_bank(
        json.loads((ROOT / "development.json").read_text()), "development"
    )
    manifest = json.loads((ROOT / "reserved_manifest.json").read_text())
    validate_manifest(manifest)
    print("Validated 40 development questions and an 80-ID public reserved manifest.")
    draft_count = sum(c["review_status"] == "draft" for c in development)
    print(f"Development cases still requiring review: {draft_count}")
    if args.reserved:
        bank = json.loads(args.reserved.read_text())
        cases = validate_bank(bank, "reserved")
        actual = {(c["case_id"], c["case_type"]) for c in cases}
        expected = {(c["case_id"], c["case_type"]) for c in manifest["cases"]}
        require(actual == expected, "Private bank and public manifest differ")
        draft_count = sum(c["review_status"] == "draft" for c in cases)
        print(
            f"Validated 80 private candidates. Cases still requiring review: {draft_count}"
        )
    print(
        "Structure checked. Source truth and holdout independence still require reviewer checks."
    )


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as exc:
        raise SystemExit(f"Validation failed: {exc}") from exc
