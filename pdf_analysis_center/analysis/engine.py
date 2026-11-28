from __future__ import annotations

import hashlib
import json
import os
import re
import selectors
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .structure import analyze_qpdf_json
from .threat import ThreatAssessment, assess_threat

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PDFID = PROJECT_ROOT / "tools" / "pdfid.py"
MAX_FILE_SIZE = 100 * 1024 * 1024
TIMEOUT_SECONDS = 30
PDFID_KEYS = (
    "/JS", "/JavaScript", "/AA", "/OpenAction", "/Launch",
    "/EmbeddedFile", "/RichMedia", "/XFA", "/ObjStm",
)


@dataclass
class CheckResult:
    """Wynik pojedynczej kontroli technicznej."""
    name: str
    status: str
    details: str
    return_code: int | None = None
    command: tuple[str, ...] = ()


@dataclass
class Finding:
    """Ujednolicony model ustalenia; dowód i lokalizacja nie mogą być domyślane."""
    finding_id: str
    category: str
    classification: str
    source: str
    interpretation: str
    confidence: str
    location: str | None = None
    evidence: str | None = None
    limitations: list[str] = field(default_factory=list)


@dataclass
class AnalysisReport:
    file_path: str
    sha256: str
    checks: list[CheckResult]
    observations: list[Finding] = field(default_factory=list)

    @property
    def assessment(self) -> ThreatAssessment:
        return assess_threat(self.checks, self.observations)

    @property
    def findings(self) -> int:
        return sum(item.status == "FOUND" for item in self.checks) + sum(item.classification == "suspicious" for item in self.observations)

    @property
    def errors(self) -> int:
        return sum(item.status == "ERROR" for item in self.checks)


def _run(
    name: str, args: list[str], timeout: int = TIMEOUT_SECONDS,
    max_output_bytes: int | None = None,
) -> CheckResult:
    command = tuple(str(arg) for arg in args)
    if max_output_bytes is None:
        try:
            completed = subprocess.run(
                args, capture_output=True, text=True, timeout=timeout,
                check=False, shell=False,
            )
        except subprocess.TimeoutExpired:
            return CheckResult(name, "ERROR", f"Przekroczono limit czasu ({timeout} s).", command=command)
        except OSError as exc:
            return CheckResult(name, "ERROR", f"Nie można uruchomić narzędzia: {exc}", command=command)
        stdout, stderr, return_code = completed.stdout or "", completed.stderr or "", completed.returncode
    else:
        process = None
        selector = None
        try:
            process = subprocess.Popen(
                args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                shell=False, close_fds=True,
            )
            assert process.stdout is not None and process.stderr is not None
            selector = selectors.DefaultSelector()
            selector.register(process.stdout, selectors.EVENT_READ, "stdout")
            selector.register(process.stderr, selectors.EVENT_READ, "stderr")
            chunks = {"stdout": bytearray(), "stderr": bytearray()}
            total = 0
            deadline = time.monotonic() + timeout
            while selector.get_map():
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return CheckResult(name, "ERROR", f"Przekroczono limit czasu ({timeout} s).", command=command)
                for key, _ in selector.select(min(remaining, 0.25)):
                    data = os.read(key.fileobj.fileno(), 65536)
                    if not data:
                        selector.unregister(key.fileobj)
                        continue
                    total += len(data)
                    if total > max_output_bytes:
                        return CheckResult(
                            name, "ERROR",
                            f"Wynik narzędzia przekroczył limit {max_output_bytes} bajtów; przerwano odczyt.",
                            command=command,
                        )
                    chunks[key.data].extend(data)
            return_code = process.wait(timeout=max(0.1, deadline - time.monotonic()))
            stdout = chunks["stdout"].decode("utf-8", errors="replace")
            stderr = chunks["stderr"].decode("utf-8", errors="replace")
        except subprocess.TimeoutExpired:
            return CheckResult(name, "ERROR", f"Przekroczono limit czasu ({timeout} s).", command=command)
        except OSError as exc:
            return CheckResult(name, "ERROR", f"Nie można uruchomić narzędzia: {exc}", command=command)
        finally:
            if process is not None:
                if process.poll() is None:
                    process.kill()
                    process.wait()
                for pipe in (process.stdout, process.stderr):
                    if pipe is not None and not pipe.closed:
                        pipe.close()
            if selector is not None:
                selector.close()

    output = (stdout + stderr).strip() or "(brak komunikatu)"
    if return_code == 3:
        status, details = "WARNING", f"Narzędzie zgłosiło ostrzeżenia: {output}"
    elif return_code != 0:
        status, details = "ERROR", f"Kod wyjścia {return_code}: {output}"
    else:
        status, details = "OK", output
    return CheckResult(name, status, details, return_code, command)


def _clamav_result(raw: CheckResult) -> CheckResult:
    """ClamAV: 0=brak detekcji, 1=detekcja, 2=błąd skanowania."""
    if raw.return_code is None:
        return raw
    if raw.return_code == 0:
        return CheckResult(raw.name, "OK", raw.details, raw.return_code, raw.command)
    if raw.return_code == 1:
        return CheckResult(raw.name, "FOUND", raw.details, raw.return_code, raw.command)
    if raw.return_code == 2:
        return CheckResult(raw.name, "ERROR", raw.details, raw.return_code, raw.command)
    return CheckResult(raw.name, "ERROR", f"Nieoczekiwany kod wyjścia ClamAV {raw.return_code}: {raw.details}", raw.return_code, raw.command)


