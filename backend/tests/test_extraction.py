"""Extraction contracts using small, synthetic fixtures; no held-out evaluation cases."""

import hashlib
import json
import subprocess
import sys
from io import BytesIO
from pathlib import Path

import pytest
from pydantic import ValidationError
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject, NumberObject

from app.extraction import SourceIdentity, preview_file
from app.extraction import parsers as parser_module
from app.extraction import preview as preview_module
from app.extraction.models import MAX_INPUT_BYTES, ExtractionReport, TextUnit
from app.extraction.parsers import extract_bytes

FIXTURES = Path(__file__).parent / "fixtures" / "extraction"


@pytest.fixture
def source():
    return SourceIdentity(
        source_key="FIXTURE-001",
        version_label="0.1",
        title="Synthetic parser fixture",
        corpus_mode="demo",
        source_uri="https://ccri.example/overview",
    )


def pdf_bytes(pages=("First page", "Second page"), *, encrypted=False, image=False):
    """Generate a real PDF with deterministic page text and a reserved example font."""
    writer = PdfWriter()
    font = writer._add_object(
        DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }
        )
    )
    for text in pages:
        page = writer.add_blank_page(width=600, height=800)
        page[NameObject("/Resources")] = DictionaryObject(
            {
                NameObject("/Font"): DictionaryObject({NameObject("/F1"): font}),
            }
        )
        if text:
            stream = DecodedStreamObject()
            stream.set_data(f"BT /F1 12 Tf 30 750 Td ({text}) Tj ET".encode("ascii"))
            page[NameObject("/Contents")] = writer._add_object(stream)
        if image:
            stream = DecodedStreamObject()
            stream.set_data(b"\xff\xff\xff")
            stream.update(
                {
                    NameObject("/Type"): NameObject("/XObject"),
                    NameObject("/Subtype"): NameObject("/Image"),
                    NameObject("/Width"): NumberObject(1),
                    NameObject("/Height"): NumberObject(1),
                    NameObject("/ColorSpace"): NameObject("/DeviceRGB"),
                    NameObject("/BitsPerComponent"): NumberObject(8),
                }
            )
            page["/Resources"][NameObject("/XObject")] = DictionaryObject(
                {
                    NameObject("/Image1"): writer._add_object(stream),
                }
            )
            content = DecodedStreamObject()
            content.set_data(b"q 10 0 0 10 0 0 cm /Image1 Do Q")
            page[NameObject("/Contents")] = writer._add_object(content)
    if encrypted:
        writer.encrypt("fixture-password")
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def test_pdf_preview_preserves_source_hash_page_order_and_locations(tmp_path, source):
    data = pdf_bytes()
    path = tmp_path / "source.pdf"
    path.write_bytes(data)
    report = preview_file(path, "pdf", source)
    assert report.status == "extracted"
    assert report.source == source
    assert report.content_sha256 == hashlib.sha256(data).hexdigest()
    assert [unit.text for unit in report.units] == ["First page", "Second page"]
    assert [unit.page_number for unit in report.units] == [1, 2]
    assert report.units[1].citation_location == "https://ccri.example/overview#page=2"
    assert report.publication_status == "unpublished"


def test_html_preserves_order_inline_text_lists_and_real_anchors(tmp_path, source):
    report = preview_file(FIXTURES / "centre.html", "html", source)
    assert report.status == "extracted"
    assert [unit.heading_path for unit in report.units] == [
        [],
        ["Synthetic research centre"],
        ["Synthetic research centre", "Research themes"],
        ["Synthetic research centre", "Contact"],
    ]
    assert "Fictional demonstration content" in report.units[0].text
    assert "We study reliable systems & language." in report.units[1].text
    assert report.units[2].text.splitlines() == [
        "Research themes",
        "",
        "Vision",
        "",
        "Language tools",
    ]
    assert report.units[1].url.endswith("#overview")
    assert report.units[2].url.endswith("#themes")
    assert report.units[3].url == source.source_uri  # Do not invent #contact.
    text = "\n".join(unit.text for unit in report.units)
    for excluded in [
        "Navigation links",
        "Footer links",
        "Hidden content",
        "fetch(",
        "Frame content",
    ]:
        assert excluded not in text


