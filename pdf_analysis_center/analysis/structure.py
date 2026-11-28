from __future__ import annotations

import json
import re
from typing import Any


_REF_RE = re.compile(r"^(\d+\s+\d+\s+R)$")
_ACTION_CLASSES = {
    "/JavaScript": ("suspicious", "JavaScript"),
    "/Launch": ("suspicious", "Launch"),
    "/URI": ("informational", "URI"),
    "/GoTo": ("informational", "GoTo"),
    "/GoToR": ("informational", "GoToR"),
    "/GoToE": ("informational", "GoToE"),
    "/Named": ("informational", "Named"),
    "/SubmitForm": ("informational", "SubmitForm"),
    "/ImportData": ("informational", "ImportData"),
    "/ResetForm": ("informational", "ResetForm"),
    "/Hide": ("informational", "Hide"),
    "/SetOCGState": ("informational", "SetOCGState"),
    "/Rendition": ("informational", "Rendition"),
    "/Sound": ("informational", "Sound"),
    "/Movie": ("informational", "Movie"),
    "/Thread": ("informational", "Thread"),
    "/GoTo3DView": ("informational", "GoTo3DView"),
}


def _object_table(document: dict[str, Any]) -> dict[str, Any]:
    sections = document.get("qpdf")
    if not isinstance(sections, list) or len(sections) < 2 or not isinstance(sections[1], dict):
        raise ValueError("Nieprawidłowa sekcja qpdf w JSON.")
    return sections[1]


def _resolve(value: Any, objects: dict[str, Any]) -> tuple[str | None, Any]:
    if not isinstance(value, str) or not _REF_RE.fullmatch(value):
        return None, value
    wrapped = objects.get(f"obj:{value}")
    if not isinstance(wrapped, dict) or "value" not in wrapped:
        return value, None
    return value, wrapped["value"]


def _finding(Finding: type, *, finding_id: str, category: str,
             classification: str, interpretation: str, confidence: str,
             location: str, evidence: str, limitation: str) -> Any:
    return Finding(
        finding_id=finding_id, category=category, classification=classification,
        source="qpdf JSON", interpretation=interpretation, confidence=confidence,
        location=location, evidence=evidence, limitations=[limitation],
    )