def _pdfid_result(output: str) -> CheckResult:
    counts = {}
    for key in PDFID_KEYS:
        match = re.search(rf"^\s*{re.escape(key)}\s+(\d+)\s*$", output, re.MULTILINE)
        if match and int(match.group(1)):
            counts[key] = int(match.group(1))
    summary = ", ".join(f"{key}={value}" for key, value in counts.items()) or "Brak niezerowych liczników kontrolowanych nazw."
    status = "INFO" if counts else "OK"
    return CheckResult("PDFiD", status, f"{summary}\nUwaga: PDFiD zlicza wystąpienia nazw; nie potwierdza wykonania kodu ani złośliwości. Sprawdź kontekst obiektów.")


def analyze_pdf(path: str | Path, progress: Callable[[str], None] | None = None) -> AnalysisReport:
    pdf = Path(path).expanduser().resolve(strict=True)
    if not pdf.is_file() or pdf.suffix.lower() != ".pdf":
        raise ValueError("Wskazany obiekt nie jest plikiem PDF.")
    size = pdf.stat().st_size
    if size <= 0:
        raise ValueError("Plik jest pusty.")
    if size > MAX_FILE_SIZE:
        raise ValueError(f"Plik przekracza limit {MAX_FILE_SIZE // (1024 * 1024)} MB.")

    def update(message: str) -> None:
        if progress:
            progress(message)

    update("Obliczanie SHA-256…")
    digest = hashlib.sha256()
    with pdf.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)

    checks: list[CheckResult] = []
    observations: list[Finding] = []
    update("Analiza identyfikatorów PDFiD…")
    if PDFID.is_file():
        raw = _run("PDFiD", [sys.executable, str(PDFID), str(pdf)])
        checks.append(_pdfid_result(raw.details) if raw.status == "OK" else raw)
    else:
        checks.append(CheckResult("PDFiD", "SKIPPED", "Nie znaleziono skryptu PDFiD."))

    update("Kontrola struktury qpdf…")
    qpdf = shutil.which("qpdf")
    if qpdf:
        checks.append(_run("qpdf", [qpdf, "--check", str(pdf)]))
        update("Analiza obiektów qpdf JSON…")
        raw_json = _run(
            "qpdf JSON",
            [qpdf, "--json", "--json-key=qpdf", "--json-stream-data=none", str(pdf)],
            max_output_bytes=16 * 1024 * 1024,
        )
        if raw_json.status == "OK":
            try:
                observations.extend(analyze_qpdf_json(raw_json.details))
                checks.append(CheckResult("qpdf JSON", "OK", "Tabela obiektów JSON została poprawnie przeanalizowana.", raw_json.return_code, raw_json.command))
            except (ValueError, TypeError, json.JSONDecodeError) as exc:
                checks.append(CheckResult("qpdf JSON", "ERROR", f"Nie można przeanalizować struktury JSON: {exc}", raw_json.return_code, raw_json.command))
        else:
            checks.append(raw_json)

        update("Kontrola metadanych formularzy qpdf AcroForm…")
        raw_acroform = _run(
            "qpdf AcroForm",
            [qpdf, "--json", "--json-key=acroform", "--json-stream-data=none", str(pdf)],
            max_output_bytes=4 * 1024 * 1024,
        )
        if raw_acroform.status == "OK":
            try:
                acroform_document = json.loads(raw_acroform.details)
                acroform = acroform_document.get("acroform") if isinstance(acroform_document, dict) else None
                if (
                    not isinstance(acroform, dict)
                    or not isinstance(acroform.get("fields"), list)
                    or not isinstance(acroform.get("hasacroform"), bool)
                    or not isinstance(acroform.get("needappearances"), bool)
                ):
                    raise ValueError("Nieprawidłowy schemat sekcji acroform.")
                checks.append(CheckResult(
                    "qpdf AcroForm", "OK",
                    f"Metadane formularzy odczytane; hasacroform={str(acroform['hasacroform']).lower()}, pól={len(acroform['fields'])}.",
                    raw_acroform.return_code, raw_acroform.command,
                ))
            except (ValueError, TypeError, json.JSONDecodeError) as exc:
                checks.append(CheckResult(
                    "qpdf AcroForm", "ERROR",
                    f"Nie można zweryfikować sekcji AcroForm JSON: {exc}",
                    raw_acroform.return_code, raw_acroform.command,
                ))
        else:
            checks.append(raw_acroform)
    else:
        checks.extend([
            CheckResult("qpdf", "SKIPPED", "Nie znaleziono qpdf."),
            CheckResult("qpdf JSON", "SKIPPED", "Nie znaleziono qpdf."),
            CheckResult("qpdf AcroForm", "SKIPPED", "Nie znaleziono qpdf."),
        ])

    update("Odczyt metadanych pdfinfo…")
    pdfinfo = shutil.which("pdfinfo")
    checks.append(_run("pdfinfo", [pdfinfo, str(pdf)]) if pdfinfo else CheckResult("pdfinfo", "SKIPPED", "Nie znaleziono pdfinfo."))

    update("Skan antywirusowy ClamAV…")
    clam = shutil.which("clamscan")
    if clam:
        checks.append(_clamav_result(_run("ClamAV", [clam, "--no-summary", str(pdf)], timeout=120)))
    else:
        checks.append(CheckResult("ClamAV", "SKIPPED", "Nie znaleziono clamscan."))

    return AnalysisReport(str(pdf), digest.hexdigest(), checks, observations)
