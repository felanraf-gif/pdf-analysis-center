import hashlib
import subprocess
import sys
from pathlib import Path

import pytest

import pdf_analysis_center.analysis.engine as engine
from pdf_analysis_center.analysis.engine import (
    PDFID, AnalysisReport, CheckResult, Finding, _clamav_result,
    _pdfid_result, analyze_pdf,
)
from pdf_analysis_center.analysis.structure import analyze_qpdf_json

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "lab03" / "samples"


def qpdf_json(sample: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["qpdf", "--json", "--json-stream-data=none", str(sample)],
        capture_output=True, text=True, timeout=30, check=False, shell=False,
    )


def test_rejects_non_pdf(tmp_path: Path):
    item = tmp_path / "not_pdf.txt"
    item.write_text("not a pdf")
    with pytest.raises(ValueError):
        analyze_pdf(item)


def test_rejects_empty_pdf(tmp_path: Path):
    item = tmp_path / "empty.pdf"
    item.write_bytes(b"")
    with pytest.raises(ValueError, match="pusty"):
        analyze_pdf(item)


def test_analyze_pdf_reports_malformed_qpdf_json_without_blocking_acroform(tmp_path, monkeypatch):
    sample = tmp_path / "sample.pdf"
    sample.write_bytes(b"%PDF-1.4\n")
    monkeypatch.setattr(engine, "PDFID", tmp_path / "missing_pdfid.py")
    monkeypatch.setattr(engine.shutil, "which", lambda name: "/usr/bin/qpdf" if name == "qpdf" else None)

    def fake_run(name, args, timeout=engine.TIMEOUT_SECONDS, max_output_bytes=None):
        if name == "qpdf JSON":
            return CheckResult(name, "OK", '{"qpdf":', 0, tuple(args))
        if name == "qpdf AcroForm":
            return CheckResult(
                name, "OK",
                '{"acroform":{"fields":[],"hasacroform":false,"needappearances":false}}',
                0, tuple(args),
            )
        return CheckResult(name, "OK", "checked", 0, tuple(args))

    monkeypatch.setattr(engine, "_run", fake_run)

    report = analyze_pdf(sample)
    checks = {check.name: check for check in report.checks}

    assert checks["qpdf JSON"].status == "ERROR"
    assert "Nie można przeanalizować struktury JSON" in checks["qpdf JSON"].details
    assert checks["qpdf AcroForm"].status == "OK"


def test_analyze_pdf_skips_qpdf_checks_when_qpdf_is_missing(tmp_path, monkeypatch):
    sample = tmp_path / "sample.pdf"
    sample.write_bytes(b"%PDF-1.4\n")
    monkeypatch.setattr(engine, "PDFID", tmp_path / "missing_pdfid.py")
    monkeypatch.setattr(engine.shutil, "which", lambda _name: None)
    monkeypatch.setattr(engine, "_run", lambda *args, **kwargs: pytest.fail("Nie oczekiwano uruchomienia narzędzia"))

    report = analyze_pdf(sample)
    checks = {check.name: check for check in report.checks}

    for name in ("qpdf", "qpdf JSON", "qpdf AcroForm"):
        assert checks[name].status == "SKIPPED"
        assert "Nie znaleziono qpdf" in checks[name].details


def test_analyze_pdf_reports_qpdf_launch_error_after_discovery(tmp_path, monkeypatch):
    sample = tmp_path / "sample.pdf"
    sample.write_bytes(b"%PDF-1.4\n")
    missing_qpdf = tmp_path / "qpdf-that-does-not-exist"
    monkeypatch.setattr(engine, "PDFID", tmp_path / "missing_pdfid.py")
    monkeypatch.setattr(
        engine.shutil, "which",
        lambda name: str(missing_qpdf) if name == "qpdf" else None,
    )

    report = analyze_pdf(sample)
    checks = {check.name: check for check in report.checks}

    for name in ("qpdf", "qpdf JSON", "qpdf AcroForm"):
        assert checks[name].status == "ERROR"
        assert "Nie można uruchomić narzędzia" in checks[name].details