def analyze_qpdf_json(raw_json: str) -> list[Any]:
    """Analizuje referencje i słowniki akcji w JSON qpdf bez dekodowania strumieni."""
    from .engine import Finding

    try:
        document = json.loads(raw_json)
    except (json.JSONDecodeError, RecursionError) as exc:
        raise ValueError(f"Nie można bezpiecznie sparsować JSON qpdf: {exc}") from exc
    if not isinstance(document, dict):
        raise ValueError("Główny element JSON qpdf nie jest obiektem.")
    objects = _object_table(document)
    trailer = objects.get("trailer")
    if not isinstance(trailer, dict):
        raise ValueError("Brak prawidłowego słownika trailer w JSON qpdf.")
    trailer_value = trailer.get("value")
    if not isinstance(trailer_value, dict):
        raise ValueError("Wartość trailer/value nie jest słownikiem.")
    root_ref, catalog = _resolve(trailer_value.get("/Root"), objects)

    if not isinstance(catalog, dict) or catalog.get("/Type") != "/Catalog":
        candidates = [
            (key[4:], wrapped.get("value"))
            for key, wrapped in objects.items()
            if key.startswith("obj:") and isinstance(wrapped, dict)
            and isinstance(wrapped.get("value"), dict)
            and wrapped["value"].get("/Type") == "/Catalog"
        ]
        if not candidates:
            raise ValueError("Nie znaleziono katalogu dokumentu (/Catalog).")
        root_ref, catalog = candidates[0]

    catalog_location = f"obiekt {root_ref}" if root_ref else "katalog dokumentu"
    findings: list[Finding] = []
    emitted: set[tuple[str, str]] = set()

    def inspect_action(value: Any, source: str, location: str, depth: int = 0, ancestry: frozenset[str] = frozenset()) -> None:
        if depth > 32:
            key = (source, "depth-limit")
            if key not in emitted:
                emitted.add(key)
                findings.append(_finding(
                    Finding, finding_id="PDF-ACTION-DEPTH-LIMIT", category="Action",
                    classification="informational",
                    interpretation="Przekroczono limit głębokości łańcucha akcji; dalsze przejście pominięto.",
                    confidence="high", location=location, evidence=source,
                    limitation="Limit ochronny analizatora; pominięte elementy wymagają osobnej inspekcji.",
                ))
            return

        ref, resolved = _resolve(value, objects)
        if ref and ref in ancestry:
            return
        if ref and resolved is None:
            key = (source, ref)
            if key not in emitted:
                emitted.add(key)
                findings.append(_finding(
                    Finding, finding_id="PDF-ACTION-UNRESOLVED-REFERENCE", category="Reference",
                    classification="informational",
                    interpretation="Referencja akcji nie wskazuje na obiekt dostępny w tabeli qpdf JSON.",
                    confidence="high", location=location, evidence=f"{source} -> {ref}",
                    limitation="Brak obiektu docelowego uniemożliwia ocenę jego typu.",
                ))
            return
        if not isinstance(resolved, dict):
            if source.endswith("/OpenAction") and isinstance(resolved, list):
                target = ", ".join(str(item) for item in resolved)
                key = (source, "view")
                if key not in emitted:
                    emitted.add(key)
                    findings.append(_finding(
                        Finding, finding_id="PDF-OPENACTION-VIEW", category="OpenAction",
                        classification="informational",
                        interpretation="OpenAction zawiera tablicę celu widoku, a nie słownik akcji.",
                        confidence="high", location=location, evidence=f"/OpenAction {target}",
                        limitation="Analiza obejmuje strukturę, nie zachowanie czytnika PDF.",
                    ))
            return

        identity = ref or f"inline:{source}:{json.dumps(resolved, sort_keys=True, ensure_ascii=False)}"
        # Indirect action objects are reported once even when multiple triggers
        # reference the same object; inline dictionaries retain their source context.
        key = ("action", ref) if ref else (source, identity)
        if key in emitted:
            return
        emitted.add(key)

        subtype = resolved.get("/S")
        if isinstance(subtype, str):
            classification, category = _ACTION_CLASSES.get(
                subtype, ("informational", subtype.removeprefix("/"))
            )
            if subtype == "/JavaScript":
                fid = "PDF-OPENACTION-JAVASCRIPT" if source.endswith("/OpenAction") else "PDF-ACTION-JAVASCRIPT"
                interpretation = "Referencja prowadzi do słownika akcji JavaScript."
            elif subtype == "/Launch":
                fid = "PDF-ACTION-LAUNCH"
                interpretation = "Referencja prowadzi do akcji Launch mogącej uruchomić zewnętrzny zasób lub aplikację; wymaga oceny parametrów i kontekstu."
            elif subtype == "/SubmitForm":
                fid = "PDF-ACTION-SUBMITFORM"
                interpretation = "Akcja SubmitForm może wysyłać dane formularza do wskazanego celu; sama obecność nie dowodzi eksfiltracji ani nadużycia."
            elif subtype == "/ImportData":
                fid = "PDF-ACTION-IMPORTDATA"
                interpretation = "Akcja ImportData może pobierać/importować dane formularza; sama obecność nie dowodzi złośliwego działania."
            elif subtype == "/Rendition":
                fid = "PDF-ACTION-RENDITION"
                interpretation = "Akcja Rendition steruje prezentacją powiązanych mediów; wymaga oceny powiązanych zasobów i kontekstu."
            elif subtype == "/URI":
                fid = "PDF-ACTION-URI"
                interpretation = "Akcja URI zawiera odnośnik zewnętrzny; ryzyko zależy od celu i interakcji użytkownika."
            elif subtype in {"/GoToR", "/GoToE"}:
                fid = f"PDF-ACTION-{category.upper()}"
                interpretation = "Akcja prowadzi do innego dokumentu lub osadzonego zasobu; sama nawigacja nie dowodzi zagrożenia."
            else:
                fid = f"PDF-ACTION-{category.upper()}"
                interpretation = f"Rozpoznano słownik akcji typu {subtype}; klasyfikacja informacyjna wymaga kontekstu."
            findings.append(_finding(
                Finding, finding_id=fid, category=category,
                classification=classification, interpretation=interpretation,
                confidence="high", location=f"{location} ({ref})" if ref else location,
                evidence=f"{source}; /S {subtype}; " + json.dumps(resolved, ensure_ascii=False, sort_keys=True),
                limitation="Nie wykonano akcji ani nie oceniono zachowania zewnętrznego czytnika.",
            ))
        elif source.endswith("/OpenAction"):
            findings.append(_finding(
                Finding, finding_id="PDF-OPENACTION-DICTIONARY", category="OpenAction",
                classification="informational",
                interpretation="OpenAction wskazuje słownik bez rozpoznanego klucza /S.",
                confidence="medium", location=location,
                evidence=json.dumps(resolved, ensure_ascii=False, sort_keys=True),
                limitation="Nie oceniono semantyki ani skutków słownika.",
            ))

        next_ancestry = ancestry | ({ref} if ref else set())
        if isinstance(next_ancestry, set):
            next_ancestry = frozenset(next_ancestry)
        next_actions = resolved.get("/Next")
        if isinstance(next_actions, list):
            for index, item in enumerate(next_actions):
                inspect_action(item, f"{source}/Next[{index}]", location, depth + 1, next_ancestry)
        elif next_actions is not None:
            inspect_action(next_actions, f"{source}/Next", location, depth + 1, next_ancestry)

    if "/OpenAction" in catalog:
        inspect_action(catalog["/OpenAction"], "/OpenAction", catalog_location)

    additional = catalog.get("/AA")
    aa_ref, additional = _resolve(additional, objects)
    if isinstance(additional, dict):
        for trigger, action in additional.items():
            inspect_action(action, f"/AA/{trigger}", f"{catalog_location} /AA")
    elif "/AA" in catalog:
        findings.append(_finding(
            Finding, finding_id="PDF-AA-UNRESOLVED", category="AdditionalActions",
            classification="informational",
            interpretation="Katalog zawiera /AA, ale jego wartość nie rozwiązała się do słownika.",
            confidence="medium", location=catalog_location,
            evidence=f"/AA={catalog['/AA']!r}; ref={aa_ref!r}",
            limitation="Nie można sklasyfikować nierozwiązanego słownika dodatkowych akcji.",
        ))

    # /AA may also occur in page, annotation, and form-field objects.
    for object_key, wrapped in objects.items():
        if not object_key.startswith("obj:") or object_key == f"obj:{root_ref}":
            continue
        object_value = wrapped.get("value") if isinstance(wrapped, dict) else None
        if isinstance(object_value, dict) and "/AA" in object_value:
            object_ref = object_key[4:]
            aa_value = object_value["/AA"]
            resolved_aa_ref, resolved_aa = _resolve(aa_value, objects)
            if isinstance(resolved_aa, dict):
                for trigger, action in resolved_aa.items():
                    inspect_action(action, f"/AA/{trigger}", f"obiekt {object_ref} /AA")
            else:
                findings.append(_finding(
                    Finding, finding_id="PDF-AA-UNRESOLVED", category="AdditionalActions",
                    classification="informational",
                    interpretation="Obiekt zawiera /AA, ale wartość nie rozwiązała się do słownika dodatkowych akcji.",
                    confidence="medium", location=f"obiekt {object_ref}",
                    evidence=f"/AA={aa_value!r}; ref={resolved_aa_ref!r}",
                    limitation="Nie można sklasyfikować nierozwiązanego słownika dodatkowych akcji.",
                ))

    names_ref, names = _resolve(catalog.get("/Names"), objects)
    js_tree_ref = None
    js_tree = None
    if isinstance(names, dict):
        js_tree_ref, js_tree = _resolve(names.get("/JavaScript"), objects)

    if js_tree is not None:
        visited_name_nodes: set[str] = set()
        name_entry_index = 0
        name_tree_nodes = 0
        reported_name_tree_limits: set[str] = set()
        max_name_tree_nodes = 10000
        max_name_entries = 10000

        def inspect_name_node(value: Any, location: str, depth: int = 0) -> None:
            nonlocal name_entry_index, name_tree_nodes
            if depth > 64:
                if "depth" in reported_name_tree_limits:
                    return
                reported_name_tree_limits.add("depth")
                findings.append(_finding(
                    Finding, finding_id="PDF-JAVASCRIPT-NAME-TREE-DEPTH-LIMIT",
                    category="JavaScript", classification="informational",
                    interpretation="Przekroczono limit głębokości drzewa nazw JavaScript; dalsze przejście pominięto.",
                    confidence="high", location=location, evidence="limit=64",
                    limitation="Pozostała część drzewa nie została przeanalizowana.",
                ))
                return

            node_ref, node = _resolve(value, objects)
            if node_ref and node_ref in visited_name_nodes:
                return
            name_tree_nodes += 1
            if name_tree_nodes > max_name_tree_nodes:
                if "nodes" not in reported_name_tree_limits:
                    reported_name_tree_limits.add("nodes")
                    findings.append(_finding(
                        Finding, finding_id="PDF-JAVASCRIPT-NAME-TREE-NODE-LIMIT",
                        category="JavaScript", classification="informational",
                        interpretation="Przekroczono limit liczby odwiedzonych węzłów drzewa nazw JavaScript.",
                        confidence="high", location=location, evidence=f"limit={max_name_tree_nodes}",
                        limitation="Pozostała część drzewa nie została przeanalizowana.",
                    ))
                return
            if node_ref:
                visited_name_nodes.add(node_ref)
            if node is None or not isinstance(node, dict):
                findings.append(_finding(
                    Finding, finding_id="PDF-JAVASCRIPT-NAME-TREE-UNRESOLVED",
                    category="JavaScript", classification="informational",
                    interpretation="Węzeł drzewa nazw JavaScript nie wskazuje na dostępny słownik.",
                    confidence="high", location=location, evidence=f"ref={node_ref!r}; value={value!r}",
                    limitation="Brak węzła uniemożliwia analizę jego dzieci i wpisów.",
                ))
                return

            node_location = f"obiekt {node_ref}" if node_ref else location
            kids_present = "/Kids" in node
            names_present = "/Names" in node
            if kids_present and names_present:
                findings.append(_finding(
                    Finding, finding_id="PDF-JAVASCRIPT-NAME-TREE-MALFORMED",
                    category="JavaScript", classification="informational",
                    interpretation="Węzeł drzewa nazw zawiera jednocześnie /Kids i /Names.",
                    confidence="high", location=node_location,
                    evidence="obecne klucze /Kids oraz /Names",
                    limitation="Nietypowa struktura węzła wymaga ostrożnej interpretacji.",
                ))

            if kids_present:
                kids = node.get("/Kids")
                if not isinstance(kids, list):
                    findings.append(_finding(
                        Finding, finding_id="PDF-JAVASCRIPT-NAME-TREE-MALFORMED",
                        category="JavaScript", classification="informational",
                        interpretation="Wartość /Kids nie jest tablicą referencji do węzłów potomnych.",
                        confidence="high", location=node_location, evidence=f"/Kids={kids!r}",
                        limitation="Nie można przejść do węzłów potomnych.",
                    ))
                else:
                    for child_index, child in enumerate(kids):
                        child_ref, child_value = _resolve(child, objects)
                        if child_ref and child_value is None:
                            findings.append(_finding(
                                Finding, finding_id="PDF-JAVASCRIPT-NAME-TREE-UNRESOLVED",
                                category="JavaScript", classification="informational",
                                interpretation="Referencja /Kids nie wskazuje na obiekt dostępny w tabeli qpdf JSON.",
                                confidence="high", location=node_location,
                                evidence=f"/Kids[{child_index}] -> {child_ref}",
                                limitation="Nie można przeanalizować nierozwiązanego węzła potomnego.",
                            ))
                        elif not isinstance(child_value, dict):
                            findings.append(_finding(
                                Finding, finding_id="PDF-JAVASCRIPT-NAME-TREE-MALFORMED",
                                category="JavaScript", classification="informational",
                                interpretation="Element /Kids nie rozwiązał się do słownika węzła.",
                                confidence="high", location=node_location,
                                evidence=f"/Kids[{child_index}]={child!r}",
                                limitation="Pominięto nieprawidłowy element drzewa.",
                            ))
                        else:
                            inspect_name_node(child, f"{node_location} /Kids[{child_index}]", depth + 1)

            if names_present:
                entries = node.get("/Names")
                if not isinstance(entries, list):
                    findings.append(_finding(
                        Finding, finding_id="PDF-JAVASCRIPT-NAME-TREE-MALFORMED",
                        category="JavaScript", classification="informational",
                        interpretation="Wartość /Names w węźle drzewa nie jest tablicą.",
                        confidence="high", location=node_location, evidence=f"/Names={entries!r}",
                        limitation="Nie można wiarygodnie odczytać par nazwa/wartość.",
                    ))
                else:
                    if not entries and not kids_present:
                        findings.append(_finding(
                            Finding, finding_id="PDF-JAVASCRIPT-NAME-TREE-EMPTY", category="JavaScript",
                            classification="informational",
                            interpretation="Liść drzewa nazw JavaScript istnieje, ale jego tablica /Names jest pusta.",
                            confidence="high", location=node_location, evidence='"/Names": []',
                            limitation="Pusta tablica nie wyklucza innych mechanizmów osadzania akcji.",
                        ))
                    if len(entries) % 2:
                        findings.append(_finding(
                            Finding, finding_id="PDF-JAVASCRIPT-NAME-TREE-MALFORMED", category="JavaScript",
                            classification="informational",
                            interpretation="Tablica /Names ma nieparzystą liczbę elementów; oczekiwane są pary nazwa/wartość.",
                            confidence="high", location=node_location, evidence=f"liczba elementów={len(entries)}",
                            limitation="Niekompletna struktura drzewa nazw ogranicza analizę wpisów.",
                        ))
                    for index in range(0, len(entries) - 1, 2):
                        if name_entry_index >= max_name_entries:
                            if "entries" not in reported_name_tree_limits:
                                reported_name_tree_limits.add("entries")
                                findings.append(_finding(
                                    Finding, finding_id="PDF-JAVASCRIPT-NAME-ENTRY-LIMIT",
                                    category="JavaScript", classification="informational",
                                    interpretation="Przekroczono limit liczby analizowanych wpisów drzewa nazw JavaScript.",
                                    confidence="high", location=node_location, evidence=f"limit={max_name_entries}",
                                    limitation="Pozostałe wpisy nie zostały przeanalizowane.",
                                ))
                            return
                        name, target = entries[index], entries[index + 1]
                        target_ref, target_value = _resolve(target, objects)
                        name_entry_index += 1
                        findings.append(_finding(
                            Finding, finding_id=f"PDF-JAVASCRIPT-NAME-ENTRY-{name_entry_index}",
                            category="JavaScript", classification="suspicious",
                            interpretation="Drzewo nazw JavaScript zawiera wpis wskazujący na obiekt; wymaga inspekcji treści strumienia.",
                            confidence="high", location=node_location,
                            evidence=f"name={name!r}; target={target!r}; resolved_ref={target_ref!r}; resolved_type={type(target_value).__name__}",
                            limitation="Treści strumienia nie dekodowano; wpis nie dowodzi wykonania ani złośliwości skryptu.",
                        ))
                        # qpdf JSON represents stream objects with a "stream" key,
                        # not "value". Their existence is resolved even though their
                        # contents are intentionally omitted and they are not action dictionaries.
                        target_object = objects.get(f"obj:{target_ref}") if target_ref else None
                        if target_value is not None:
                            inspect_action(target, f"/Names/JavaScript[{name!r}]", node_location)
                        elif not (isinstance(target_object, dict) and "stream" in target_object):
                            inspect_action(target, f"/Names/JavaScript[{name!r}]", node_location)

        inspect_name_node(js_tree_ref if js_tree_ref else js_tree, catalog_location)

    return findings