def test_html_never_fetches_active_resources(monkeypatch, source):
    import socket

    def denied(*args, **kwargs):
        pytest.fail("HTML parsing attempted a network connection")

    monkeypatch.setattr(socket, "socket", denied)
    report = extract_bytes(
        b'<h1>Safe heading</h1><p>Visible</p><img src="http://127.0.0.1/secret">'
        b'<script src="https://untrusted.example/x.js"></script>'
        b'<iframe src="file:///etc/passwd"></iframe>',
        "html",
        source,
    )
    assert report.status == "extracted"
    assert report.units[0].text == "Safe heading\n\nVisible"


@pytest.mark.parametrize(
    "attrs",
    [
        "hidden",
        'aria-hidden="true"',
        'style="display: none"',
        'style="visibility: hidden"',
    ],
)
def test_html_omits_hidden_subtrees(attrs, source):
    data = f"<main><div {attrs}><p>Private hidden text</p></div><p>Visible</p></main>"
    result = extract_bytes(data.encode(), "html", source)
    assert result.status == "extracted"
    assert result.units[0].text == "Visible"


def test_duplicate_anchors_are_not_used_and_heading_levels_reset(source):
    report = extract_bytes(
        b'<h1 id="same">One</h1><h2>Child</h2><p>A</p><h1 id="same">Two</h1><p>B</p>',
        "html",
        source,
    )
    assert report.units[-1].heading_path == ["Two"]
    assert all(unit.url == source.source_uri for unit in report.units)


def test_tolerates_common_html_missing_end_tags_without_reordering(source):
    report = extract_bytes(b"<h1>Heading</h1><p>First<p>Second", "html", source)
    assert report.status == "extracted"
    assert report.units[0].text.index("First") < report.units[0].text.index("Second")


def test_plain_webpage_text_unicode_and_line_order(source):
    data = "\ufeffResearch café\r\n\r\nFirst\t area\r\nSecond area".encode()
    report = extract_bytes(data, "text", source)
    assert report.status == "extracted"
    assert report.units[0].text == "Research café\n\nFirst area\nSecond area"
    assert report.units[0].url == source.source_uri


@pytest.mark.parametrize(
    ("data", "kind", "code"),
    [
        (b"", "pdf", "EMPTY_INPUT"),
        (b" \n\t", "html", "EMPTY_INPUT"),
        (b"not a PDF", "pdf", "MALFORMED_PDF"),
        (b"%PDF-1.7\nbroken", "pdf", "MALFORMED_PDF"),
        (b"a Word document", "docx", "UNSUPPORTED_FORMAT"),
        (b"Just plain text", "html", "MALFORMED_HTML"),
        (b"<script>bad()</script>", "html", "EMPTY_DOCUMENT"),
        (b"<h1>\xff</h1>", "html", "INVALID_ENCODING"),
        (b"<p>NUL\x00byte</p>", "html", "MALFORMED_TEXT"),
        (b'<?xml version="1.0"?><p>XML</p>', "html", "UNSUPPORTED_MARKUP"),
        (
            b'<!DOCTYPE html [<!ENTITY x SYSTEM "file:///etc/passwd">]><p>&x;</p>',
            "html",
            "UNSUPPORTED_MARKUP",
        ),
    ],
)
def test_failures_are_explicit_unpublished_and_have_no_partial_units(source, data, kind, code):
    report = extract_bytes(data, kind, source)
    assert report.status == "failed"
    assert report.error.code == code
    assert report.error.suggestion
    assert report.units == []
    assert report.publication_status == "unpublished"


@pytest.mark.parametrize(
    ("options", "code"),
    [
        ({"pages": ()}, "EMPTY_DOCUMENT"),
        ({"pages": (None,)}, "NO_EXTRACTABLE_TEXT"),
        ({"pages": (None,), "image": True}, "OCR_REQUIRED"),
        ({"encrypted": True}, "ENCRYPTED_PDF"),
        ({"pages": (None,) * 101}, "LIMIT_EXCEEDED"),
    ],
)
def test_unusable_pdfs(source, options, code):
    report = extract_bytes(pdf_bytes(**options), "pdf", source)
    assert report.status == "failed"
    assert report.error.code == code
    assert report.units == []