@pytest.mark.parametrize(("return_code", "expected_status"), [(2, "ERROR"), (3, "WARNING")])
def test_analyze_pdf_preserves_qpdf_check_exit_status(tmp_path, monkeypatch, return_code, expected_status):
    sample = tmp_path / "sample.pdf"
    sample.write_bytes(b"%PDF-1.4\n")
    monkeypatch.setattr(engine, "PDFID", tmp_path / "missing_pdfid.py")
    monkeypatch.setattr(engine.shutil, "which", lambda name: "/fake/qpdf" if name == "qpdf" else None)
    monkeypatch.setattr(
        engine.subprocess, "run",
        lambda args, **kwargs: subprocess.CompletedProcess(args, return_code, "qpdf check output", "qpdf diagnostic"),
    )
    run = engine._run

    def fake_run(name, args, timeout=engine.TIMEOUT_SECONDS, max_output_bytes=None):
        if name == "qpdf":
            return run(name, args, timeout=timeout, max_output_bytes=max_output_bytes)
        if name == "qpdf JSON":
            raw = _synthetic_qpdf({
                "trailer": {"value": {"/Root": "1 0 R"}},
                "obj:1 0 R": {"value": {"/Type": "/Catalog"}},
            })
            return CheckResult(name, "OK", raw, 0, tuple(args))
        if name == "qpdf AcroForm":
            return CheckResult(
                name, "OK",
                '{"acroform":{"fields":[],"hasacroform":false,"needappearances":false}}',
                0, tuple(args),
            )
        return CheckResult(name, "OK", "checked", 0, tuple(args))

    monkeypatch.setattr(engine, "_run", fake_run)

    report = analyze_pdf(sample)
    checks = {check.name: check for check in report.checks}

    assert checks["qpdf"].status == expected_status
    assert checks["qpdf"].return_code == return_code
    assert "qpdf check output" in checks["qpdf"].details
    assert checks["qpdf JSON"].status == "OK"
    assert checks["qpdf AcroForm"].status == "OK"


def _analyze_with_qpdf_json_process(tmp_path, monkeypatch, script, json_timeout=None):
    sample = tmp_path / "sample.pdf"
    sample.write_bytes(b"%PDF-1.4\n")
    monkeypatch.setattr(engine, "PDFID", tmp_path / "missing_pdfid.py")
    monkeypatch.setattr(engine.shutil, "which", lambda name: "/fake/qpdf" if name == "qpdf" else None)
    run = engine._run

    def fake_run(name, args, timeout=engine.TIMEOUT_SECONDS, max_output_bytes=None):
        if name == "qpdf JSON":
            return run(
                name, [sys.executable, "-c", script],
                timeout=json_timeout if json_timeout is not None else timeout,
                max_output_bytes=max_output_bytes,
            )
        if name == "qpdf AcroForm":
            return CheckResult(
                name, "OK",
                '{"acroform":{"fields":[],"hasacroform":false,"needappearances":false}}',
                0, tuple(args),
            )
        return CheckResult(name, "OK", "checked", 0, tuple(args))

    monkeypatch.setattr(engine, "_run", fake_run)
    return analyze_pdf(sample)


def test_analyze_pdf_reports_qpdf_json_timeout_and_continues_acroform(tmp_path, monkeypatch):
    report = _analyze_with_qpdf_json_process(
        tmp_path, monkeypatch, "import time; time.sleep(2)", json_timeout=0.1,
    )
    checks = {check.name: check for check in report.checks}

    assert checks["qpdf JSON"].status == "ERROR"
    assert "limit czasu" in checks["qpdf JSON"].details
    assert checks["qpdf AcroForm"].status == "OK"


def test_analyze_pdf_reports_qpdf_json_output_limit_and_continues_acroform(tmp_path, monkeypatch):
    report = _analyze_with_qpdf_json_process(
        tmp_path, monkeypatch,
        "import sys; sys.stdout.write('x' * (16 * 1024 * 1024 + 1))",
    )
    checks = {check.name: check for check in report.checks}

    assert checks["qpdf JSON"].status == "ERROR"
    assert "przekroczył limit 16777216 bajtów" in checks["qpdf JSON"].details
    assert checks["qpdf AcroForm"].status == "OK"


def test_analyze_pdf_reports_nonzero_qpdf_json_exit_and_continues_acroform(tmp_path, monkeypatch):
    report = _analyze_with_qpdf_json_process(
        tmp_path, monkeypatch,
        "import sys; sys.stderr.write('qpdf JSON failed'); sys.exit(2)",
    )
    checks = {check.name: check for check in report.checks}

    assert checks["qpdf JSON"].status == "ERROR"
    assert checks["qpdf JSON"].return_code == 2
    assert "qpdf JSON failed" in checks["qpdf JSON"].details
    assert checks["qpdf AcroForm"].status == "OK"


