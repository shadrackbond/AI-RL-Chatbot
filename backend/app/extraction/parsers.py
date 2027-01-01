"""Pure parsers: no URL fetches, script execution, database access or model calls.

Untrusted files must enter through preview_file, which isolates these parsers.
"""

import hashlib
import re
import unicodedata
from io import BytesIO
from urllib.parse import quote, urldefrag, urlsplit

from bs4 import BeautifulSoup, NavigableString, Tag
from pypdf import PdfReader

from app.extraction.models import (
    MAX_INPUT_BYTES,
    MAX_PAGE_STREAM_BYTES,
    MAX_PAGES,
    MAX_TEXT_CHARS,
    MAX_UNITS,
    DocumentProvenance,
    ExtractionFailure,
    ExtractionReport,
    SourceIdentity,
    TextUnit,
)

FORMATS = {"pdf", "html", "text"}
BLOCKS = {
    "address",
    "article",
    "aside",
    "blockquote",
    "br",
    "caption",
    "dd",
    "div",
    "dl",
    "dt",
    "figcaption",
    "figure",
    "header",
    "hr",
    "li",
    "main",
    "ol",
    "p",
    "pre",
    "section",
    "table",
    "td",
    "th",
    "tr",
    "ul",
}
HEADINGS = {f"h{level}" for level in range(1, 7)}


def has_readable_text(text: str) -> bool:
    return any(char.isprintable() and not char.isspace() for char in text)


def _reject_unsupported_binary(data: bytes) -> None:
    # File suffixes and declared formats are not reliable content identification.
    signatures = (
        b"PK\x03\x04",
        b"PK\x05\x06",
        b"PK\x07\x08",
        b"\x89PNG\r\n\x1a\n",
        b"\xff\xd8\xff",
        b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1",
        b"{\\rtf",
        b"\x7fELF",
    )
    gif_binary = data[:6] in {b"GIF87a", b"GIF89a"} and any(byte < 32 for byte in data[6:13])
    if data.startswith(signatures) or gif_binary:
        raise ExtractionFailure(
            "UNSUPPORTED_FORMAT",
            "This file contains an unsupported document, archive or image format.",
        )


