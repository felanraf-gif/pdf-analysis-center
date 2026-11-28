from pdf_analysis_center.reporting.html_report import render_html_report


def sample_data():
    return {
        "schema_version": "1.0",
        "application": "PDF Analysis Center",
        "generated_at": "2026-11-21T12:00:00+00:00",
        "file": {
            "name": "próbka.pdf",
            "path": "/home/user/dokumenty/próbka.pdf",
            "sha256": "a" * 64,
        },
        "summary": {"findings": 1, "observations": 1, "errors": 0},
        "assessment": {
            "severity": "high",
            "confidence": "high",
            "rationale": ["Wykryto akcję Launch."],
            "evidence_ids": ["PDF-ACTION-LAUNCH"],
            "limitations": ["Strumienie nie są dekodowane."],
        },
        "checks": [{
            "name": "qpdf",
            "status": "OK",
            "details": "Struktura poprawna",
            "return_code": 0,
        }],
        "observations": [{
            "finding_id": "PDF-ACTION-LAUNCH",
            "category": "Launch",
            "classification": "suspicious",
            "source": "qpdf JSON",
            "interpretation": "Wykryto akcję Launch.",
            "confidence": "high",
            "location": "obiekt 8 0 R",
            "evidence": "/S /Launch",
            "limitations": ["Nie potwierdzono wykonania akcji."],
        }],
    }


def test_renders_html5_document_in_polish():
    html = render_html_report(sample_data())

    assert html.startswith("<!doctype html>")
    assert '<html lang="pl">' in html
    assert '<meta charset="utf-8">' in html
    assert "próbka.pdf" in html
    assert "Wykryto akcję Launch." in html


def test_contains_all_required_report_sections():
    html = render_html_report(sample_data())

    for heading in (
        "Informacje o pliku",
        "Podsumowanie",
        "Ocena wskaźników",
        "Wyniki kontroli",
        "Ustalenia strukturalne",
        "Ograniczenia i zastrzeżenia",
    ):
        assert heading in html


def test_escapes_html_in_file_metadata_and_timestamp():
    data = sample_data()
    data["file"]["name"] = '<img src=x onerror="alert(1)">'
    data["file"]["path"] = '<script>alert("path")</script>'
    data["generated_at"] = '<svg onload="alert(1)">'

    html = render_html_report(data)

    assert '<img src=x onerror="alert(1)">' not in html
    assert '<script>alert("path")</script>' not in html
    assert '<svg onload="alert(1)">' not in html
    assert "&lt;img" in html
    assert "&lt;script&gt;" in html
    assert "&lt;svg" in html


def test_escapes_dynamic_check_values():
    data = sample_data()
    data["checks"][0].update({
        "name": '<script>alert("name")</script>',
        "status": '<img src=x>',
        "details": '<svg onload="x">',
        "return_code": '<b onclick="x">0</b>',
    })

    html = render_html_report(data)

    assert "<script>alert" not in html
    assert "<img src=x>" not in html
    assert "<svg onload" not in html
    assert '<b onclick="x">' not in html
    assert "&lt;script&gt;" in html
    assert "&lt;img" in html


def test_escapes_assessment_values_and_lists():
    data = sample_data()
    data["assessment"]["severity"] = '<script>severity</script>'
    data["assessment"]["rationale"] = ['<img src=x onerror="x">']
    data["assessment"]["evidence_ids"] = ['"><svg onload="x">']
    data["assessment"]["limitations"] = ["<iframe src=evil>"]

    html = render_html_report(data)

    assert "<script>severity</script>" not in html
    assert '<img src=x onerror="x">' not in html
    assert '<svg onload="x">' not in html
    assert "<iframe src=evil>" not in html
    assert "&lt;iframe" in html


def test_escapes_all_observation_fields():
    data = sample_data()
    data["observations"][0] = {
        "finding_id": '<script>id</script>',
        "category": '<img src=x>',
        "classification": '<svg onload="x">',
        "source": '<iframe src=x>',
        "interpretation": '<object data=x>',
        "confidence": '<b onclick="x">high</b>',
        "location": '<a href="javascript:alert(1)">lokalizacja</a>',
        "evidence": '</code><script>alert(1)</script>',
        "limitations": ['<video onerror="x">'],
    }

    html = render_html_report(data)

    for raw in (
        "<script>id</script>", "<img src=x>", '<svg onload="x">',
        "<iframe src=x>", "<object data=x>", '<b onclick="x">',
        '<a href="javascript:alert(1)">', "</code><script>",
        '<video onerror="x">',
    ):
        assert raw not in html


def test_has_no_javascript_or_external_resources():
    html = render_html_report(sample_data())

    assert "<script" not in html.lower()
    assert "javascript:" not in html.lower()
    assert "<link " not in html.lower()
    assert "<iframe" not in html.lower()
    assert "<img " not in html.lower()
    assert "http://" not in html.lower()
    assert "https://" not in html.lower()


def test_handles_empty_collections_and_missing_optional_values():
    data = sample_data()
    data["checks"] = []
    data["observations"] = []
    data["assessment"]["rationale"] = []
    data["assessment"]["evidence_ids"] = []
    data["assessment"]["limitations"] = []
    data["file"]["sha256"] = None

    html = render_html_report(data)

    assert "Brak wyników kontroli" in html
    assert "Nie zarejestrowano ustaleń strukturalnych." in html
    assert "Brak danych" in html
    assert "—" in html


def test_handles_incomplete_report_sections():
    html = render_html_report({})

    assert "<!doctype html>" in html
    assert "PDF Analysis Center" in html
    assert "Brak wyników kontroli" in html
    assert "Nie zarejestrowano ustaleń strukturalnych." in html


def test_escapes_application_and_schema_metadata():
    data = sample_data()
    data["application"] = '<script>app</script>'
    data["schema_version"] = '<b>1.0</b>'

    html = render_html_report(data)

    assert "<script>app</script>" not in html
    assert "<b>1.0</b>" not in html
    assert "&lt;script&gt;" in html
    assert "&lt;b&gt;1.0&lt;/b&gt;" in html