def test_pdfid_indicators_are_contextual_information():
    result = _pdfid_result("PDFiD 0.2.10\n/JavaScript 1\n/OpenAction 1\n/Launch 0")
    assert result.status == "INFO"
    assert "/JavaScript=1" in result.details
    assert "nie potwierdza wykonania kodu" in result.details


def test_pdfid_zero_counters_are_not_findings():
    result = _pdfid_result("PDFiD 0.2.10\n/JavaScript 0\n/JS 0\n/Launch 0")
    assert result.status == "OK"


def test_pdfid_comment_marker_sample_is_info_not_confirmed_malware():
    sample = SAMPLES / "03_marker_comment_only.pdf"
    output = subprocess.run(
        [sys.executable, str(PDFID), str(sample)],
        capture_output=True, text=True, timeout=10, check=True, shell=False,
    ).stdout
    result = _pdfid_result(output)
    assert result.status == "INFO"
    assert "/Launch=1" in result.details


@pytest.mark.parametrize(("return_code", "expected_status"), [(0, "OK"), (1, "FOUND"), (2, "ERROR"), (7, "ERROR")])
def test_clamav_exit_codes_are_classified_correctly(return_code: int, expected_status: str):
    raw = CheckResult("ClamAV", "OK" if return_code == 0 else "ERROR", "wynik testowy", return_code, ("clamscan",))
    result = _clamav_result(raw)
    assert result.status == expected_status
    assert result.return_code == return_code


def test_clamav_timeout_or_launch_error_remains_error():
    result = _clamav_result(CheckResult("ClamAV", "ERROR", "timeout"))
    assert result.status == "ERROR"


def test_finding_model_keeps_evidence_and_location_explicit():
    finding = Finding("FIND-0001", "JavaScript", "suspicious", "ObjectAnalyzer", "Akcja JavaScript.", "high", "obiekt 12 0 R", "/S /JavaScript", ["Nie oceniono zachowania."])
    report = AnalysisReport("sample.pdf", "abc123", [], [finding])
    assert report.findings == 1
    assert report.observations[0].location == "obiekt 12 0 R"


def test_informational_observations_do_not_inflate_attention_count():
    observation = Finding("PDF-OPENACTION-VIEW", "OpenAction", "informational", "qpdf JSON", "Widok strony.", "high", "obiekt 1 0 R", "/Fit", [])
    report = AnalysisReport("sample.pdf", "abc123", [], [observation])
    assert report.findings == 0
    assert len(report.observations) == 1


def test_valid_controlled_sample_has_empty_javascript_tree_and_view_openaction():
    completed = qpdf_json(SAMPLES / "01_valid_controlled.pdf")
    assert completed.returncode == 0
    findings = analyze_qpdf_json(completed.stdout)
    by_id = {item.finding_id: item for item in findings}
    assert by_id["PDF-OPENACTION-VIEW"].evidence == "/OpenAction 3 0 R, /Fit"
    assert by_id["PDF-JAVASCRIPT-NAME-TREE-EMPTY"].evidence == '"/Names": []'
    assert all(item.classification == "informational" for item in findings)


def test_truncated_sample_is_rejected_by_qpdf_and_not_parsed():
    completed = qpdf_json(SAMPLES / "02_truncated.pdf")
    assert completed.returncode != 0
    assert completed.stdout.strip() == ""


def test_marker_comment_only_sample_has_no_structural_active_markers():
    sample = SAMPLES / "03_marker_comment_only.pdf"
    pdfid_output = subprocess.run([sys.executable, str(PDFID), str(sample)], capture_output=True, text=True, timeout=10, check=True, shell=False).stdout
    assert _pdfid_result(pdfid_output).status == "INFO"
    completed = qpdf_json(sample)
    assert completed.returncode == 0
    findings = analyze_qpdf_json(completed.stdout)
    assert {item.finding_id for item in findings} == {"PDF-OPENACTION-VIEW", "PDF-JAVASCRIPT-NAME-TREE-EMPTY"}
    assert all(item.classification == "informational" for item in findings)


def test_analyzes_controlled_sample():
    pdf = ROOT / "lab02" / "lab02_controlled.pdf"
    report = analyze_pdf(pdf)
    assert report.sha256 == hashlib.sha256(pdf.read_bytes()).hexdigest()
    assert {check.name for check in report.checks} == {"PDFiD", "qpdf", "qpdf JSON", "qpdf AcroForm", "pdfinfo", "ClamAV"}
    assert next(check for check in report.checks if check.name == "PDFiD").status == "INFO"
    assert next(check for check in report.checks if check.name == "qpdf JSON").status == "OK"
    assert next(check for check in report.checks if check.name == "qpdf AcroForm").status == "OK"
    assert {item.finding_id for item in report.observations} == {"PDF-OPENACTION-VIEW", "PDF-JAVASCRIPT-NAME-TREE-EMPTY"}


