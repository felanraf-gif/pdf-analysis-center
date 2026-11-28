from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import QApplication

from pdf_analysis_center.analysis.engine import AnalysisReport, CheckResult, Finding
from pdf_analysis_center.gui.main_window import MainWindow


@pytest.fixture(scope="session")
def app():
    instance = QApplication.instance() or QApplication([])
    yield instance


def test_main_window_initial_state(app):
    window = MainWindow()
    assert window.windowTitle() == "PDF Analysis Center"
    assert window.selected_pdf is None
    assert not window.analyze_button.isEnabled()
    assert set(window.tool_status_labels) == {"PDFiD", "qpdf", "pdfinfo", "ClamAV"}
    window.close()


def test_select_pdf_updates_metadata(app, tmp_path: Path):
    pdf = tmp_path / "sample.pdf"
    pdf.write_bytes(b"%PDF-1.4\n")
    window = MainWindow()

    window.set_selected_pdf(pdf)

    assert window.selected_pdf == pdf.resolve()
    assert "sample.pdf" in window.file_name_label.text()
    assert str(pdf.resolve()) in window.file_path_label.text()
    assert "9 bajtów" in window.file_size_label.text()
    window.close()


def test_report_displays_structural_observations(app):
    window = MainWindow()
    finding = Finding(
        "PDF-OPENACTION-VIEW", "OpenAction", "informational", "qpdf JSON",
        "OpenAction wskazuje widok strony.", "high", "obiekt 1 0 R",
        "/OpenAction 3 0 R, /Fit", ["Nie oceniono zachowania czytnika."],
    )
    report = AnalysisReport(
        file_path="sample.pdf", sha256="abc123",
        checks=[CheckResult("qpdf JSON", "OK", "JSON OK")],
        observations=[finding],
    )

    window.show_report(report)

    rendered = window.results_view.toPlainText()
    assert "USTALENIA STRUKTURALNE" in rendered
    assert "PDF-OPENACTION-VIEW" in rendered
    assert "obiekt 1 0 R" in rendered
    assert "/OpenAction 3 0 R, /Fit" in rendered
    window.close()


def test_report_labels_assessment_as_indicators_not_malware_verdict(app):
    window = MainWindow()
    report = AnalysisReport(
        file_path="sample.pdf", sha256="abc123",
        checks=[CheckResult("qpdf JSON", "OK", "JSON OK")], observations=[],
    )
    window.show_report(report)
    rendered = window.results_view.toPlainText()
    assert "OCENA WSKAŹNIKÓW (NIE WERDYKT MALWARE)" in rendered
    assert "Pewność dotyczy kompletności" in rendered
    assert "Brakujące kontrole" in rendered
    assert "sześciu kontroli" in rendered
    assert "qpdf JSON i qpdf AcroForm są niezależne" in rendered
    window.close()


def test_export_buttons_are_disabled_until_valid_report(app):
    window = MainWindow()
    assert not window.export_json_button.isEnabled()
    assert not window.export_html_button.isEnabled()

    report = AnalysisReport("sample.pdf", "abc123", [CheckResult("qpdf", "OK", "OK")])
    window.show_report(report)

    assert window.export_json_button.isEnabled()
    assert window.export_html_button.isEnabled()
    assert window.current_report is report
    window.show_error("błąd")

    assert not window.export_json_button.isEnabled()
    assert not window.export_html_button.isEnabled()
    assert window.current_report is None
    window.close()


def test_export_json_uses_dialog_and_writes_report(app, tmp_path, monkeypatch):
    import json
    from pdf_analysis_center.gui import main_window

    window = MainWindow()
    report = AnalysisReport("sample.pdf", "abc123", [CheckResult("qpdf", "OK", "OK")])
    window.show_report(report)
    destination = tmp_path / "gui-report.json"
    monkeypatch.setattr(
        main_window.QFileDialog, "getSaveFileName",
        lambda *args, **kwargs: (str(destination), "Raport JSON (*.json)"),
    )

    window.export_json()

    assert json.loads(destination.read_text(encoding="utf-8"))["file"]["name"] == "sample.pdf"
    assert "zapisano" in window.status_label.text()
    window.close()


def test_gui_exports_json_and_html_from_the_same_report(app, tmp_path, monkeypatch):
    import json
    from pdf_analysis_center.gui import main_window

    report = AnalysisReport(
        "sample.pdf", "a" * 64,
        checks=[CheckResult("qpdf", "ERROR", "Kod wyjścia 2: błąd testowy", 2)],
        observations=[Finding(
            "PDF-OPENACTION-VIEW", "OpenAction", "informational", "qpdf JSON",
            "Ustawienie widoku strony.", "high", "obiekt 1 0 R", "/Fit", [],
        )],
    )
    window = MainWindow()
    window.show_report(report)
    destinations = {
        "JSON": tmp_path / "gui-report.json",
        "HTML": tmp_path / "gui-report.html",
    }

    def choose_destination(_parent, title, *_args):
        format_name = "JSON" if "JSON" in title else "HTML"
        return str(destinations[format_name]), ""

    monkeypatch.setattr(main_window.QFileDialog, "getSaveFileName", choose_destination)
    window.export_json()
    window.export_html()

    json_report = json.loads(destinations["JSON"].read_text(encoding="utf-8"))
    html_report = destinations["HTML"].read_text(encoding="utf-8")

    assert json_report["file"]["name"] == "sample.pdf"
    assert json_report["file"]["sha256"] == report.sha256
    assert json_report["checks"][0]["status"] == "ERROR"
    assert json_report["observations"][0]["finding_id"] == "PDF-OPENACTION-VIEW"
    for value in (
        json_report["file"]["name"],
        json_report["file"]["sha256"],
        json_report["assessment"]["severity"],
        json_report["assessment"]["confidence"],
        json_report["checks"][0]["name"],
        json_report["checks"][0]["status"],
        json_report["checks"][0]["details"],
        json_report["observations"][0]["finding_id"],
        json_report["observations"][0]["interpretation"],
    ):
        assert value in html_report
    window.close()


def test_export_dialog_cancellation_does_not_write_file(app, tmp_path, monkeypatch):
    from pdf_analysis_center.gui import main_window

    window = MainWindow()
    window.show_report(AnalysisReport("sample.pdf", "abc123", []))
    monkeypatch.setattr(main_window.QFileDialog, "getSaveFileName", lambda *args, **kwargs: ("", ""))

    window.export_html()

    assert window.current_report is not None
    assert "zapisano" not in window.status_label.text()
    window.close()
