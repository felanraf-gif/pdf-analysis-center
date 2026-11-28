# Laboratorium 03 — kontrolowane próbki PDF

Data: 2026-11-21

## Cel
Sprawdzenie zachowania PDF Analysis Center na trzech lokalnych próbkach: poprawnym dokumencie kontrolnym, pliku celowo uciętym oraz poprawnym PDF z nazwami wskaźnikowymi umieszczonymi wyłącznie w komentarzu.

Żadna próbka nie była otwierana w czytniku PDF. Nie wykonywano JavaScript ani żadnej aktywnej zawartości. Analiza odbyła się lokalnie.

## Próbki i wyniki

| Próbka | SHA-256 | PDFiD | qpdf | pdfinfo | ClamAV |
|---|---|---|---|---|---|
| 01_valid_controlled.pdf | fa3ada27d651bd919f57790da18482c0646ee6c0b2ec49f794c1407736f651a2 | INFO: /JavaScript=1, /OpenAction=1 | OK | OK | OK |
| 02_truncated.pdf | c4cb6202469feca4c8ec2218cdb1ce75cb229903a3090dcdfcbbc0fddb2c4f84 | INFO: /OpenAction=1 | ERROR — uszkodzony plik, brak startxref/xref | ERROR — niekompletna struktura | OK |
| 03_marker_comment_only.pdf | cd679f6c70070499ee57a35e74afdebfe5d303a0ca66ad6615336d3b0c97c636 | INFO: /JS=1, /JavaScript=2, /OpenAction=2, /Launch=1, /EmbeddedFile=1 | OK | OK | OK |

## Interpretacja

1. Próbka 01 jest poprawnym dokumentem kontrolnym. Występują w niej nazwy /JavaScript i /OpenAction, ale katalog JavaScript zawiera pustą tablicę nazw, a OpenAction ustawia widok strony. Liczniki PDFiD nie są dowodem działania skryptu.
2. Próbka 02 jest celowo ucięta. qpdf i pdfinfo wykryły uszkodzenie struktury. ClamAV zwrócił OK, co pokazuje, że wynik antywirusowy nie zastępuje kontroli składni PDF.
3. Próbka 03 jest poprawnym PDF, a słowa wskaźnikowe występują w komentarzu. PDFiD je zlicza, mimo że komentarz nie definiuje akcji PDF. To demonstracja fałszywych alarmów i konieczności sprawdzania kontekstu obiektów.

## Wniosek

Silnik rozróżnia:
- OK — kontrola zakończona bez zgłoszonego problemu;
- INFO — występują nazwy/ liczniki wymagające analizy kontekstu;
- ERROR — narzędzie wykryło błąd lub nie mogło poprawnie przeanalizować dokumentu;
- FOUND — narzędzie antywirusowe zgłosiło wykrycie.

Brak wykrycia przez ClamAV nie oznacza, że dokument jest bezpieczny. Wynik PDFiD jest wskaźnikiem, nie werdyktem. qpdf i pdfinfo także nie wykrywają wszystkich możliwych zagrożeń.

## Zakres bezpieczeństwa
- lokalna analiza, bez połączeń sieciowych;
- bez uruchamiania aktywnej zawartości PDF;
- brak otwierania próbek w czytniku;
- procesy narzędzi uruchamiane bez shell=True;
- limit rozmiaru wejściowego w silniku: 100 MB;
- ograniczenia czasu procesów.

## Testy aplikacji
Po rozszerzeniu testów: 8 testów zaliczonych (`8 passed`). `compileall` zakończony bez błędów.


## Próbka 04 — JavaScript w rekurencyjnym drzewie nazw /Kids