@pytest.mark.parametrize("sample_name", [
    "01_valid_controlled.pdf",
    "03_marker_comment_only.pdf",
    "04_javascript_name_tree_kids.pdf",
])
def test_qpdf_json_and_acroform_are_independent_on_controlled_samples(sample_name):
    report = analyze_pdf(SAMPLES / sample_name)
    checks = {item.name: item for item in report.checks}
    assert checks["qpdf JSON"].status == "OK"
    assert checks["qpdf AcroForm"].status == "OK"


def _write_orphan_signature_pdf(path: Path) -> None:
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << >> /Annots [4 0 R] >>",
        b"<< /Type /Annot /Subtype /Widget /FT /Sig /T (Signature1) /P 3 0 R /V 5 0 R >>",
        b"<< /Type /Sig /Filter /Adobe.PPKLite /SubFilter /adbe.pkcs7.detached /Contents <00> /ByteRange [0 0 0 0] >>",
    ]
    parts = [b"%PDF-1.4\n"]
    offsets = [0]
    for object_id, body in enumerate(objects, start=1):
        offsets.append(sum(map(len, parts)))
        parts.append(f"{object_id} 0 obj\n".encode() + body + b"\nendobj\n")

    xref_offset = sum(map(len, parts))
    parts.append(f"xref\n0 {len(objects) + 1}\n".encode())
    parts.append(b"0000000000 65535 f \n")
    parts.extend(f"{offset:010d} 00000 n \n".encode() for offset in offsets[1:])
    parts.append((
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF\n"
    ).encode())
    path.write_bytes(b"".join(parts))


def test_orphan_signature_widget_keeps_object_json_and_reports_acroform_error(tmp_path):
    target = tmp_path / "orphan_signature_widget.pdf"
    _write_orphan_signature_pdf(target)
    original_hash = hashlib.sha256(target.read_bytes()).hexdigest()
    report = analyze_pdf(target)
    checks = {item.name: item for item in report.checks}
    assert checks["qpdf"].status == "OK"
    assert checks["qpdf JSON"].status == "OK"
    assert checks["qpdf AcroForm"].status == "ERROR"
    assert report.assessment.confidence == "low"
    assert hashlib.sha256(target.read_bytes()).hexdigest() == original_hash


def _synthetic_qpdf(objects: dict) -> str:
    import json
    return json.dumps({"qpdf": [ {"jsonversion": 2}, objects ]})


def test_resolves_indirect_openaction_and_classifies_javascript():
    raw = _synthetic_qpdf({
        "trailer": {"value": {"/Root": "1 0 R"}},
        "obj:1 0 R": {"value": {"/Type": "/Catalog", "/OpenAction": "2 0 R"}},
        "obj:2 0 R": {"value": {"/S": "/JavaScript", "/JS": "4 0 R"}},
        "obj:4 0 R": {"value": "stream data omitted"},
    })
    findings = analyze_qpdf_json(raw)
    item = next(f for f in findings if f.finding_id == "PDF-OPENACTION-JAVASCRIPT")
    assert item.classification == "suspicious"
    assert "2 0 R" in item.location
    assert "/S /JavaScript" in item.evidence


def test_resolves_aa_launch_and_prevents_next_reference_cycle():
    raw = _synthetic_qpdf({
        "trailer": {"value": {"/Root": "1 0 R"}},
        "obj:1 0 R": {"value": {"/Type": "/Catalog", "/AA": "2 0 R"}},
        "obj:2 0 R": {"value": {"/O": "3 0 R"}},
        "obj:3 0 R": {"value": {"/S": "/Launch", "/Next": "4 0 R"}},
        "obj:4 0 R": {"value": {"/S": "/JavaScript", "/Next": "3 0 R"}},
    })
    findings = analyze_qpdf_json(raw)
    ids = [f.finding_id for f in findings]
    assert "PDF-ACTION-LAUNCH" in ids
    assert "PDF-ACTION-JAVASCRIPT" in ids
    assert "PDF-ACTION-DEPTH-LIMIT" not in ids


