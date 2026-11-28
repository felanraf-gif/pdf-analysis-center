"""Serializacja AnalysisReport do wspólnej struktury raportu."""

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pdf_analysis_center.analysis.engine import AnalysisReport


SCHEMA_VERSION = "1.0"
APPLICATION_NAME = "PDF Analysis Center"


def _timestamp_to_iso(value: datetime) -> str:
    """Zwraca znacznik czasu ISO 8601 w UTC."""
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


def report_to_dict(
    report: AnalysisReport,
    generated_at: datetime | None = None,
) -> dict[str, Any]:
    """Konwertuje AnalysisReport do jawnego słownika zgodnego ze schematem v1.0."""
    if generated_at is None:
        generated_at = datetime.now(timezone.utc)

    assessment = report.assessment

    return {
        "schema_version": SCHEMA_VERSION,
        "application": APPLICATION_NAME,
        "generated_at": _timestamp_to_iso(generated_at),
        "file": {
            "name": Path(report.file_path).name,
            "path": report.file_path,
            "sha256": report.sha256,
        },
        "summary": {
            "findings": report.findings,
            "observations": len(report.observations),
            "errors": report.errors,
        },
        "assessment": {
            "severity": assessment.severity,
            "confidence": assessment.confidence,
            "rationale": list(assessment.rationale),
            "evidence_ids": list(assessment.evidence_ids),
            "limitations": list(assessment.limitations),
        },
        "checks": [
            {
                "name": check.name,
                "status": check.status,
                "details": check.details,
                "return_code": check.return_code,
            }
            for check in report.checks
        ],
        "observations": [
            {
                "finding_id": item.finding_id,
                "category": item.category,
                "classification": item.classification,
                "source": item.source,
                "interpretation": item.interpretation,
                "confidence": item.confidence,
                "location": item.location,
                "evidence": item.evidence,
                "limitations": list(item.limitations),
            }
            for item in report.observations
        ],
    }
