# PDF Analysis Center

Lokalna aplikacja desktopowa do statycznej analizy bezpieczeństwa plików PDF na Ubuntu 24.04.

![PDF Analysis Center — widok aplikacji](Bezpieczna%20analiza%20PDF.png)

## Zakres
- Identyfikacja pliku i SHA-256.
- Kontrole statyczne z PDFiD, qpdf (kontrola składni, tabela obiektów JSON i osobna sekcja AcroForm), pdfinfo i ClamAV.
- Analiza wybranych struktur i akcji PDF.
- Threat Assessment: poziom wskaźników, pewność, uzasadnienie, identyfikatory dowodów i ograniczenia.
- Eksport raportów JSON i HTML.

Aplikacja nie jest pełnym walidatorem specyfikacji PDF ani silnikiem anty-malware. Wynik nie stanowi werdyktu malware ani potwierdzenia bezpieczeństwa dokumentu.

## Zasady bezpieczeństwa
- Analiza jest wyłącznie statyczna.
- JavaScript i inne aktywne akcje PDF nigdy nie są wykonywane.
- Dokumenty są analizowane lokalnie; nie są wysyłane do usług zewnętrznych.
- Procesy narzędzi są uruchamiane bez shell=True.
- Silnik ogranicza rozmiar wejściowego PDF do 100 MB i stosuje limity czasu/wyjścia.
- Raport HTML jest samodzielny, zawiera osadzony CSS i nie zawiera JavaScript, linków ani zasobów zewnętrznych.
- Wszystkie wartości pochodzące z analizy są escapowane w HTML.

## Wymagania
- Ubuntu 24.04 i Python 3.12
- PDFiD 0.2.10 (dołączony w `tools/pdfid.py`)
- qpdf, Poppler Utils (`pdfinfo`) i ClamAV (`clamscan`)
- PySide6; pytest jest potrzebny tylko do uruchamiania testów

Zainstaluj narzędzia systemowe z repozytoriów Ubuntu (`qpdf`, `poppler-utils`, `clamav`), a następnie przygotuj środowisko Python:

~~~bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
~~~

Do uruchamiania testów doinstaluj zależności deweloperskie:

~~~bash
.venv/bin/python -m pip install -r requirements-dev.txt
~~~

Wersje bibliotek Python są przypięte w plikach `requirements*.txt`. Wersje pakietów systemowych zależą od repozytoriów dystrybucji.

Brak opcjonalnego narzędzia jest raportowany jako pominięta kontrola; obniża to pewność oceny. Nie interpretuj braku narzędzia jako wyniku negatywnego. qpdf JSON (tabela obiektów) i qpdf AcroForm (metadane formularzy) są wykonywane niezależnie. Błąd jednej sekcji nie jest traktowany jako wynik negatywny ani sukces drugiej.

## Uruchomienie

Z katalogu projektu:

~~~bash
source .venv/bin/activate
PYTHONPATH=. python -m pdf_analysis_center.app
~~~

Można też uruchomić aplikację bez aktywowania środowiska:

~~~bash
PYTHONPATH=. .venv/bin/python -m pdf_analysis_center.app
~~~

## Interfejs graficzny

Aplikacja udostępnia pulpit w języku polskim z ciemnym motywem laboratoryjnym:
- nagłówek z nazwą aplikacji i stanem gotowości/analizy,
- panel wybranego dokumentu z nazwą, ścieżką i rozmiarem,
- status dostępności PDFiD, qpdf, pdfinfo i ClamAV,
- osobne karty ustaleń, obserwacji, błędów kontroli i oceny wskaźników,
- panel wyników z oceną, uzasadnieniem, dowodami, ograniczeniami oraz osobnymi statusami qpdf JSON i qpdf AcroForm,
- pasek postępu oraz akcje analizy i eksportu.

Eksport JSON i HTML jest dostępny dopiero po otrzymaniu poprawnego raportu. Podczas analizy wybór dokumentu i ponowne uruchomienie analizy są blokowane. Interfejs nie wykonuje aktywnej zawartości PDF.

## Raportowanie
Po zakończeniu analizy dostępne są dwa niezależne przyciski:
- **Eksportuj JSON** — zapisuje dane zgodne ze schematem 1.0.
- **Eksportuj HTML** — zapisuje czytelny, samodzielny dokument HTML5.

Oba formaty zawierają nazwę i pełną ścieżkę pliku, SHA-256, podsumowanie, ocenę wskaźników, wyniki kontroli, obserwacje i ograniczenia. Komendy narzędzi nie są eksportowane.

JSON zawiera:
- schema_version, application, generated_at (UTC),
- file, summary, assessment,
- checks bez komend,
- observations ze źródłem, interpretacją, pewnością, lokalizacją, dowodem i ograniczeniami.

Eksport używa UTF-8 i atomowego zapisu przez plik tymczasowy w katalogu docelowym. Anulowanie okna zapisu nie tworzy pliku. Błędy zapisu są zgłaszane w GUI.

## Testy

~~~bash
PYTHONPATH=. QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q
PYTHONPATH=. .venv/bin/python -m compileall -q pdf_analysis_center tests
~~~

Kontrolowane próbki laboratoryjne znajdują się w lab03/samples/. Regresja raportowania sprawdza eksport JSON/HTML na wszystkich czterech próbkach; analiza nie uruchamia aktywnej zawartości.

## Licencja i komponenty zewnętrzne

Projekt jest udostępniany na licencji [MIT](LICENSE). Informacje o pochodzeniu PDFiD i komponentach zewnętrznych znajdują się w [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Struktura modułu raportowania

~~~text
pdf_analysis_center/reporting/
├── __init__.py
├── serializers.py
├── html_report.py
└── exporter.py
~~~

- serializers.py — konwersja AnalysisReport do wspólnego słownika danych.
- html_report.py — renderowanie HTML5 z escapowaniem niezaufanych wartości.
- exporter.py — zapis JSON/HTML UTF-8 z atomową podmianą pliku.

Źródłem prawdy pozostaje AnalysisReport; raportowanie nie uruchamia ponownie analizy i nie zmienia Threat Assessment.
