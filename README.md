# PDF Analysis Center

Lokalna aplikacja desktopowa w Pythonie do statycznej analizy bezpieczeństwa dokumentów PDF. Projekt powstał jako narzędzie laboratoryjne i portfolio pokazujące pracę z analizą plików, integracją narzędzi systemowych, GUI, raportowaniem oraz testami.

![PDF Analysis Center](Bezpieczna%20analiza%20PDF.png)

## Funkcje

- obliczanie SHA-256 i identyfikacja pliku;
- integracja z PDFiD, qpdf, pdfinfo i ClamAV;
- statyczna analiza struktur i akcji PDF;
- Threat Assessment: severity, confidence, uzasadnienie, identyfikatory dowodów i ograniczenia;
- eksport samodzielnych raportów JSON i HTML;
- polski interfejs graficzny PySide6.

## Bezpieczeństwo i ograniczenia

- analiza odbywa się lokalnie;
- aplikacja nie wykonuje JavaScript ani aktywnej zawartości PDF;
- procesy narzędzi są uruchamiane bez `shell=True`;
- wejście jest ograniczone do 100 MB, a procesy mają limity czasu i wyjścia;
- HTML jest samodzielny, bez JavaScript i zasobów zewnętrznych; dane wejściowe są escapowane;
- to narzędzie triage, nie pełny walidator PDF ani werdykt malware. Brak detekcji nie dowodzi bezpieczeństwa pliku.

## Pobranie kodu

Wydanie: [PDF Analysis Center v0.1.0](https://github.com/felanraf-gif/pdf-analysis-center/releases/tag/v0.1.0).

Na stronie wydania wybierz **Source code (ZIP)** lub **Source code (tar.gz)**. Są to archiwa kodu źródłowego generowane przez GitHub; projekt nie udostępnia obecnie gotowego instalatora.

Alternatywnie sklonuj repozytorium:

```bash
git clone https://github.com/felanraf-gif/pdf-analysis-center.git
cd pdf-analysis-center
```

## Wymagania

Ubuntu 24.04, Python 3.12, qpdf, Poppler Utils (`pdfinfo`), ClamAV, PDFiD 0.2.10 (dołączony) i PySide6.

```bash
sudo apt install qpdf poppler-utils clamav python3.12-venv
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
PYTHONPATH=. .venv/bin/python -m pdf_analysis_center.app
```

Do testów:

```bash
.venv/bin/python -m pip install -r requirements-dev.txt
PYTHONPATH=. QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q
```

## Wyniki walidacji

- **100 testów zaliczonych** (`pytest -q`, 2026-11-28; wynik zapisany w dokumentacji wydania).
- Testy obejmują silnik analizy, GUI, eksport JSON/HTML i serializację.
- W repozytorium `lab03/samples/` znajdują się cztery kontrolowane próbki syntetyczne; dokumentacja opisuje ich wyniki i ograniczenia.

### Odbiór wydania na komputerze użytkownika

**2026-11-28 — Ubuntu 24.04, Python 3.12, lokalne środowisko `.venv`.**

- Pobranie i uruchomienie archiwum wydania `v0.1.0`.
- Wykryto PDFiD, qpdf, pdfinfo i ClamAV.
- Użytkownik potwierdził poprawne działanie analizy PDF oraz eksportów JSON i HTML.

To potwierdza działanie głównych funkcji w środowisku użytkownika. Wyniki analizy są informacyjne i nie stanowią gwarancji bezpieczeństwa badanego pliku.

## Struktura

```text
pdf_analysis_center/
  analysis/     # silnik, struktury, ocena wskaźników, worker
  gui/          # interfejs PySide6
  reporting/    # JSON, HTML, bezpieczny eksport
  app.py        # punkt wejścia
tests/          # testy regresyjne
tools/          # wymagane pliki PDFiD
lab03/          # próbki i dokumentacja kontrolowanych testów
```

## Licencja

Kod projektu: MIT. Informacje o PDFiD i komponentach zewnętrznych: `THIRD_PARTY_NOTICES.md`.
