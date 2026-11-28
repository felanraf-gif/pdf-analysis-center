"""Główne okno PDF Analysis Center — nowoczesny pulpit analizy statycznej."""

from pathlib import Path
import shutil

from PySide6.QtCore import Qt, QThread
from PySide6.QtWidgets import (
    QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QMainWindow,
    QMessageBox, QProgressBar, QPushButton, QTextEdit, QVBoxLayout, QWidget,
)
from pdf_analysis_center.analysis.engine import AnalysisReport
from pdf_analysis_center.analysis.worker import AnalysisWorker
from pdf_analysis_center.reporting.exporter import export_html_report, export_json_report


APP_STYLE = """
QMainWindow, QWidget#appRoot { background: #0b1220; color: #e5edf7; }
QWidget { font-family: "Inter", "Noto Sans", sans-serif; font-size: 10pt; }
QFrame#topBar { background: #101b2d; border: 1px solid #22334a; border-radius: 14px; }
QFrame#panel, QFrame#metricCard { background: #111e31; border: 1px solid #24364e; border-radius: 13px; }
QFrame#heroPanel { background: #14253a; border: 1px solid #2a4560; border-radius: 14px; }
QLabel#brand { font-size: 19pt; font-weight: 750; color: #f4f8ff; }
QLabel#eyebrow { color: #8da4bd; font-size: 8pt; font-weight: 700; letter-spacing: 1px; }
QLabel#muted { color: #91a4ba; }
QLabel#fileName { color: #f2f7ff; font-size: 13pt; font-weight: 650; }
QLabel#metricValue { color: #f4f8ff; font-size: 21pt; font-weight: 750; }
QLabel#metricTitle { color: #91a4ba; font-size: 8pt; font-weight: 700; }
QLabel#assessmentValue { color: #5ee0c0; font-size: 18pt; font-weight: 750; }
QLabel#toolAvailable { color: #5ee0a0; background: #12372f; border: 1px solid #1c5948; border-radius: 8px; padding: 7px 10px; font-weight: 600; }
QLabel#toolMissing { color: #f4c36d; background: #3b2d18; border: 1px solid #69502a; border-radius: 8px; padding: 7px 10px; font-weight: 600; }
QLabel#status { color: #a9bbcf; }
QPushButton { background: #1b2b40; color: #dce8f5; border: 1px solid #30445e; border-radius: 9px; padding: 10px 15px; font-weight: 650; }
QPushButton:hover { background: #263c56; border-color: #4a6889; }
QPushButton:pressed { background: #17263a; }
QPushButton:disabled { background: #182538; color: #607187; border-color: #243247; }
QPushButton#primaryButton { background: #16a085; color: #061b19; border: 1px solid #39c6a6; font-weight: 750; }
QPushButton#primaryButton:hover { background: #25b99a; }
QPushButton#secondaryButton { background: #17283d; border-color: #3a536f; }
QTextEdit { background: #0c1728; color: #dce7f4; border: 1px solid #293d56; border-radius: 10px; padding: 12px; selection-background-color: #147e76; }
QProgressBar { background: #0a1524; border: 1px solid #2a4059; border-radius: 4px; height: 6px; }
QProgressBar::chunk { background: #27c3a2; border-radius: 4px; }
"""


