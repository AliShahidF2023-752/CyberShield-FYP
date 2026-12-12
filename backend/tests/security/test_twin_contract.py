"""Contract test: the Twin single-write-path rule (direction update Part 1.2a).

"One EvidenceService is the only way anything writes to the Twin. No module
computes or edits a score itself (enforced by a contract test that greps/imports
for direct writes)."

This test scans the application source for any direct construction of
TwinEvidence / TwinSnapshot rows OUTSIDE app/services/evidence.py and
app/services/twin.py. If found, it fails — forcing every writer to go through
EvidenceService (or the twin scoring service for snapshots).
"""

from __future__ import annotations

from pathlib import Path

# Modules allowed to reference Twin row construction: the EvidenceService, the
# twin scoring service, and the model definition file itself.
ALLOWED_WRITERS = {
    "app/services/evidence.py",
    "app/services/twin.py",
    "app/models/twin.py",
}

APP_DIR = Path(__file__).resolve().parents[2] / "app"


def _python_sources() -> list[Path]:
    return [p for p in APP_DIR.rglob("*.py") if "__pycache__" not in str(p)]


def test_only_evidence_service_writes_twin_evidence() -> None:
    """No module constructs TwinEvidence rows except EvidenceService."""
    offenders: list[str] = []
    for path in _python_sources():
        rel = str(path.relative_to(APP_DIR.parent))
        if rel in ALLOWED_WRITERS:
            continue
        text = path.read_text(encoding="utf-8")
        # Direct construction of a TwinEvidence row.
        if "TwinEvidence(" in text:
            offenders.append(rel)
    assert not offenders, (
        "TwinEvidence must only be written through EvidenceService "
        f"(app/services/evidence.py). Direct writers found: {offenders}"
    )


def test_only_twin_service_writes_twin_snapshots() -> None:
    """No module constructs TwinSnapshot rows except the twin scoring service."""
    offenders: list[str] = []
    for path in _python_sources():
        rel = str(path.relative_to(APP_DIR.parent))
        if rel in ALLOWED_WRITERS:
            continue
        text = path.read_text(encoding="utf-8")
        if "TwinSnapshot(" in text:
            offenders.append(rel)
    assert not offenders, (
        "TwinSnapshot must only be written through the twin scoring service "
        f"(app/services/twin.py). Direct writers found: {offenders}"
    )


def test_no_module_computes_twin_dimension_scores_outside_twin_service() -> None:
    """Twin dimension scoring lives in one place.

    The sanctioned entry points are twin_service.compute_twin and
    record_snapshot. The LEGACY risk engine (app/risk/) keeps its own formula
    (Part 4.3: "Keep the old engine running and tested") and is excluded. We
    check that no NON-legacy module reimplements the Twin half-life decay.
    """
    offenders: list[str] = []
    for path in _python_sources():
        rel = str(path.relative_to(APP_DIR.parent))
        if rel == "app/services/twin.py" or rel.startswith("app/risk/"):
            continue
        text = path.read_text(encoding="utf-8")
        if "HALF_LIFE_DAYS" in text and "0.5 ** " in text:
            offenders.append(rel)
    assert not offenders, (
        "The Twin half-life scoring formula belongs in app/services/twin.py only. "
        f"Found in: {offenders}"
    )