- Plik: `04_javascript_name_tree_kids.pdf`
- SHA-256: `38ee83b91e0ee3cf0938c6884f970b9705b769dd2a794753640cd7e6fb26e76d`
- Syntetyczny, poprawny PDF 1.4. Katalog `/Names /JavaScript` wskazuje na węzeł pośredni; jego `/Kids` prowadzi do liścia z parą `/Names`, której wartość wskazuje na obiekt strumienia.
- qpdf `--check`: OK.
- qpdf JSON: referencje do węzłów są przedstawione jako teksty `N G R`; obiekt strumienia ma klucz `stream`, a nie `value`.
- Silnik: 1 ustalenie wymagające uwagi — `PDF-JAVASCRIPT-NAME-ENTRY-1` w obiekcie `3 0 R`; 1 obserwacja strukturalna; 0 błędów kontroli.
- Korekta analizatora: istniejący obiekt strumienia jest traktowany jako rozwiązaną referencja, mimo że jego treść pozostaje pominięta. Nie jest już dodatkowo raportowany jako nierozwiązana referencja akcji.
- Strumień ma długość 0; nie umieszczono w nim kodu JavaScript ani nie wykonywano zawartości.

## Kontrolowany test GUI i przegląd zasobów — 2026-11-21

- Uruchomiono widoczne okno PySide6 na sesji graficznej.
- Automatyzacja QtTest potwierdziła: widoczność okna, wybór próbki, aktywację przycisku, kliknięcie „Analizuj PDF”, wykonanie analizy w tle i wyświetlenie ustalenia w raporcie.
- GUI pokazało: 1 ustalenie wymagające uwagi, 1 obserwację strukturalną, 0 błędów kontroli.
- Przegląd `engine._run()` wykazał, że ścieżki timeoutu i limitu wyjścia nie zamykały jawnie selektora i obu potoków. Dodano wspólne sprzątanie w bloku `finally`: zatrzymanie działającego procesu, oczekiwanie na jego zakończenie, zamknięcie stdout/stderr i zamknięcie selektora.
- Dodano testy limitu czasu, limitu wyjścia i rzeczywistej próbki z drzewem `/Kids`.
- Aktualny pełny zestaw: **34 passed**; `compileall`: **COMPILEALL_OK**.
- Nie wykonywano zmian systemowych, uprawnień, właścicieli ani operacji Git.

## Audyt odporności parsera strukturalnego — 2026-11-21

- Walidacja wejścia qpdf JSON: parser odrzuca nieprawidłowy typ głównego obiektu, tabeli obiektów, słownika `trailer` i `trailer/value` jako kontrolowany `ValueError`; błędy dekodowania JSON i `RecursionError` są opakowywane jako `ValueError`.
- Drzewo nazw `/Kids`: zachowano limit głębokości 64, dodano limit 10 000 odwiedzonych węzłów oraz osobny limit 10 000 wpisów `/Names`. Każdy rodzaj limitu jest raportowany najwyżej raz.
- Deduplikacja: wspólne węzły drzewa nazw są analizowane raz; ta sama pośrednia akcja wskazana przez wiele triggerów `/AA` jest raportowana raz. Akcje inline zachowują kontekst źródła.
- Testy syntetyczne obejmują błędne kształty `trailer`, łańcuch `/Kids` przekraczający limit głębokości, inline child dictionary, powtórzone referencje `/AA`, bardzo głęboki JSON oraz przekroczenie limitu wpisów `/Names`.
- Limit 10 000 wpisów oznacza, że dalsze wpisy są celowo pomijane i raportowane jako ograniczenie analizy; nie jest to pełna walidacja wszystkich elementów drzewa.
- Nadal nie dekodujemy ani nie wykonujemy strumieni. Analiza nie jest pełną implementacją specyfikacji PDF i nie dowodzi braku malware.

## Threat Assessment — model v1 — 2026-11-21

### Cel i rozdzielenie pojęć