@pytest.mark.parametrize(("subtype", "expected_id"), [
    ("/SubmitForm", "PDF-ACTION-SUBMITFORM"),
    ("/ImportData", "PDF-ACTION-IMPORTDATA"),
    ("/Rendition", "PDF-ACTION-RENDITION"),
    ("/URI", "PDF-ACTION-URI"),
    ("/GoToR", "PDF-ACTION-GOTOR"),
    ("/GoToE", "PDF-ACTION-GOTOE"),
])
def test_context_dependent_pdf_actions_are_reported_without_default_suspicion(subtype, expected_id):
    raw = _synthetic_qpdf({
        "trailer": {"value": {"/Root": "1 0 R"}},
        "obj:1 0 R": {"value": {"/Type": "/Catalog", "/OpenAction": "2 0 R"}},
        "obj:2 0 R": {"value": {"/S": subtype, "/F": "example"}},
    })
    findings = analyze_qpdf_json(raw)
    item = next(f for f in findings if f.finding_id == expected_id)
    assert item.classification == "informational"
    assert item.source == "qpdf JSON"
    assert item.evidence and subtype in item.evidence


def test_reports_unresolved_action_reference():
    raw = _synthetic_qpdf({
        "trailer": {"value": {"/Root": "1 0 R"}},
        "obj:1 0 R": {"value": {"/Type": "/Catalog", "/OpenAction": "99 0 R"}},
    })
    findings = analyze_qpdf_json(raw)
    assert any(f.finding_id == "PDF-ACTION-UNRESOLVED-REFERENCE" for f in findings)


def test_reports_malformed_javascript_name_tree():
    raw = _synthetic_qpdf({
        "trailer": {"value": {"/Root": "1 0 R"}},
        "obj:1 0 R": {"value": {"/Type": "/Catalog", "/Names": "2 0 R"}},
        "obj:2 0 R": {"value": {"/JavaScript": "3 0 R"}},
        "obj:3 0 R": {"value": {"/Names": ["only-one-entry"]}},
    })
    findings = analyze_qpdf_json(raw)
    assert any(f.finding_id == "PDF-JAVASCRIPT-NAME-TREE-MALFORMED" for f in findings)


def test_qpdf_json_output_limit_terminates_chatty_process():
    from pdf_analysis_center.analysis.engine import _run
    result = _run(
        "limited", [sys.executable, "-c", "print('x' * 100000)"],
        timeout=5, max_output_bytes=1024,
    )
    assert result.status == "ERROR"
    assert "przekroczył limit" in result.details


def test_javascript_name_tree_entry_is_flagged_even_when_target_is_stream():
    raw = _synthetic_qpdf({
        "trailer": {"value": {"/Root": "1 0 R"}},
        "obj:1 0 R": {"value": {"/Type": "/Catalog", "/Names": "2 0 R"}},
        "obj:2 0 R": {"value": {"/JavaScript": "3 0 R"}},
        "obj:3 0 R": {"value": {"/Names": ["sample", "4 0 R"]}},
        "obj:4 0 R": {"value": {"/Length": 12}},
    })
    findings = analyze_qpdf_json(raw)
    item = next(f for f in findings if f.finding_id == "PDF-JAVASCRIPT-NAME-ENTRY-1")
    assert item.classification == "suspicious"
    assert "resolved_ref='4 0 R'" in item.evidence


def test_scans_additional_actions_on_non_catalog_objects():
    raw = _synthetic_qpdf({
        "trailer": {"value": {"/Root": "1 0 R"}},
        "obj:1 0 R": {"value": {"/Type": "/Catalog"}},
        "obj:8 0 R": {"value": {"/Type": "/Page", "/AA": "9 0 R"}},
        "obj:9 0 R": {"value": {"/C": "10 0 R"}},
        "obj:10 0 R": {"value": {"/S": "/JavaScript"}},
    })
    findings = analyze_qpdf_json(raw)
    item = next(f for f in findings if f.finding_id == "PDF-ACTION-JAVASCRIPT")
    assert "obiekt 8 0 R" in item.location


def test_recursively_scans_javascript_name_tree_kids_chain():
    raw = _synthetic_qpdf({
        "trailer": {"value": {"/Root": "1 0 R"}},
        "obj:1 0 R": {"value": {"/Type": "/Catalog", "/Names": "2 0 R"}},
        "obj:2 0 R": {"value": {"/JavaScript": "3 0 R"}},
        "obj:3 0 R": {"value": {"/Kids": ["4 0 R"]}},
        "obj:4 0 R": {"value": {"/Kids": ["5 0 R"]}},
        "obj:5 0 R": {"value": {"/Names": ["payload", "6 0 R"]}},
        "obj:6 0 R": {"value": {"stream": "omitted"}},
    })
    findings = analyze_qpdf_json(raw)
    entry = next(f for f in findings if f.finding_id == "PDF-JAVASCRIPT-NAME-ENTRY-1")
    assert entry.classification == "suspicious"
    assert entry.location == "obiekt 5 0 R"
    assert "resolved_ref='6 0 R'" in entry.evidence


