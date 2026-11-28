"""Generowanie samodzielnych raportów HTML na podstawie danych raportu."""

from html import escape
from typing import Any


def _text(value: Any) -> str:
    """Escapuje każdą wartość dynamiczną przed umieszczeniem jej w HTML."""
    if value is None:
        return "—"
    return escape(str(value), quote=True)


def _list_items(values: list[Any] | tuple[Any, ...] | None) -> str:
    if not values:
        return '<li class="muted">Brak danych</li>'
    return "".join(f"<li>{_text(value)}</li>" for value in values)


def render_html_report(report_data: dict[str, Any]) -> str:
    """Renderuje kompletny raport HTML5 z danych serializatora; nie analizuje PDF."""
    file_data = report_data.get("file") or {}
    summary = report_data.get("summary") or {}
    assessment = report_data.get("assessment") or {}
    checks = report_data.get("checks") or []
    observations = report_data.get("observations") or []

    check_rows = []
    for check in checks:
        check_rows.append(
            "<tr>"
            f"<td>{_text(check.get('name'))}</td>"
            f"<td><span class='status'>{_text(check.get('status'))}</span></td>"
            f"<td>{_text(check.get('details'))}</td>"
            f"<td>{_text(check.get('return_code'))}</td>"
            "</tr>"
        )
    if not check_rows:
        check_rows.append("<tr><td colspan='4' class='muted'>Brak wyników kontroli</td></tr>")

    observation_sections = []
    for item in observations:
        observation_sections.append(
            "<article class='finding'>"
            f"<h3>{_text(item.get('finding_id'))} — {_text(item.get('category'))}</h3>"
            "<dl>"
            f"<dt>Klasyfikacja</dt><dd>{_text(item.get('classification'))}</dd>"
            f"<dt>Źródło</dt><dd>{_text(item.get('source'))}</dd>"
            f"<dt>Interpretacja</dt><dd>{_text(item.get('interpretation'))}</dd>"
            f"<dt>Pewność</dt><dd>{_text(item.get('confidence'))}</dd>"
            f"<dt>Lokalizacja</dt><dd>{_text(item.get('location'))}</dd>"
            f"<dt>Dowód</dt><dd><code>{_text(item.get('evidence'))}</code></dd>"
            "</dl>"
            "<h4>Ograniczenia ustalenia</h4>"
            f"<ul>{_list_items(item.get('limitations'))}</ul>"
            "</article>"
        )
    if not observation_sections:
        observation_sections.append("<p class='muted'>Nie zarejestrowano ustaleń strukturalnych.</p>")

    return f"""<!doctype html>
<html lang="pl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Raport analizy PDF — {_text(file_data.get('name'))}</title>
<style>
:root {{ color-scheme: light; font-family: system-ui, -apple-system, "Segoe UI", sans-serif; }}
body {{ margin: 0; background: #f3f5f8; color: #182230; line-height: 1.55; }}
main {{ max-width: 1000px; margin: 32px auto; padding: 0 20px 40px; }}
header, section {{ background: #fff; border: 1px solid #dce2ea; border-radius: 12px; padding: 22px; margin-bottom: 18px; }}
h1 {{ margin-top: 0; }} h2 {{ margin-top: 0; font-size: 1.25rem; }}
h3 {{ margin-bottom: 8px; }} h4 {{ margin-bottom: 4px; }}
dl {{ display: grid; grid-template-columns: minmax(130px, 190px) 1fr; gap: 6px 14px; }}
dt {{ font-weight: 650; }} dd {{ margin: 0; overflow-wrap: anywhere; }}
code, .path {{ overflow-wrap: anywhere; }}
table {{ width: 100%; border-collapse: collapse; overflow-wrap: anywhere; }}
th, td {{ border-bottom: 1px solid #e3e7ed; padding: 10px; text-align: left; vertical-align: top; }}
th {{ background: #f7f8fa; }}
.status {{ font-weight: 650; }}
.finding {{ border-top: 1px solid #e3e7ed; padding: 14px 0; }}
.finding:first-of-type {{ border-top: 0; }}
.muted {{ color: #596579; }}
.notice {{ border-left: 4px solid #64748b; padding: 10px 14px; background: #f7f8fa; }}
@media (max-width: 650px) {{ main {{ margin: 12px auto; padding: 0 10px 24px; }} header, section {{ padding: 16px; }} dl {{ grid-template-columns: 1fr; gap: 2px; }} dd {{ margin-bottom: 8px; }} table {{ font-size: .9rem; }} }}
</style>
</head>
<body>
<main>
<header>
<h1>{_text(report_data.get("application") or "PDF Analysis Center")}</h1>
<p>Raport statycznej analizy bezpieczeństwa dokumentu PDF</p>
<p class="muted">Schemat {_text(report_data.get('schema_version'))} · Wygenerowano: {_text(report_data.get('generated_at'))}</p>
</header>

<section>
<h2>Informacje o pliku</h2>
<dl>
<dt>Nazwa</dt><dd>{_text(file_data.get('name'))}</dd>
<dt>Pełna ścieżka</dt><dd class="path">{_text(file_data.get('path'))}</dd>
<dt>SHA-256</dt><dd><code>{_text(file_data.get('sha256'))}</code></dd>
</dl>
</section>

<section>
<h2>Podsumowanie</h2>
<dl>
<dt>Ustalenia</dt><dd>{_text(summary.get('findings'))}</dd>
<dt>Obserwacje</dt><dd>{_text(summary.get('observations'))}</dd>
<dt>Błędy kontroli</dt><dd>{_text(summary.get('errors'))}</dd>
</dl>
</section>

<section>
<h2>Ocena wskaźników</h2>
<dl>
<dt>Poziom</dt><dd>{_text(assessment.get('severity'))}</dd>
<dt>Pewność</dt><dd>{_text(assessment.get('confidence'))}</dd>
</dl>
<h3>Uzasadnienie</h3><ul>{_list_items(assessment.get('rationale'))}</ul>
<h3>Identyfikatory dowodów</h3><ul>{_list_items(assessment.get('evidence_ids'))}</ul>
</section>

<section>
<h2>Wyniki kontroli</h2>
<table>
<thead><tr><th>Kontrola</th><th>Status</th><th>Szczegóły</th><th>Kod</th></tr></thead>
<tbody>{''.join(check_rows)}</tbody>
</table>
</section>

<section>
<h2>Ustalenia strukturalne</h2>
{''.join(observation_sections)}
</section>

<section>
<h2>Ograniczenia i zastrzeżenia</h2>
<ul>{_list_items(assessment.get('limitations'))}</ul>
<div class="notice">
<strong>Ważne:</strong> brak wykrytych wskaźników nie potwierdza bezpieczeństwa dokumentu.
Raport przedstawia wyniki statycznej analizy i nie jest werdyktem malware.
JavaScript ani inne aktywne akcje PDF nie były wykonywane.
</div>
</section>
</main>
</body>
</html>
"""