class MainWindow(QMainWindow):
    """Główne okno PDF Analysis Center."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("PDF Analysis Center")
        self.resize(1180, 820)
        self.setMinimumSize(900, 680)
        self.selected_pdf: Path | None = None
        self.analysis_thread: QThread | None = None
        self.analysis_worker: AnalysisWorker | None = None
        self.current_report: AnalysisReport | None = None

        central = QWidget(self)
        central.setObjectName("appRoot")
        root = QVBoxLayout(central)
        root.setContentsMargins(26, 22, 26, 22)
        root.setSpacing(16)

        header = QFrame()
        header.setObjectName("topBar")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(20, 15, 20, 15)
        brand_col = QVBoxLayout()
        brand = QLabel("PDF Analysis Center")
        brand.setObjectName("brand")
        tagline = QLabel("LABORATORIUM BEZPIECZEŃSTWA DOKUMENTÓW")
        tagline.setObjectName("eyebrow")
        brand_col.addWidget(brand)
        brand_col.addWidget(tagline)
        header_layout.addLayout(brand_col)
        header_layout.addStretch(1)
        self.header_state = QLabel("●  GOTOWY DO ANALIZY")
        self.header_state.setObjectName("toolAvailable")
        header_layout.addWidget(self.header_state)
        root.addWidget(header)

        intro = QHBoxLayout()
        intro_col = QVBoxLayout()
        intro_title = QLabel("Analiza statyczna PDF")
        intro_title.setStyleSheet("font-size: 17pt; font-weight: 700; color: #f2f7ff;")
        intro_desc = QLabel("Sprawdzaj strukturę, identyfikuj podejrzane konstrukcje i eksportuj wyniki — lokalnie.")
        intro_desc.setObjectName("muted")
        intro_col.addWidget(intro_title)
        intro_col.addWidget(intro_desc)
        intro.addLayout(intro_col)
        intro.addStretch(1)
        root.addLayout(intro)

        hero = QFrame()
        hero.setObjectName("heroPanel")
        hero_layout = QHBoxLayout(hero)
        hero_layout.setContentsMargins(20, 18, 20, 18)
        file_col = QVBoxLayout()
        eyebrow = QLabel("AKTUALNIE WYBRANY DOKUMENT")
        eyebrow.setObjectName("eyebrow")
        self.file_name_label = QLabel("Nie wybrano dokumentu")
        self.file_name_label.setObjectName("fileName")
        self.file_name_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.file_path_label = QLabel("Wskaż plik PDF, aby rozpocząć.")
        self.file_path_label.setObjectName("muted")
        self.file_path_label.setWordWrap(True)
        self.file_path_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.file_size_label = QLabel("Rozmiar: —")
        self.file_size_label.setObjectName("muted")
        file_col.addWidget(eyebrow)
        file_col.addWidget(self.file_name_label)
        file_col.addWidget(self.file_path_label)
        file_col.addWidget(self.file_size_label)
        hero_layout.addLayout(file_col, 1)
        self.choose_button = QPushButton("＋  Wybierz plik PDF")
        self.choose_button.setMinimumHeight(44)
        self.choose_button.clicked.connect(self.choose_pdf)
        hero_layout.addWidget(self.choose_button)
        root.addWidget(hero)

        tools_panel = QFrame()
        tools_panel.setObjectName("panel")
        tools_layout = QVBoxLayout(tools_panel)
        tools_layout.setContentsMargins(16, 12, 16, 14)
        tools_heading = QLabel("NARZĘDZIA ANALITYCZNE")
        tools_heading.setObjectName("eyebrow")
        tools_layout.addWidget(tools_heading)
        tools_grid = QGridLayout()
        tools_grid.setHorizontalSpacing(10)
        tools_grid.setVerticalSpacing(8)
        self.tool_status_labels: dict[str, QLabel] = {}
        tools = [
            ("PDFiD", Path(__file__).resolve().parents[2] / "tools" / "pdfid.py"),
            ("qpdf", "qpdf"), ("pdfinfo", "pdfinfo"), ("ClamAV", "clamscan"),
        ]
        for index, (name, executable) in enumerate(tools):
            available = executable.is_file() if isinstance(executable, Path) else shutil.which(executable) is not None
            label = QLabel(f"●  {name}  ·  {'Dostępne' if available else 'Nie znaleziono'}")
            label.setObjectName("toolAvailable" if available else "toolMissing")
            self.tool_status_labels[name] = label
            tools_grid.addWidget(label, index // 4, index % 4)
        tools_layout.addLayout(tools_grid)
        root.addWidget(tools_panel)

        metrics = QHBoxLayout()
        metrics.setSpacing(10)
        self.metric_findings = self._metric_card("USTALENIA", "—")
        self.metric_observations = self._metric_card("OBSERWACJE", "—")
        self.metric_errors = self._metric_card("BŁĘDY KONTROLI", "—")
        self.metric_assessment = self._metric_card("OCENA WSKAŹNIKÓW", "OCZEKUJE")
        for card in (self.metric_findings, self.metric_observations, self.metric_errors, self.metric_assessment):
            metrics.addWidget(card, 1)
        root.addLayout(metrics)

        results_panel = QFrame()
        results_panel.setObjectName("panel")
        results_layout = QVBoxLayout(results_panel)
        results_layout.setContentsMargins(16, 12, 16, 14)
        results_header = QHBoxLayout()
        results_title = QLabel("WYNIKI I DOWODY")
        results_title.setObjectName("eyebrow")
        results_header.addWidget(results_title)
        results_header.addStretch(1)
        self.assessment_hint = QLabel("Wybierz dokument i uruchom analizę.")
        self.assessment_hint.setObjectName("muted")
        results_header.addWidget(self.assessment_hint)
        results_layout.addLayout(results_header)
        self.results_view = QTextEdit()
        self.results_view.setReadOnly(True)
        self.results_view.setPlaceholderText("Wyniki kontroli, ocena wskaźników i ustalenia strukturalne pojawią się tutaj.")
        results_layout.addWidget(self.results_view, 1)
        root.addWidget(results_panel, 1)

        footer = QHBoxLayout()
        self.status_label = QLabel("Gotowy — oczekiwanie na wybór dokumentu.")
        self.status_label.setObjectName("status")
        footer.addWidget(self.status_label, 1)
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 0)
        self.progress_bar.setFixedWidth(110)
        self.progress_bar.hide()
        footer.addWidget(self.progress_bar)
        self.analyze_button = QPushButton("▶  Analizuj PDF")
        self.analyze_button.setObjectName("primaryButton")
        self.analyze_button.setMinimumHeight(42)
        self.analyze_button.setEnabled(False)
        self.analyze_button.setToolTip("Najpierw wybierz dokument PDF.")
        self.analyze_button.clicked.connect(self.start_analysis)
        footer.addWidget(self.analyze_button)
        self.export_json_button = QPushButton("Eksportuj JSON")
        self.export_json_button.setObjectName("secondaryButton")
        self.export_json_button.setEnabled(False)
        self.export_json_button.clicked.connect(self.export_json)
        footer.addWidget(self.export_json_button)
        self.export_html_button = QPushButton("Eksportuj HTML")
        self.export_html_button.setObjectName("secondaryButton")
        self.export_html_button.setEnabled(False)
        self.export_html_button.clicked.connect(self.export_html)
        footer.addWidget(self.export_html_button)
        root.addLayout(footer)

        self.setCentralWidget(central)
        self.setStyleSheet(APP_STYLE)

    @staticmethod
    def _metric_card(title: str, value: str) -> QFrame:
        card = QFrame()
        card.setObjectName("metricCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 11, 14, 12)
        title_label = QLabel(title)
        title_label.setObjectName("metricTitle")
        value_label = QLabel(value)
        value_label.setObjectName("metricValue")
        layout.addWidget(title_label)
        layout.addWidget(value_label)
        card.value_label = value_label
        return card

    def _set_busy(self, busy: bool) -> None:
        self.progress_bar.setVisible(busy)
        self.header_state.setText("●  ANALIZA W TOKU" if busy else "●  GOTOWY DO ANALIZY")
        self.header_state.setObjectName("toolMissing" if busy else "toolAvailable")
        self.header_state.style().unpolish(self.header_state)
        self.header_state.style().polish(self.header_state)

    def choose_pdf(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Wybierz dokument PDF", str(Path.home()), "Dokumenty PDF (*.pdf)")
        if path:
            self.set_selected_pdf(Path(path))

    def set_selected_pdf(self, path: Path) -> None:
        if not path.is_file() or path.suffix.lower() != ".pdf":
            QMessageBox.warning(self, "Nieprawidłowy plik", "Wybierz istniejący plik PDF.")
            return
        self.selected_pdf = path.resolve()
        size = self.selected_pdf.stat().st_size
        self.file_name_label.setText(self.selected_pdf.name)
        self.file_path_label.setText(str(self.selected_pdf))
        self.file_size_label.setText(f"Rozmiar: {size:,} bajtów".replace(",", " "))
        self.status_label.setText("Dokument wybrany. Można rozpocząć analizę.")
        self.analyze_button.setEnabled(True)
        self.current_report = None
        self.export_json_button.setEnabled(False)
        self.export_html_button.setEnabled(False)
        self.results_view.clear()
        self.assessment_hint.setText("Oczekuje na analizę")
        self.metric_findings.value_label.setText("—")
        self.metric_observations.value_label.setText("—")
        self.metric_errors.value_label.setText("—")
        self.metric_assessment.value_label.setText("OCZEKUJE")

    def start_analysis(self) -> None:
        if self.selected_pdf is None:
            return
        self.analyze_button.setEnabled(False)
        self.choose_button.setEnabled(False)
        self.current_report = None
        self.export_json_button.setEnabled(False)
        self.export_html_button.setEnabled(False)
        self.results_view.setPlainText("Analiza statyczna w toku…\n\nDokument nie jest wykonywany ani wysyłany poza komputer.")
        self._set_busy(True)
        self.analysis_thread = QThread(self)
        self.analysis_worker = AnalysisWorker(str(self.selected_pdf))
        self.analysis_worker.moveToThread(self.analysis_thread)
        self.analysis_thread.started.connect(self.analysis_worker.run)
        self.analysis_worker.progress.connect(self.status_label.setText)
        self.analysis_worker.finished.connect(self.show_report)
        self.analysis_worker.failed.connect(self.show_error)
        self.analysis_worker.finished.connect(self.analysis_thread.quit)
        self.analysis_worker.failed.connect(self.analysis_thread.quit)
        self.analysis_thread.finished.connect(self.analysis_worker.deleteLater)
        self.analysis_thread.finished.connect(self.analysis_thread.deleteLater)
        self.analysis_thread.finished.connect(self.analysis_finished)
        self.analysis_thread.start()

    def show_report(self, report: AnalysisReport) -> None:
        if not isinstance(report, AnalysisReport):
            self.show_error("Otrzymano nieprawidłowy obiekt raportu.")
            return
        self.current_report = report
        self.export_json_button.setEnabled(True)
        self.export_html_button.setEnabled(True)
        self.metric_findings.value_label.setText(str(report.findings))
        self.metric_observations.value_label.setText(str(len(report.observations)))
        self.metric_errors.value_label.setText(str(report.errors))
        self.metric_assessment.value_label.setText(report.assessment.severity.upper())
        self.assessment_hint.setText(f"Pewność oceny: {report.assessment.confidence}")
        lines = [
            f"PLIK: {report.file_path}",
            f"SHA-256: {report.sha256}",
            "",
            "OCENA WSKAŹNIKÓW (NIE WERDYKT MALWARE): "
            f"{report.assessment.severity.upper()}  |  PEWNOŚĆ OCENY: {report.assessment.confidence.upper()}",
            "Pewność dotyczy kompletności i interpretacji sprawdzonych struktur, nie bezpieczeństwa dokumentu.",
            *[f"• {reason}" for reason in report.assessment.rationale],
            "Dowody: " + (", ".join(report.assessment.evidence_ids) or "brak wskaźników"),
            "",
            "OGRANICZENIA OCENY",
            *[f"• {limitation}" for limitation in report.assessment.limitations],
            "UWAGA: brak wykrycia nie oznacza, że dokument jest bezpieczny.",
            "Wyniki narzędzi są sygnałami do dalszej weryfikacji, nie certyfikatem bezpieczeństwa.",
            "",
            "KONTROLE",
            "Wymagane kontrole qpdf JSON i qpdf AcroForm są niezależne; błąd jednej nie unieważnia poprawnej ekstrakcji drugiej.",
        ]
        for item in report.checks:
            lines.extend([f"[{item.status}] {item.name}", item.details, ""])
        if report.observations:
            lines.extend(["USTALENIA STRUKTURALNE", ""])
            for item in report.observations:
                lines.extend([
                    f"[{item.classification.upper()}] {item.finding_id} — {item.category}",
                    f"Lokalizacja: {item.location or 'nieustalona'}",
                    f"Interpretacja: {item.interpretation}",
                    f"Pewność: {item.confidence}",
                    f"Dowód: {item.evidence or 'brak'}",
                    "Ograniczenia: " + "; ".join(item.limitations),
                    "",
                ])
        self.results_view.setPlainText("\n".join(lines))
        self.status_label.setText("Analiza zakończona.")
        self._set_busy(False)

    def show_error(self, message: str) -> None:
        self.current_report = None
        self.export_json_button.setEnabled(False)
        self.export_html_button.setEnabled(False)
        self.results_view.setPlainText(f"BŁĄD ANALIZY\n{message}")
        self.status_label.setText("Analiza nie została zakończona.")
        self._set_busy(False)

    def _export_report(self, format_name: str) -> None:
        if self.current_report is None:
            return
        is_json = format_name == "JSON"
        extension = "json" if is_json else "html"
        default_name = f"sample_report.{extension}"
        file_filter = "Raport JSON (*.json)" if is_json else "Raport HTML (*.html)"
        destination, _ = QFileDialog.getSaveFileName(
            self, f"Eksportuj raport {format_name}", str(Path.home() / default_name), file_filter
        )
        if not destination:
            return
        try:
            exporter = export_json_report if is_json else export_html_report
            exporter(self.current_report, destination)
        except (OSError, ValueError, TypeError) as exc:
            QMessageBox.critical(
                self, "Błąd eksportu",
                f"Nie udało się zapisać raportu {format_name}:\n{exc}",
            )
            self.status_label.setText("Eksport raportu nie powiódł się.")
            return
        self.status_label.setText(f"Raport {format_name} zapisano: {destination}")

    def export_json(self) -> None:
        self._export_report("JSON")

    def export_html(self) -> None:
        self._export_report("HTML")

    def analysis_finished(self) -> None:
        self.analyze_button.setEnabled(self.selected_pdf is not None)
        self.choose_button.setEnabled(True)
        self.analysis_thread = None
        self.analysis_worker = None
        self._set_busy(False)