def test_name_tree_kids_malformed_type_is_reported():
    raw = _synthetic_qpdf({
        "trailer": {"value": {"/Root": "1 0 R"}},
        "obj:1 0 R": {"value": {"/Type": "/Catalog", "/Names": "2 0 R"}},
        "obj:2 0 R": {"value": {"/JavaScript": "3 0 R"}},
        "obj:3 0 R": {"value": {"/Kids": "not-an-array"}},
    })
    findings = analyze_qpdf_json(raw)
    assert any(f.finding_id == "PDF-JAVASCRIPT-NAME-TREE-MALFORMED" for f in findings)


def test_name_tree_kids_unresolved_child_is_reported():
    raw = _synthetic_qpdf({
        "trailer": {"value": {"/Root": "1 0 R"}},
        "obj:1 0 R": {"value": {"/Type": "/Catalog", "/Names": "2 0 R"}},
        "obj:2 0 R": {"value": {"/JavaScript": "3 0 R"}},
        "obj:3 0 R": {"value": {"/Kids": ["99 0 R"]}},
    })
    findings = analyze_qpdf_json(raw)
    item = next(f for f in findings if f.finding_id == "PDF-JAVASCRIPT-NAME-TREE-UNRESOLVED")
    assert "/Kids[0] -> 99 0 R" in item.evidence


def test_name_tree_shared_child_is_scanned_only_once():
    raw = _synthetic_qpdf({
        "trailer": {"value": {"/Root": "1 0 R"}},
        "obj:1 0 R": {"value": {"/Type": "/Catalog", "/Names": "2 0 R"}},
        "obj:2 0 R": {"value": {"/JavaScript": "3 0 R"}},
        "obj:3 0 R": {"value": {"/Kids": ["4 0 R", "4 0 R"]}},
        "obj:4 0 R": {"value": {"/Names": ["shared", "5 0 R"]}},
        "obj:5 0 R": {"value": {"stream": "omitted"}},
    })
    findings = analyze_qpdf_json(raw)
    entries = [f for f in findings if f.finding_id == "PDF-JAVASCRIPT-NAME-ENTRY-1"]
    assert len(entries) == 1


def test_name_tree_cycle_is_stopped_without_recursion_error():
    raw = _synthetic_qpdf({
        "trailer": {"value": {"/Root": "1 0 R"}},
        "obj:1 0 R": {"value": {"/Type": "/Catalog", "/Names": "2 0 R"}},
        "obj:2 0 R": {"value": {"/JavaScript": "3 0 R"}},
        "obj:3 0 R": {"value": {"/Kids": ["4 0 R"]}},
        "obj:4 0 R": {"value": {"/Kids": ["3 0 R"]}},
    })
    findings = analyze_qpdf_json(raw)
    assert not any(f.finding_id == "PDF-JAVASCRIPT-NAME-TREE-DEPTH-LIMIT" for f in findings)



def test_real_kids_javascript_sample_resolves_stream_without_false_unresolved_reference():
    sample = SAMPLES / "04_javascript_name_tree_kids.pdf"
    report = analyze_pdf(sample)
    assert report.errors == 0
    entry = next(f for f in report.observations if f.finding_id == "PDF-JAVASCRIPT-NAME-ENTRY-1")
    assert entry.classification == "suspicious"
    assert entry.location == "obiekt 3 0 R"
    assert "resolved_ref='4 0 R'" in entry.evidence
    assert not any(f.finding_id == "PDF-ACTION-UNRESOLVED-REFERENCE" for f in report.observations)


def test_qpdf_streaming_runner_closes_after_timeout():
    from pdf_analysis_center.analysis.engine import _run
    result = _run(
        "timeout", [sys.executable, "-c", "import time; time.sleep(2)"],
        timeout=0.1, max_output_bytes=1024,
    )
    assert result.status == "ERROR"
    assert "limit czasu" in result.details


