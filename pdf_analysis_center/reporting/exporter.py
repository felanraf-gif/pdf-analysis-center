"""Eksport raportów JSON i HTML z atomowym zapisem UTF-8."""

import json
import os
import tempfile
from datetime import datetime
from pathlib import Path

from pdf_analysis_center.analysis.engine import AnalysisReport
from .html_report import render_html_report
from .serializers import report_to_dict


def _atomic_write(destination: str | Path, content: str) -> Path:
    """Zapisuje tekst przez plik tymczasowy w katalogu docelowym."""
    target = Path(destination).expanduser()
    if not str(destination).strip():
        raise ValueError("Nie wskazano pliku docelowego.")
    if target.exists() and target.is_dir():
        raise IsADirectoryError(f"Ścieżka wskazuje katalog: {target}")
    parent = target.parent
    if not parent.is_dir():
        raise FileNotFoundError(f"Katalog docelowy nie istnieje: {parent}")

    temporary_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="",
            dir=parent,
            prefix=f".{target.name}.",
            suffix=".tmp",
            delete=False,
        ) as stream:
            temporary_path = stream.name
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_path, target)
        temporary_path = None
        return target
    finally:
        if temporary_path is not None:
            try:
                os.unlink(temporary_path)
            except FileNotFoundError:
                pass


def export_json_report(
    report: AnalysisReport,
    destination: str | Path,
    generated_at: datetime | None = None,
) -> Path:
    """Serializuje AnalysisReport do JSON i zapisuje go atomowo."""
    data = report_to_dict(report, generated_at=generated_at)
    content = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    return _atomic_write(destination, content)


def export_html_report(
    report: AnalysisReport,
    destination: str | Path,
    generated_at: datetime | None = None,
) -> Path:
    """Renderuje samodzielny HTML i zapisuje go atomowo."""
    data = report_to_dict(report, generated_at=generated_at)
    return _atomic_write(destination, render_html_report(data) + "\n")
