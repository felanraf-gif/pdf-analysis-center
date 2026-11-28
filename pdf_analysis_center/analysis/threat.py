from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable


@dataclass(frozen=True)
class ThreatAssessment:
    """Ocena statyczna; severity nie jest werdyktem malware."""
    severity: str
    confidence: str
    rationale: tuple[str, ...]
    evidence_ids: tuple[str, ...]
    limitations: tuple[str, ...]


_HIGH_IDS = {
    "PDF-OPENACTION-JAVASCRIPT",
    "PDF-ACTION-JAVASCRIPT",
    "PDF-ACTION-LAUNCH",
}

def assess_threat(checks: Iterable[object], observations: Iterable[object]) -> ThreatAssessment:
    """Koreluje jawne ustalenia bez sumowania powtórzeń ani automatycznej eskalacji."""
    checks = list(checks)
    observations = list(observations)
    evidence_ids: list[str] = []
    rationale: list[str] = []
    severity_rank = {"informational": 0, "low": 1, "medium": 2, "high": 3, "critical": 4}
    severity = "informational"

    for check in checks:
        if getattr(check, "name", "") == "ClamAV" and getattr(check, "status", "") == "FOUND":
            severity = "high"
            evidence_ids.append("CHECK-CLAMAV-FOUND")
            rationale.append("ClamAV zgłosił detekcję; wymaga ona niezależnej weryfikacji.")

    for item in observations:
        if getattr(item, "classification", "") != "suspicious":
            continue
        fid = getattr(item, "finding_id", "UNKNOWN")
        evidence_ids.append(fid)
        if fid in _HIGH_IDS:
            candidate = "high"
            rationale.append(f"Wykryto strukturalną akcję {fid}; nie dowodzi to jej wykonania.")
        elif fid.startswith("PDF-JAVASCRIPT-NAME-ENTRY-"):
            candidate = "medium"
            rationale.append("Drzewo nazw zawiera wpis JavaScript; treść strumienia nie była analizowana.")
        else:
            candidate = "low"
            rationale.append(f"Wykryto wskaźnik wymagający kontekstu: {fid}.")
        if severity_rank[candidate] > severity_rank[severity]:
            severity = candidate

    # Repeated IDs are one evidence family, not independent corroboration.
    evidence_ids = list(dict.fromkeys(evidence_ids))
    required_checks = {"PDFiD", "qpdf", "qpdf JSON", "qpdf AcroForm", "pdfinfo", "ClamAV"}
    checks_by_name: dict[str, list[object]] = {}
    for check in checks:
        checks_by_name.setdefault(getattr(check, "name", ""), []).append(check)
    missing = sorted(required_checks - checks_by_name.keys())
    duplicated = sorted(name for name in required_checks if len(checks_by_name.get(name, [])) > 1)
    failed = sorted(
        name for name in required_checks & checks_by_name.keys()
        if len(checks_by_name[name]) == 1
        and getattr(checks_by_name[name][0], "status", "") not in (
            {"OK", "INFO"} if name == "PDFiD" else ({"OK", "FOUND"} if name == "ClamAV" else {"OK"})
        )
    )
    incomplete = bool(missing or duplicated or failed)
    if incomplete:
        confidence = "low"
        rationale.append("Zakres analizy jest niepełny; wysoka pewność wymaga dokładnie jednego poprawnego wyniku każdej z sześciu kontroli.")
        if missing:
            rationale.append("Brakujące kontrole: " + ", ".join(missing) + ".")
        if duplicated:
            rationale.append("Powtórzone kontrole: " + ", ".join(duplicated) + ".")
        if failed:
            rationale.append("Kontrole z błędem, ostrzeżeniem lub pominięte: " + ", ".join(failed) + ".")
    elif evidence_ids:
        confidence = "high"
        rationale.append("Pewność dotyczy wykrycia wskazanych struktur, nie złośliwej intencji ani wykonania.")
    else:
        confidence = "medium"
        rationale.append("Nie znaleziono wskaźników w sprawdzonym zakresie; ograniczenia statycznej analizy pozostają.")

    limitations = (
        "Nie wykonywano JavaScript ani innych akcji PDF.",
        "Strumienie nie są dekodowane; treść i zachowanie payloadów pozostają poza zakresem.",
        "Wynik nie jest werdyktem malware ani potwierdzeniem bezpieczeństwa dokumentu.",
    )
    if incomplete:
        limitations += ("Co najmniej jedna kontrola jest niekompletna; braków nie interpretuj jako wyniku negatywnego.",)
    return ThreatAssessment(severity, confidence, tuple(rationale), tuple(evidence_ids), limitations)