def test_qpdf_streaming_runner_closes_after_output_limit():
    from pdf_analysis_center.analysis.engine import _run
    result = _run(
        "limited", [sys.executable, "-c", "import sys; sys.stdout.write('x' * 100000); sys.stderr.write('y' * 100000)"],
        timeout=5, max_output_bytes=1024,
    )
    assert result.status == "ERROR"
    assert "przekroczył limit" in result.details



def test_rejects_malformed_qpdf_trailer_and_object_table_shapes():
    import pytest

    malformed = [
        '{"qpdf":[{"jsonversion":2},{"trailer":{"value":[]}}]}',
        '{"qpdf":[{"jsonversion":2},[]]}',
        '{"qpdf":[{"jsonversion":2},{"trailer":[],"obj:1 0 R":{"value":{"/Type":"/Catalog"}}}]}',
    ]
    for raw in malformed:
        with pytest.raises(ValueError):
            analyze_qpdf_json(raw)


def test_name_tree_deep_chain_hits_guard_without_recursion_error():
    objects = {
        "trailer": {"value": {"/Root": "1 0 R"}},
        "obj:1 0 R": {"value": {"/Type": "/Catalog", "/Names": "2 0 R"}},
        "obj:2 0 R": {"value": {"/JavaScript": "3 0 R"}},
    }
    for index in range(3, 90):
        objects[f"obj:{index} 0 R"] = {"value": {"/Kids": [f"{index + 1} 0 R"]}}
    objects["obj:90 0 R"] = {"value": {"/Names": []}}
    findings = analyze_qpdf_json(_synthetic_qpdf(objects))
    limits = [f for f in findings if f.finding_id == "PDF-JAVASCRIPT-NAME-TREE-DEPTH-LIMIT"]
    assert len(limits) == 1


def test_name_tree_inline_child_dictionary_is_scanned():
    raw = _synthetic_qpdf({
        "trailer": {"value": {"/Root": "1 0 R"}},
        "obj:1 0 R": {"value": {"/Type": "/Catalog", "/Names": "2 0 R"}},
        "obj:2 0 R": {"value": {"/JavaScript": "3 0 R"}},
        "obj:3 0 R": {"value": {"/Kids": [{"/Names": ["inline", "4 0 R"]}]}},
        "obj:4 0 R": {"stream": "omitted"},
    })
    findings = analyze_qpdf_json(raw)
    assert any(f.finding_id == "PDF-JAVASCRIPT-NAME-ENTRY-1" for f in findings)


def test_repeated_additional_action_reference_is_deduplicated():
    raw = _synthetic_qpdf({
        "trailer": {"value": {"/Root": "1 0 R"}},
        "obj:1 0 R": {"value": {"/Type": "/Catalog", "/AA": "2 0 R"}},
        "obj:2 0 R": {"value": {"/O": "3 0 R", "/C": "3 0 R"}},
        "obj:3 0 R": {"value": {"/S": "/Launch"}},
    })
    findings = analyze_qpdf_json(raw)
    launches = [f for f in findings if f.finding_id == "PDF-ACTION-LAUNCH"]
    assert len(launches) == 1



def test_rejects_excessively_nested_json_without_leaking_recursion_error():
    import pytest

    raw = '{"qpdf":[{"jsonversion":2},{"trailer":{"value":{"/Root":"1 0 R"}},"obj:1 0 R":{"value":{"/Type":"/Catalog","/Names":' + '[' * 20000 + '0' + ']' * 20000 + '}}}]}'
    with pytest.raises(ValueError):
        analyze_qpdf_json(raw)


def test_name_tree_caps_number_of_reported_entries():
    objects = {
        "trailer": {"value": {"/Root": "1 0 R"}},
        "obj:1 0 R": {"value": {"/Type": "/Catalog", "/Names": "2 0 R"}},
        "obj:2 0 R": {"value": {"/JavaScript": "3 0 R"}},
        "obj:3 0 R": {"value": {"/Names": [item for i in range(10001) for item in (f"name-{i}", "4 0 R")]}},
        "obj:4 0 R": {"stream": "omitted"},
    }
    findings = analyze_qpdf_json(_synthetic_qpdf(objects))
    entries = [f for f in findings if f.finding_id.startswith("PDF-JAVASCRIPT-NAME-ENTRY-") and f.finding_id != "PDF-JAVASCRIPT-NAME-ENTRY-LIMIT"]
    assert len(entries) == 10000
    assert any(f.finding_id == "PDF-JAVASCRIPT-NAME-ENTRY-LIMIT" for f in findings)