- `severity` opisuje ciężar wykrytych wskaźników strukturalnych; nie jest werdyktem malware.
- `confidence` opisuje pewność oceny w granicach wykonanych kontroli. Błędy lub pominięte kontrole obniżają ją do `low`.
- `evidence_ids` wskazuje ustalenia będące podstawą oceny; powtórzony identyfikator nie jest liczony jako niezależne potwierdzenie.
- `rationale` przedstawia reguły, które wpłynęły na poziom oceny.
- `limitations` jawnie wymienia obszary, których analiza nie obejmuje.

### Poziomy severity

| Poziom | Znaczenie w modelu v1 |
|---|---|
| informational | Brak wskaźników podniesionych przez reguły oceny; nie oznacza bezpieczeństwa. |
| low | Pojedynczy, słabszy lub niejednoznaczny wskaźnik wymagający kontekstu. |
| medium | Wpis drzewa nazw JavaScript lub wybrane akcje wymagające oceny kontekstu. |
| high | Strukturalna akcja JavaScript, Launch albo detekcja ClamAV. |
| critical | Zarezerwowany; żadna obecna reguła statyczna nie nadaje tego poziomu. |

### Poziomy confidence

- `high`: qpdf JSON został poprawnie przeanalizowany, kontrole nie zgłosiły błędów/pominięć, a ocena opiera się na wykrytych strukturach. Pewność dotyczy obecności struktur, nie wykonania ani intencji.
- `medium`: kontrole zakończyły się poprawnie, ale nie znaleziono wskaźników; zakres statyczny nie pozwala wnioskować o braku zagrożenia.
- `low`: co najmniej jedna kontrola zakończyła się błędem/pominięciem albo brak poprawnego wyniku qpdf JSON.

### Korelacja i zabezpieczenia przed nadinterpretacją

- JavaScript w akcji i Launch mogą współistnieć; wynik pozostaje `high`, bez automatycznej eskalacji do `critical`.
- Powtórzony identyfikator dowodu jest deduplikowany; nie zwiększa sztucznie liczby niezależnych sygnałów.
- Sam wpis drzewa nazw JavaScript daje `medium`, ponieważ treść strumienia nie jest dekodowana.
- Liczniki PDFiD i sama nazwa `/OpenAction` nie podnoszą severity bez kontekstu strukturalnego.
- Błąd/pominięcie kontroli obniża confidence; brak danych nie jest traktowany jako wynik negatywny.
- `critical` pozostaje nieużywany, ponieważ obecny statyczny zakres nie dowodzi wykonania ani złośliwości.

### Testy modelu

- wpis drzewa nazw JavaScript: `medium`, bez twierdzenia o wykonaniu;
- JavaScript action + Launch: `high`, deduplikacja powtórzonego dowodu;
- błąd kontroli: zachowane severity dowodu, confidence `low`;
- brak wskaźników przy poprawnym qpdf JSON: `informational` / `medium`, bez werdyktu clean.

Model jest deterministyczną warstwą interpretacji istniejących ustaleń. Nie dekoduje strumieni, nie uruchamia aktywnej zawartości, nie korzysta z sieci i nie zastępuje analizy eksperckiej.

### Końcowa walidacja Threat Assessment v1 — 2026-11-21

- Pełny zestaw: **44 passed in 18.50s**.
- `compileall`: **COMPILE_RC=0**.
- Regresja silnika na czterech próbkach:
  - `01_valid_controlled.pdf`: severity `informational`, confidence `medium`, 0 findings, 2 observations, 0 errors.
  - `02_truncated.pdf`: severity `informational`, confidence `low`, 0 findings, 0 observations, 3 errors — brak poprawnej analizy qpdf JSON obniża confidence; nie jest to ocena pliku jako bezpiecznego.
  - `03_marker_comment_only.pdf`: severity `informational`, confidence `medium`, 0 findings, 2 observations, 0 errors.
  - `04_javascript_name_tree_kids.pdf`: severity `medium`, confidence `high`, 1 finding (`PDF-JAVASCRIPT-NAME-ENTRY-1`), 1 observation, 0 errors.
- Proces walidacji zakończył się kodem 0.