def test_mixed_text_and_image_only_pdf_fails_instead_of_returning_partial_text(source):
    text_pdf = PdfWriter(BytesIO(pdf_bytes(pages=("Usable page",))))
    scan = PdfWriter(BytesIO(pdf_bytes(pages=(None,), image=True)))
    text_pdf.add_page(scan.pages[0])
    output = BytesIO()
    text_pdf.write(output)
    report = extract_bytes(output.getvalue(), "pdf", source)
    assert report.error.code == "OCR_REQUIRED"
    assert report.error.page_number == 2
    assert report.units == []


def test_blank_page_preserves_following_pdf_page_number(source):
    report = extract_bytes(pdf_bytes(pages=(None, "Page two")), "pdf", source)
    assert report.status == "extracted"
    assert report.units[0].page_number == 2
    assert report.warnings == ["Page 1 has no extractable text and was omitted."]


@pytest.mark.parametrize("kind", ["html", "text"])
def test_webpage_requires_original_url(source, kind):
    local = source.model_copy(update={"source_uri": "file:///tmp/source.html"})
    report = extract_bytes(b"<p>text</p>", kind, local)
    assert report.error.code == "URL_REQUIRED"


@pytest.mark.parametrize(
    "uri",
    [
        "javascript:alert(1)",
        "https://user:password@ccri.example/",
        "relative/path",
        "https://ccri.example/a\nb",
        "https://ccri.example:bad/",
        "file://server/source.pdf",
    ],
)
def test_unsafe_or_invalid_citation_uris_are_rejected(source, uri):
    with pytest.raises(ValidationError):
        SourceIdentity(**(source.model_dump() | {"source_uri": uri}))


def test_limits_do_not_silently_truncate_text(source):
    report = extract_bytes(b"a" * 1_000_001, "text", source)
    assert report.error.code == "LIMIT_EXCEEDED"
    assert report.units == []


def test_html_limit_does_not_return_partial_sections(source):
    data = b"<h1>Section</h1><p>Content</p>" * 1001
    report = extract_bytes(data, "html", source)
    assert report.error.code == "LIMIT_EXCEEDED"
    assert report.units == []


def test_pdf_decoded_stream_limit(source, monkeypatch):
    monkeypatch.setattr(parser_module, "MAX_PAGE_STREAM_BYTES", 16)
    report = extract_bytes(pdf_bytes(), "pdf", source)
    assert report.error.code == "LIMIT_EXCEEDED"
    assert report.error.page_number == 1
    assert report.units == []


def test_html_table_keeps_cell_order_and_inline_punctuation(source):
    report = extract_bytes(
        b"<h1>Directory</h1><table><tr><th>Name</th><th>Role</th></tr>"
        b"<tr><td>Mira</td><td>Researcher</td></tr></table>"
        b"<p>Apply <strong>now</strong>.</p>",
        "html",
        source,
    )
    text = report.units[0].text
    assert text.index("Name") < text.index("Role") < text.index("Mira") < text.index("Researcher")
    assert "Apply now." in text


def test_missing_and_oversized_files_do_not_start_worker(tmp_path, source, monkeypatch):
    def denied(*args, **kwargs):
        pytest.fail("Worker must not start for unavailable or oversized inputs")

    monkeypatch.setattr(preview_module.subprocess, "run", denied)
    assert preview_file(tmp_path / "missing.pdf", "pdf", source).error.code == "INPUT_UNAVAILABLE"
    path = tmp_path / "large.pdf"
    with path.open("wb") as stream:
        stream.truncate(MAX_INPUT_BYTES + 1)
    assert preview_file(path, "pdf", source).error.code == "LIMIT_EXCEEDED"


def test_worker_timeout_returns_recordable_error(tmp_path, source, monkeypatch):
    path = tmp_path / "document.txt"
    path.write_text("text")

    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired("worker", 20)

    monkeypatch.setattr(preview_module.subprocess, "run", timeout)
    report = preview_file(path, "text", source)
    assert report.error.code == "EXTRACTION_TIMEOUT"
    assert report.content_sha256 == hashlib.sha256(b"text").hexdigest()