def _complete_threat_checks():
    return [
        CheckResult("PDFiD", "INFO", "completed"),
        CheckResult("qpdf", "OK", "checked"),
        CheckResult("qpdf JSON", "OK", "parsed"),
        CheckResult("qpdf AcroForm", "OK", "parsed"),
        CheckResult("pdfinfo", "OK", "read"),
        CheckResult("ClamAV", "OK", "no detection"),
    ]


def test_threat_assessment_does_not_treat_name_tree_entry_as_confirmed_execution():
    from pdf_analysis_center.analysis.threat import assess_threat
    checks = _complete_threat_checks()
    item = Finding("PDF-JAVASCRIPT-NAME-ENTRY-1", "JavaScript", "suspicious", "qpdf JSON", "Wpis JavaScript", "high", "obiekt 3 0 R", "target=4 0 R", ["Treść strumienia pominięta"])
    result = assess_threat(checks, [item])
    assert result.severity == "medium"
    assert result.confidence == "high"
    assert any("nie dowodzi" in reason or "treść strumienia" in reason for reason in result.rationale)
    assert "PDF-JAVASCRIPT-NAME-ENTRY-1" in result.evidence_ids


def test_threat_assessment_correlates_javascript_and_launch_without_double_counting():
    from pdf_analysis_center.analysis.threat import assess_threat
    checks = _complete_threat_checks()
    js = Finding("PDF-ACTION-JAVASCRIPT", "JavaScript", "suspicious", "qpdf JSON", "JS action", "high", "obiekt 2 0 R", "/S /JavaScript", [])
    launch = Finding("PDF-ACTION-LAUNCH", "Launch", "suspicious", "qpdf JSON", "Launch action", "high", "obiekt 3 0 R", "/S /Launch", [])
    result = assess_threat(checks, [js, launch, js])
    assert result.severity == "high"
    assert result.evidence_ids == ("PDF-ACTION-JAVASCRIPT", "PDF-ACTION-LAUNCH")
    assert result.confidence == "high"


def test_threat_assessment_lowers_confidence_when_a_check_is_incomplete():
    from pdf_analysis_center.analysis.threat import assess_threat
    checks = _complete_threat_checks() + [CheckResult("ClamAV", "ERROR", "timeout")]
    item = Finding("PDF-ACTION-LAUNCH", "Launch", "suspicious", "qpdf JSON", "Launch action", "high", "obiekt 3 0 R", "/S /Launch", [])
    result = assess_threat(checks, [item])
    assert result.severity == "high"
    assert result.confidence == "low"
    assert any("niepełny" in reason for reason in result.rationale)
    assert any("niekompletna" in limitation for limitation in result.limitations)


def test_acroform_error_lowers_confidence_without_increasing_severity():
    from pdf_analysis_center.analysis.threat import assess_threat
    checks = _complete_threat_checks()
    checks = [
        CheckResult(item.name, "ERROR", "acroform parse failed")
        if item.name == "qpdf AcroForm" else item
        for item in checks
    ]
    result = assess_threat(checks, [])
    assert result.severity == "informational"
    assert result.confidence == "low"
    assert any("qpdf AcroForm" in reason for reason in result.rationale)


def test_threat_assessment_no_indicators_is_not_a_clean_verdict():
    from pdf_analysis_center.analysis.threat import assess_threat
    checks = _complete_threat_checks()
    result = assess_threat(checks, [])
    assert result.severity == "informational"
    assert result.confidence == "medium"
    assert any("ograniczenia" in reason for reason in result.rationale)
    assert any("nie jest werdyktem malware" in limitation for limitation in result.limitations)


def test_threat_assessment_requires_every_check_for_high_confidence():
    from pdf_analysis_center.analysis.threat import assess_threat
    item = Finding("PDF-ACTION-LAUNCH", "Launch", "suspicious", "qpdf JSON", "Launch action", "high", "obiekt 3 0 R", "/S /Launch", [])
    result = assess_threat([CheckResult("qpdf JSON", "OK", "parsed")], [item])
    assert result.severity == "high"
    assert result.confidence == "low"
    assert any("Brakujące kontrole" in reason for reason in result.rationale)


def test_threat_assessment_rejects_duplicate_required_check():
    from pdf_analysis_center.analysis.threat import assess_threat
    checks = _complete_threat_checks() + [CheckResult("pdfinfo", "OK", "duplicate")]
    result = assess_threat(checks, [])
    assert result.confidence == "low"
    assert any("Powtórzone kontrole: pdfinfo" in reason for reason in result.rationale)