## Przegląd jakości Threat Assessment i czytelności GUI — 2026-11-21

### Ustalenie audytu

- Wykryto zbyt liberalny warunek `confidence=high`: wcześniejsza implementacja wymagała jedynie poprawnego `qpdf JSON`, więc niepełny zestaw kontroli mógł uzyskać wysoką pewność.
- Severity pozostaje oddzielone od confidence: wykryty wskaźnik zachowuje swój poziom severity, nawet gdy niekompletność analizy obniża confidence.

### Wdrożone korekty

- `confidence=high` wymaga teraz dokładnie jednego wyniku każdej z pięciu kontroli: PDFiD, qpdf, qpdf JSON, pdfinfo i ClamAV.
- Brakujące, powtórzone, pominięte, ostrzegawcze lub nieudane kontrole obniżają confidence do `low`; przyczyna jest wyszczególniona w rationale.
- `PDFiD INFO` jest akceptowany jako poprawnie wykonana kontrola informacyjna. `ClamAV FOUND` pozostaje detekcją, nie błędem wykonania.
- GUI prezentuje wynik jako „ocenę wskaźników”, jawnie zaznacza, że nie jest to werdykt malware, i wyjaśnia zakres znaczenia confidence.
- Dodano testy dla niekompletnego zestawu kontroli, duplikatu kontroli i opisu oceny w GUI.

### Walidacja

- Pełny zestaw: **47 passed in 16.93s**.
- `compileall`: **COMPILEALL_OK**.
- Regresja `lab03/samples`: 4/4 zakończone kodem 0.
  - `01_valid_controlled.pdf`: informational / medium; 0 findings, 2 observations, 0 errors.
  - `02_truncated.pdf`: informational / low; 0 findings, 0 observations, 3 errors.
  - `03_marker_comment_only.pdf`: informational / medium; 0 findings, 2 observations, 0 errors.
  - `04_javascript_name_tree_kids.pdf`: medium / high; 1 finding `PDF-JAVASCRIPT-NAME-ENTRY-1`, 1 observation, 0 errors.

### Ryzyka i ograniczenia

- Severity nadal opisuje wskaźniki strukturalne, a nie złośliwą intencję ani zachowanie dokumentu.
- Strumienie PDF nie są dekodowane, aktywna zawartość nie jest wykonywana.
- Reguły klasyfikacji akcji pozostają ograniczone do aktualnie obsługiwanych identyfikatorów; dalszy przegląd semantyki PDF jest osobnym zadaniem.
- Nie wykonywano operacji root, zmian uprawnień, usług, konfiguracji systemowej ani operacji Git.

### Następny krok

Wspólnie przejrzeć semantykę i priorytety reguł klasyfikacji poszczególnych akcji PDF, zanim rozpoczniemy projektowanie raportowania.

## Audyt semantyki i klasyfikacji akcji PDF — 2026-11-21

### 1. Przegląd reguł — wnioski

- `/JavaScript`: pozostaje `suspicious`; akcja może być wykonywana przez czytnik w określonym kontekście, ale statyczne wykrycie nie dowodzi wykonania ani intencji.
- `/Launch`: pozostaje `suspicious`; może uruchamiać zewnętrzny zasób/aplikację, dlatego wymaga wysokiej uwagi i inspekcji parametrów.
- `/SubmitForm`, `/ImportData`, `/Rendition`: zmieniono na `informational`. Są to funkcje PDF, których sama obecność nie dowodzi eksfiltracji, nadużycia ani złośliwego zachowania.
- `/URI`, `/GoToR`, `/GoToE`: pozostają `informational`; ryzyko zależy od celu zewnętrznego, zawartości i interakcji użytkownika.
- `/OpenAction` i `/AA`: analizowane są w kontekście; tablica widoku nie jest traktowana jak słownik akcji, a akcje JavaScript/Launch są klasyfikowane na podstawie `/S`.
- Łańcuchy `/Next`, referencje pośrednie i współdzielone obiekty są przechodzone z ochroną cykli/deduplikacją.