@pytest.mark.parametrize("exit_code, stdout", [(1, ""), (0, "not-json")])
def test_worker_crash_or_invalid_response_fails_closed(
    tmp_path, source, monkeypatch, exit_code, stdout
):
    path = tmp_path / "document.txt"
    path.write_text("text")
    monkeypatch.setattr(
        preview_module.subprocess,
        "run",
        lambda *a, **kw: subprocess.CompletedProcess([], exit_code, stdout=stdout),
    )
    assert preview_file(path, "text", source).error.code == "WORKER_FAILED"


@pytest.mark.parametrize("valid", [True, False])
def test_cli_saves_private_preview_or_error_report_without_database(tmp_path, valid):
    path = tmp_path / "source.pdf"
    path.write_bytes(pdf_bytes() if valid else b"%PDF-broken")
    output = tmp_path / "reports" / "preview.json"
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "app.extraction",
            str(path),
            "--format",
            "pdf",
            "--source-key",
            "FIXTURE-001",
            "--version",
            "0.1",
            "--title",
            "Parser fixture",
            "--mode",
            "demo",
            "--output",
            str(output),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == (0 if valid else 1), result.stderr
    report = json.loads(output.read_text())
    assert report["status"] == ("extracted" if valid else "failed")
    assert report["publication_status"] == "unpublished"
    assert report["source"]["source_uri"] == path.as_uri()
    assert json.loads(result.stdout)["error_code"] == (None if valid else "MALFORMED_PDF")
    if not valid:
        assert "fresh PDF" in json.loads(result.stdout)["suggestion"]
        assert json.loads(result.stdout)["error_message"] == report["error"]["message"]
    if sys.platform != "win32":
        assert output.stat().st_mode & 0o777 == 0o600


def test_cli_refuses_to_overwrite_source(tmp_path):
    path = tmp_path / "source.pdf"
    path.write_bytes(b"keep this input")
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "app.extraction",
            str(path),
            "--format",
            "pdf",
            "--source-key",
            "FIXTURE-001",
            "--version",
            "0.1",
            "--title",
            "Parser fixture",
            "--mode",
            "demo",
            "--output",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 2
    assert path.read_bytes() == b"keep this input"


@pytest.mark.parametrize("kind", ["pdf", "html", "text"])
def test_each_detached_unit_preserves_complete_document_provenance(source, kind):
    data = pdf_bytes() if kind == "pdf" else b"<h1>Heading</h1><p>Source content</p>"
    report = extract_bytes(data, kind, source)
    assert report.schema_version == "2"
    for unit in report.units:
        # Future chunks may receive a single unit rather than the report envelope.
        restored = TextUnit.model_validate_json(unit.model_dump_json())
        assert restored.provenance.source == source
        assert restored.provenance.content_sha256 == hashlib.sha256(data).hexdigest()
        assert restored.provenance.input_format == kind
        assert restored.citation_location == unit.citation_location
        assert restored.page_number == unit.page_number
        assert restored.url == unit.url
    assert ExtractionReport.model_validate_json(report.model_dump_json()) == report


def test_pdf_keeps_physical_page_numbers_and_complete_document_identity(source):
    identity = SourceIdentity(
        **(
            source.model_dump()
            | {
                "source_uri": "https://ccri.example/guide.pdf?edition=2027#original-location",
            }
        )
    )
    report = extract_bytes(pdf_bytes(pages=(None, "Page two", None, "Page four")), "pdf", identity)
    assert [unit.ordinal for unit in report.units] == [1, 2]
    assert [unit.page_number for unit in report.units] == [2, 4]
    assert report.units[1].url == "https://ccri.example/guide.pdf?edition=2027#page=4"
    assert report.units[1].provenance.source.source_uri == identity.source_uri


def test_webpage_query_and_real_anchors_survive_without_trusting_canonical_tags(source):
    identity = SourceIdentity(
        **(
            source.model_dump()
            | {
                "source_uri": "https://ccri.example/guide?language=en&edition=2027#original",
            }
        )
    )
    report = extract_bytes(
        b'<html><head><base href="https://other.example/"><link rel="canonical" '
        b'href="https://other.example/"></head><body><h1 id="apply">Apply</h1>'
        b"<p>Use the application guide.</p></body></html>",
        "html",
        identity,
    )
    assert report.status == "extracted"
    assert report.units[0].url == "https://ccri.example/guide?language=en&edition=2027#apply"
    assert report.units[0].provenance.source.source_uri == identity.source_uri
    copied = extract_bytes(b"Application instructions", "text", identity)
    assert copied.units[0].url == identity.source_uri
    assert copied.units[0].citation_location == identity.source_uri


