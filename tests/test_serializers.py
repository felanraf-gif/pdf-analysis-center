from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json

from pdf_analysis_center.analysis.engine import AnalysisReport, CheckResult, Finding
from pdf_analysis_center.reporting.serializers import report_to_dict


def complete_checks():
    return [
        CheckResult("PDFiD", "INFO", "Licznik /JavaScript=1", 0, ("python", "pdfid.py")),
        CheckResult("qpdf", "OK", "Struktura poprawna", 0, ("qpdf", "--check")),
        CheckResult("qpdf JSON", "OK", "JSON przeanalizowany", 0, ("qpdf", "--json")),
        CheckResult("qpdf AcroForm", "OK", "Metadane formularzy odczytane", 0, ("qpdf", "--json-key=acroform")),
        CheckResult("pdfinfo", "OK", "Metadane odczytane", 0, ("pdfinfo",)),
        CheckResult("ClamAV", "OK", "Brak detekcji", 0, ("clamscan",)),
    ]


def sample_report():
    finding = Finding(
        finding_id="PDF-ACTION-LAUNCH",
        category="Launch",
        classification="suspicious",
        source="qpdf JSON",
        interpretation="Wykryto akcję Launch.",
        confidence="high",
        location="obiekt 8 0 R",
        evidence="/S /Launch",
        limitations=["Nie potwierdzono wykonania akcji."],
    )
    return AnalysisReport(
        file_path="/home/user/dokumenty/próbka.pdf",
        sha256="a" * 64,
        checks=complete_checks(),
        observations=[finding],
    )


def test_report_to_dict_has_complete_schema_and_file_metadata():
    result = report_to_dict(sample_report(), datetime(2026, 11, 21, 12, 0, tzinfo=timezone.utc))

    assert set(result) == {
        "schema_version", "application", "generated_at", "file",
        "summary", "assessment", "checks", "observations",
    }
    assert result["schema_version"] == "1.0"
    assert result["application"] == "PDF Analysis Center"
    assert result["generated_at"] == "2026-11-21T12:00:00+00:00"
    assert result["file"] == {
        "name": "próbka.pdf",
        "path": "/home/user/dokumenty/próbka.pdf",
        "sha256": "a" * 64,
    }


def test_summary_uses_analysis_report_properties_and_observation_count():
    result = report_to_dict(sample_report())
    assert result["summary"] == {"findings": 1, "observations": 1, "errors": 0}


def test_assessment_preserves_all_fields_as_lists():
    result = report_to_dict(sample_report())
    assessment = result["assessment"]

    assert assessment["severity"] == "high"
    assert assessment["confidence"] == "high"
    assert assessment["evidence_ids"] == ["PDF-ACTION-LAUNCH"]
    assert assessment["rationale"]
    assert assessment["limitations"]
    assert isinstance(assessment["rationale"], list)
    assert isinstance(assessment["evidence_ids"], list)
    assert isinstance(assessment["limitations"], list)


def test_checks_keep_public_fields_and_never_export_commands():
    result = report_to_dict(sample_report())

    assert result["checks"][0] == {
        "name": "PDFiD",
        "status": "INFO",
        "details": "Licznik /JavaScript=1",
        "return_code": 0,
    }
    assert all(set(item) == {"name", "status", "details", "return_code"} for item in result["checks"])
    assert "command" not in json.dumps(result)


def test_observations_preserve_every_finding_field():
    result = report_to_dict(sample_report())

    assert result["observations"] == [{
        "finding_id": "PDF-ACTION-LAUNCH",
        "category": "Launch",
        "classification": "suspicious",
        "source": "qpdf JSON",
        "interpretation": "Wykryto akcję Launch.",
        "confidence": "high",
        "location": "obiekt 8 0 R",
        "evidence": "/S /Launch",
        "limitations": ["Nie potwierdzono wykonania akcji."],
    }]


def test_optional_values_remain_none_and_empty_collections_remain_lists():
    report = AnalysisReport(
        file_path="empty.pdf",
        sha256="0" * 64,
        checks=[CheckResult("qpdf", "ERROR", "Błąd", None)],
        observations=[Finding("F-1", "Test", "informational", "test", "Opis", "low")],
    )
    result = report_to_dict(report)

    assert result["checks"][0]["return_code"] is None
    assert result["observations"][0]["location"] is None
    assert result["observations"][0]["evidence"] is None
    assert result["observations"][0]["limitations"] == []
    assert isinstance(result["assessment"]["rationale"], list)
    assert isinstance(result["assessment"]["evidence_ids"], list)
    assert isinstance(result["assessment"]["limitations"], list)


def test_naive_datetime_is_interpreted_as_utc():
    result = report_to_dict(sample_report(), datetime(2026, 11, 21, 12, 30))
    assert result["generated_at"] == "2026-11-21T12:30:00+00:00"


def test_aware_datetime_is_converted_to_utc():
    local_time = datetime(2026, 11, 21, 13, 0, tzinfo=timezone(timedelta(hours=1)))
    result = report_to_dict(sample_report(), local_time)
    assert result["generated_at"] == "2026-11-21T12:00:00+00:00"


def test_default_timestamp_is_timezone_aware_utc():
    result = report_to_dict(sample_report())
    parsed = datetime.fromisoformat(result["generated_at"])
    assert parsed.tzinfo is not None
    assert parsed.utcoffset() == timedelta(0)


def test_polish_characters_and_json_encoding_are_preserved():
    report = sample_report()
    result = report_to_dict(report)
    encoded = json.dumps(result, ensure_ascii=False)

    assert "próbka.pdf" in encoded
    assert "Wykryto akcję Launch." in encoded
    assert json.loads(encoded) == result


def test_serialization_does_not_mutate_source_report():
    report = sample_report()
    before = deepcopy(report)

    report_to_dict(report, datetime(2026, 11, 21, tzinfo=timezone.utc))

    assert report == before
    assert report.checks[0].command == ("python", "pdfid.py")
    assert report.observations[0].limitations == ["Nie potwierdzono wykonania akcji."]


def test_same_input_and_timestamp_produce_same_dictionary():
    report = sample_report()
    timestamp = datetime(2026, 11, 21, 12, 0, tzinfo=timezone.utc)

    assert report_to_dict(report, timestamp) == report_to_dict(report, timestamp)
