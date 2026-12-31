"""Check evidence-readiness rules and prevent prompt content entering the public manifest."""

import copy
import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "evaluation_validator", ROOT / "validate.py"
)
validator = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(validator)


class EvaluationValidationTests(unittest.TestCase):
    def setUp(self):
        self.bank = json.loads((ROOT / "development.json").read_text())
        self.manifest = json.loads((ROOT / "reserved_manifest.json").read_text())

    def test_public_development_and_manifest(self):
        validator.validate_bank(self.bank, "development")
        validator.validate_manifest(self.manifest)

    def test_reserved_content_cannot_be_added_to_manifest(self):
        self.manifest["cases"][0]["question"] = "A synthetic reserved prompt"
        with self.assertRaisesRegex(ValueError, "only case IDs and types"):
            validator.validate_manifest(self.manifest)

    def test_duplicate_development_id_is_rejected(self):
        self.bank["cases"][1]["case_id"] = self.bank["cases"][0]["case_id"]
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            validator.validate_bank(self.bank, "development")

    def test_reviewed_answerable_case_requires_verified_passages(self):
        case = self.bank["cases"][0]
        case.update(
            review_status="reviewed",
            reference_answer="Synthetic test answer",
            corpus_revision="test-corpus-v1",
            reviewer="Test reviewer",
            reviewed_on="2027-01-01",
        )
        with self.assertRaisesRegex(ValueError, "reference evidence"):
            validator.validate_case(case, "development")
        case["reference_passages"] = [
            {
                "source_id": "TEST-ONLY",
                "source_version": "1",
                "passage_id": "TEST-P1",
                "location": "page 1",
                "text": "Synthetic test evidence",
            }
        ]
        validator.validate_case(case, "development")

    def test_unresolved_question_slots_fail_after_review(self):
        case = copy.deepcopy(self.bank["cases"][0])
        case.update(review_status="reviewed", question="Who leads {project}?")
        with self.assertRaisesRegex(ValueError, "unresolved slots"):
            validator.validate_case(case, "development")

    def test_reserved_special_case_needs_fixture_identity(self):
        case = copy.deepcopy(self.bank["cases"][0])
        case.update(
            case_id="RES-051",
            split="reserved",
            case_type="unsupported",
            review_status="reviewed",
            reference_answer="Synthetic fallback reference",
            corpus_revision="test-corpus-v1",
            reviewer="Test reviewer",
            reviewed_on="2027-01-01",
        )
        with self.assertRaisesRegex(ValueError, "fixture IDs"):
            validator.validate_case(case, "reserved")


if __name__ == "__main__":
    unittest.main()