def normalize_text(text: str) -> str:
    """Keep paragraph order and Unicode while removing nonprinting control characters."""
    text = unicodedata.normalize("NFC", text).replace("\r\n", "\n").replace("\r", "\n")
    text = "".join(c for c in text if c in "\n\t" or unicodedata.category(c) != "Cc")
    lines = [re.sub(r"[^\S\n]+", " ", line).strip() for line in text.split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def _pdf(data: bytes, provenance: DocumentProvenance) -> tuple[list[TextUnit], list[str]]:
    source = provenance.source
    if not data.startswith(b"%PDF-"):
        raise ExtractionFailure("MALFORMED_PDF", "Input does not have a PDF header.")
    # Strict mode rejects structural errors instead of silently repairing the document.
    reader = PdfReader(BytesIO(data), strict=True)
    if reader.is_encrypted:
        raise ExtractionFailure(
            "ENCRYPTED_PDF", "Encrypted PDFs are unsupported; supply an unlocked copy."
        )
    pages = len(reader.pages)
    if pages == 0:
        raise ExtractionFailure("EMPTY_DOCUMENT", "PDF contains no pages.")
    if pages > MAX_PAGES:
        raise ExtractionFailure("LIMIT_EXCEEDED", f"PDF exceeds the {MAX_PAGES}-page limit.")
    units, warnings = [], []
    total = 0
    for number, page in enumerate(reader.pages, 1):
        contents = page.get_contents()
        if contents is not None and len(contents.get_data()) > MAX_PAGE_STREAM_BYTES:
            raise ExtractionFailure(
                "LIMIT_EXCEEDED", "PDF page content stream is too large.", number
            )
        text = normalize_text(page.extract_text() or "")
        if not has_readable_text(text):
            # Check image references without decoding image bytes. Blank pages are permitted;
            # pages containing image-only content require OCR rather than a partial success.
            resources = page.get("/Resources")
            objects = resources.get_object().get("/XObject", {}) if resources else {}
            if objects:
                raise ExtractionFailure(
                    "OCR_REQUIRED",
                    "A PDF page has graphics but no extractable text; review for OCR.",
                    number,
                )
            warnings.append(f"Page {number} has no extractable text and was omitted.")
            continue
        total += len(text)
        if total > MAX_TEXT_CHARS:
            raise ExtractionFailure("LIMIT_EXCEEDED", "Extracted text exceeds the character limit.")
        units.append(
            TextUnit(
                ordinal=len(units) + 1,
                text=text,
                page_number=number,
                provenance=provenance,
                citation_location=f"{urldefrag(source.source_uri)[0]}#page={number}",
                url=(
                    f"{urldefrag(source.source_uri)[0]}#page={number}"
                    if urlsplit(source.source_uri).scheme in {"http", "https"}
                    else None
                ),
            )
        )
    if not units:
        raise ExtractionFailure(
            "NO_EXTRACTABLE_TEXT", "PDF has no extractable text. Scanned PDFs require OCR."
        )
    return units, warnings


def _decode(data: bytes) -> str:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ExtractionFailure("INVALID_ENCODING", "Text inputs must be UTF-8 encoded.") from None
    if "\x00" in text:
        raise ExtractionFailure("MALFORMED_TEXT", "Text input contains NUL bytes.")
    return text


def _require_url(source: SourceIdentity) -> str:
    if urlsplit(source.source_uri).scheme not in {"http", "https"}:
        raise ExtractionFailure(
            "URL_REQUIRED", "Webpage inputs require their original HTTP(S) URL."
        )
    return urldefrag(source.source_uri)[0]


def _html(data: bytes, provenance: DocumentProvenance) -> tuple[list[TextUnit], list[str]]:
    source = provenance.source
    url = _require_url(source)
    markup = _decode(data)
    if re.search(r"<!ENTITY\b|<!DOCTYPE\s+[^>]*\[|<\?xml\b", markup, re.I):
        raise ExtractionFailure(
            "UNSUPPORTED_MARKUP", "XML and entity declarations are unsupported."
        )
    soup = BeautifulSoup(markup, "html.parser")
    if soup.find() is None:
        raise ExtractionFailure(
            "MALFORMED_HTML", "No HTML elements found; use text format for copied text."
        )
    for tag in list(soup.find_all(True)):
        if tag.decomposed:
            continue
        style = re.sub(r"\s+", "", str(tag.get("style", ""))).lower()
        if (
            tag.name
            in {
                "head",
                "script",
                "style",
                "template",
                "noscript",
                "iframe",
                "object",
                "embed",
                "svg",
                "canvas",
                "nav",
                "footer",
                "input",
                "button",
                "select",
                "textarea",
            }
            or tag.has_attr("hidden")
            or str(tag.get("aria-hidden", "")).lower() == "true"
            or ("display:none" in style or "visibility:hidden" in style)
        ):
            tag.decompose()

    # Only real, unique IDs may become URL fragments; invented heading slugs could miscite.
    id_counts: dict[str, int] = {}
    for tag in soup.find_all(id=True):
        identifier = str(tag["id"])
        id_counts[identifier] = id_counts.get(identifier, 0) + 1
    units: list[TextUnit] = []
    buffer: list[str] = []
    headings: list[tuple[int, str]] = []
    anchor: str | None = None
    total = 0

    def flush() -> None:
        nonlocal buffer, total
        text = normalize_text("".join(buffer))
        buffer = []
        if not has_readable_text(text):
            return
        total += len(text)
        if total > MAX_TEXT_CHARS or len(units) >= MAX_UNITS:
            raise ExtractionFailure("LIMIT_EXCEEDED", "HTML exceeds extraction limits.")
        location = url + (f"#{quote(anchor, safe='')}" if anchor else "")
        path = [title for _, title in headings]
        label = f"section {len(units) + 1}" + (": " + " > ".join(path) if path else "")
        units.append(
            TextUnit(
                ordinal=len(units) + 1,
                text=text,
                provenance=provenance,
                url=location,
                heading_path=path,
                citation_location=f"{location} — {label}",
            )
        )

    # Iterative traversal avoids recursion limits, retaining text around nested inline tags.
    stack = [(soup.body or soup, False)]
    while stack:
        node, exiting = stack.pop()
        if type(node) is NavigableString:
            buffer.append(str(node))
            continue
        if not isinstance(node, Tag):
            continue
        if node.name in HEADINGS and not exiting:
            flush()
            level = int(node.name[1])
            title = normalize_text(node.get_text())
            headings = [(rank, text) for rank, text in headings if rank < level]
            if title:
                headings.append((level, title))
            anchor = None
            for ancestor in [node, *node.parents]:
                identifier = str(ancestor.get("id", ""))
                if identifier and id_counts.get(identifier) == 1:
                    anchor = identifier
                    break
            buffer.extend([title, "\n\n"])
            continue
        if node.name in BLOCKS:
            buffer.append("\n")
        if not exiting:
            stack.append((node, True))
            stack.extend((child, False) for child in reversed(node.contents))
    flush()
    if not units:
        raise ExtractionFailure("EMPTY_DOCUMENT", "HTML contains no usable text after cleanup.")
    return units, ["Static HTML only; JavaScript and external CSS are not rendered."]


def _text(data: bytes, provenance: DocumentProvenance) -> tuple[list[TextUnit], list[str]]:
    source = provenance.source
    _require_url(source)
    url = source.source_uri
    text = normalize_text(_decode(data))
    if not has_readable_text(text):
        raise ExtractionFailure("EMPTY_DOCUMENT", "Webpage text is empty.")
    if len(text) > MAX_TEXT_CHARS:
        raise ExtractionFailure("LIMIT_EXCEEDED", "Extracted text exceeds the character limit.")
    return [
        TextUnit(ordinal=1, text=text, provenance=provenance, url=url, citation_location=url)
    ], []


def extract_bytes(data: bytes, input_format: str, source: SourceIdentity) -> ExtractionReport:
    """Internal worker entry point. Failures never retain partial extraction units."""
    digest = hashlib.sha256(data).hexdigest()
    try:
        if input_format not in FORMATS:
            raise ExtractionFailure(
                "UNSUPPORTED_FORMAT", "Supported formats are pdf, html and text."
            )
        if len(data) > MAX_INPUT_BYTES:
            raise ExtractionFailure("LIMIT_EXCEEDED", "Input exceeds the 10 MiB byte limit.")
        if not data.strip():
            raise ExtractionFailure("EMPTY_INPUT", "Input file is empty.")
        _reject_unsupported_binary(data)
        if data.startswith(b"%PDF-") and input_format != "pdf":
            raise ExtractionFailure(
                "FORMAT_MISMATCH", "This file is a PDF, but a different input format was selected."
            )
        provenance = DocumentProvenance(
            source=source,
            content_sha256=digest,
            input_format=input_format,
        )
        units, warnings = {"pdf": _pdf, "html": _html, "text": _text}[input_format](
            data, provenance
        )
        return ExtractionReport(
            source=source,
            input_format=input_format,
            content_sha256=digest,
            status="extracted",
            units=units,
            warnings=warnings,
        )
    except ExtractionFailure as exc:
        error = exc.error
    except MemoryError:
        error = ExtractionFailure("RESOURCE_LIMIT", "Parser exceeded its memory limit.").error
    except Exception:
        # Never expose parser exceptions containing raw content or local paths.
        code = "MALFORMED_PDF" if input_format == "pdf" else "MALFORMED_TEXT"
        message = (
            "This PDF could not be read; it may be damaged or invalid."
            if input_format == "pdf"
            else ("This file could not be read as text.")
        )
        error = ExtractionFailure(code, message).error
    return ExtractionReport(
        source=source,
        input_format=input_format,
        content_sha256=digest,
        status="failed",
        error=error,
    )
