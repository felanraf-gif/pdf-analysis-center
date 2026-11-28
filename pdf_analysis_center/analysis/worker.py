from PySide6.QtCore import QObject, Signal, Slot
from pdf_analysis_center.analysis.engine import analyze_pdf

class AnalysisWorker(QObject):
    progress = Signal(str)
    finished = Signal(object)
    failed = Signal(str)

    def __init__(self, path: str):
        super().__init__()
        self.path = path

    @Slot()
    def run(self):
        try:
            report = analyze_pdf(self.path, self.progress.emit)
        except Exception as exc:
            self.failed.emit(str(exc))
        else:
            self.finished.emit(report)
