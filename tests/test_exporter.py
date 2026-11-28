import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from pdf_analysis_center.analysis.engine import AnalysisReport, CheckResult, Finding
from pdf_analysis_center.reporting.exporter import export_html_report, export_json_report


def sample_report():
    return AnalysisReport(
        file_path="/tmp/próbka.pdf",
        sha256="a" * 64,
        checks=[CheckResult("qpdf", "OK", "Struktura poprawna", 0, ("qpdf", "--check"))],
        observations=[Finding(
            "PDF-ACTION-LAUNCH", "Launch", "suspicious", "qpdf JSON",
            "Wykryto akcję Launch.", "high", "obiekt 8 0 R", "/S /Launch",
            ["Nie potwierdzono wykonania akcji."],
        )],
    )


def test_export_json_writes_utf8_schema_and_omits_commands(tmp_path):
    destination = tmp_path / "raport.json"
    timestamp = datetime(2026, 11, 21, 12, 0, tzinfo=timezone.utc)

    result = export_json_report(sample_report(), destination, timestamp)

    data = json.loads(destination.read_text(encoding="utf-8"))
    assert result == destination
    assert data["schema_version"] == "1.0"
    assert data["file"]["name"] == "próbka.pdf"
    assert data["generated_at"] == "2026-11-21T12:00:00+00:00"
    assert "command" not in data["checks"][0]
    assert "próbka.pdf" in destination.read_text(encoding="utf-8")


def test_export_html_writes_standalone_utf8_document(tmp_path):
    destination = tmp_path / "raport.html"

    result = export_html_report(sample_report(), destination)

    html = destination.read_text(encoding="utf-8")
    assert result == destination
    assert html.startswith("<!doctype html>")
    assert "próbka.pdf" in html
    assert "<script" not in html.lower()
    assert "https://" not in html.lower()


def test_export_atomically_replaces_existing_file(tmp_path):
    destination = tmp_path / "raport.json"
    destination.write_text("stara zawartość", encoding="utf-8")

    export_json_report(sample_report(), destination)

    assert json.loads(destination.read_text(encoding="utf-8"))["schema_version"] == "1.0"
    assert list(tmp_path.glob("*.tmp")) == []
    assert list(tmp_path.glob(".*.tmp")) == []


def test_export_does_not_leave_temporary_file_when_replace_fails(tmp_path, monkeypatch):
    destination = tmp_path / "raport.json"

    def fail_replace(source, target):
        raise OSError("symulowany błąd zapisu")

    monkeypatch.setattr("pdf_analysis_center.reporting.exporter.os.replace", fail_replace)

    with pytest.raises(OSError, match="symulowany"):
        export_json_report(sample_report(), destination)

    assert not destination.exists()
    assert list(tmp_path.glob(".*.tmp")) == []


def test_export_rejects_directory_as_destination(tmp_path):
    with pytest.raises(IsADirectoryError):
        export_json_report(sample_report(), tmp_path)


def test_export_rejects_missing_parent_directory(tmp_path):
    with pytest.raises(FileNotFoundError):
        export_json_report(sample_report(), tmp_path / "missing" / "raport.json")


def test_export_rejects_empty_destination():
    with pytest.raises(ValueError, match="Nie wskazano"):
        export_json_report(sample_report(), "  ")


def test_export_preserves_source_report(tmp_path):
    report = sample_report()
    original_command = report.checks[0].command

    export_json_report(report, tmp_path / "raport.json")

    assert report.checks[0].command == original_command