### 2. Macierz klasyfikacji v1.1

| Struktura/akcja | Klasyfikacja | Ocena Threat Assessment | Uzasadnienie |
|---|---|---|---|
| `/JavaScript` | suspicious | high | Aktywna akcja skryptowa; treść i wykonanie nie są oceniane. |
| `/Launch` | suspicious | high | Może uruchamiać zasób/aplikację zewnętrzną. |
| wpis drzewa nazw JavaScript | suspicious | medium | Wpis wskazuje powiązanie JavaScript, ale strumień nie jest dekodowany. |
| `/SubmitForm` | informational | informational | Funkcja formularza; sam wpis nie dowodzi wysłania danych. |
| `/ImportData` | informational | informational | Funkcja importu danych; sam wpis nie dowodzi nadużycia. |
| `/Rendition` | informational | informational | Sterowanie prezentacją mediów wymaga kontekstu zasobów. |
| `/URI` | informational | informational | Odnośnik zewnętrzny; nie ocenia reputacji ani celu URL. |
| `/GoToR`, `/GoToE` | informational | informational | Nawigacja do dokumentu/zasobu; sama nie dowodzi zagrożenia. |
| `/GoTo`, `/Named`, `/ResetForm`, `/Hide`, `/SetOCGState`, `/Sound`, `/Movie`, `/Thread`, `/GoTo3DView` | informational | informational | Funkcje nawigacji, formularzy, warstw lub mediów. |
| `/OpenAction` jako tablica celu widoku | informational | informational | Cel widoku strony, nie słownik akcji. |
| `/AA` nierozwiązane | informational | informational | Brak danych do klasyfikacji; nie jest to dowód braku zagrożenia. |

### 3. Próbki i testy syntetyczne

- Dodano parametryzowane testy dla `/SubmitForm`, `/ImportData`, `/Rendition`, `/URI`, `/GoToR` i `/GoToE`.
- Testy potwierdzają wykrycie identyfikatora, zachowanie dowodu i klasyfikację `informational` bez automatycznego alarmu.
- Istniejące testy obejmują `/OpenAction`, `/AA`, `/Next`, cykle referencji, brakujące referencje, JavaScript i Launch.
- Próbki są syntetyczne/kontrolowane; żaden PDF ani akcja nie są wykonywane.

### 4. Wdrożenie i walidacja

- Zmieniono `/SubmitForm`, `/ImportData`, `/Rendition` z `suspicious` na `informational`.
- Doprecyzowano interpretacje `Launch`, `SubmitForm`, `ImportData`, `Rendition`, `URI`, `GoToR` i `GoToE`.
- Usunięto nieaktualne podniesienie severity do `medium` dla SubmitForm/ImportData/Rendition; te funkcje nie eskalują oceny bez dodatkowych dowodów.
- Pełny zestaw: **53 passed in 20.71s**.
- `compileall`: **COMPILEALL_OK**.
- Regresja czterech próbek `lab03`: wyniki zachowane; szczegóły poniżej.

### Ograniczenia i ryzyka

- Analiza nie weryfikuje reputacji URL, nie dekoduje strumieni i nie ocenia treści skryptów.
- Klasyfikacja `informational` nie oznacza, że cel zewnętrzny lub zasób jest bezpieczny.
- `/Launch` i JavaScript pozostają wskaźnikami wymagającymi kontekstu; poziom `high` nie jest werdyktem malware.
- Nie jest to pełna implementacja specyfikacji PDF; nieobsługiwane akcje i struktury mogą pozostać poza zakresem.
- Nie wykonywano roota, zmian uprawnień/właścicieli, usług, konfiguracji systemowej ani operacji Git.

### Następny krok

Zaprojektować format raportu HTML/JSON dopiero po zatwierdzeniu tej macierzy klasyfikacji.
