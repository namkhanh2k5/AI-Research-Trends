"""The independent audit's twelve findings remain individually traceable."""

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
# The English LaTeX report replaced these on 2026-12-19; they remain in the Git history.
RETIRED = {"deliverables/report/FINAL_ACADEMIC_REPORT.md", "deliverables/generate.py"}


def test_all_baseline_issues_have_valid_status_and_evidence_paths():
    tracker = json.loads((ROOT / "reports/history/process/p4_1_audit_issues.json").read_text())
    assert [issue["id"] for issue in tracker["issues"]] == [f"AUD-{number:02d}" for number in range(1, 13)]
    for issue in tracker["issues"]:
        assert issue["status"] in tracker["status_terms"]
        assert issue["root_cause"] and issue["fix"] and issue["verification"]
        assert all(path in RETIRED or (ROOT / path).exists() for path in issue["files"])
    report = (ROOT / "reports/history/process/p4_remediation_report.md").read_text()
    assert all(issue["id"] in report for issue in tracker["issues"])