@pytest.mark.parametrize(
    ("field", "replacement"),
    [
        ("source_key", "OTHER-SOURCE"),
        ("version_label", "0.2"),
        ("corpus_mode", "institutional"),
        ("title", "Different document"),
    ],
)
def test_report_rejects_units_belonging_to_another_document_identity(source, field, replacement):
    report = extract_bytes(b"Text content", "text", source).model_dump()
    report["units"][0]["provenance"]["source"][field] = replacement
    with pytest.raises(ValidationError, match="Unit provenance"):
        ExtractionReport.model_validate(report)


def test_report_rejects_another_content_revision_and_detached_units_require_provenance(source):
    report = extract_bytes(b"Text content", "text", source).model_dump()
    report["units"][0]["provenance"]["content_sha256"] = "b" * 64
    with pytest.raises(ValidationError, match="Unit provenance"):
        ExtractionReport.model_validate(report)
    del report["units"][0]["provenance"]
    with pytest.raises(ValidationError):
        TextUnit.model_validate(report["units"][0])


@pytest.mark.parametrize(
    "change",
    [
        {"page_number": None},
        {"page_number": 0},
        {"page_number": -1},
        {"page_number": 1.5},
        {"citation_location": "https://other.example/#page=1"},
        {"url": "https://other.example/#page=1"},
    ],
)
def test_pdf_units_reject_missing_or_inconsistent_page_locations(source, change):
    unit = extract_bytes(pdf_bytes(), "pdf", source).units[0].model_dump()
    with pytest.raises(ValidationError):
        TextUnit.model_validate(unit | change)


def test_webpage_units_reject_mismatched_urls_and_pdf_page_numbers(source):
    unit = extract_bytes(b"<h1>Heading</h1>", "html", source).units[0].model_dump()
    for change in [{"url": None}, {"url": "https://other.example/"}, {"page_number": 1}]:
        with pytest.raises(ValidationError):
            TextUnit.model_validate(unit | change)


@pytest.mark.parametrize(
    "signature",
    [
        b"PK\x03\x04",
        b"\x89PNG\r\n\x1a\n",
        b"\xff\xd8\xff",
        b"GIF89a\x01\x00",
        b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1",
        b"{\\rtf1",
        b"\x7fELF",
    ],
)
@pytest.mark.parametrize("kind", ["pdf", "html", "text"])
def test_known_binary_formats_are_not_silently_treated_as_text(source, signature, kind):
    report = extract_bytes(signature + b"synthetic unsupported file", kind, source)
    assert report.status == "failed"
    assert report.error.code == "UNSUPPORTED_FORMAT"
    assert report.error.suggestion.startswith("Export")
    assert report.units == [] and report.publication_status == "unpublished"


@pytest.mark.parametrize("text", ["\u200b\u200d\ufeff", " \n\t "])
@pytest.mark.parametrize("kind", ["html", "text"])
def test_invisible_only_documents_are_missing_text(source, text, kind):
    content = f"<p>{text}</p>" if kind == "html" else text
    report = extract_bytes(content.encode(), kind, source)
    assert report.status == "failed"
    assert report.error.code in {"EMPTY_INPUT", "EMPTY_DOCUMENT"}
    assert report.error.suggestion
    assert report.units == []


@pytest.mark.parametrize("kind", ["html", "text"])
def test_pdf_syntax_cannot_be_accepted_as_webpage_text(source, kind):
    report = extract_bytes(pdf_bytes(), kind, source)
    assert report.error.code == "FORMAT_MISMATCH"
    assert "Select PDF" in report.error.suggestion
    assert report.units == []


def test_plain_text_can_describe_a_file_signature(source):
    report = extract_bytes(b"GIF89a is an image format.", "text", source)
    assert report.status == "extracted"
    assert report.units[0].text == "GIF89a is an image format."
