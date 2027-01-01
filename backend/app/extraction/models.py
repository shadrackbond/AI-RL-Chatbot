"""Versioned extraction contract shared by previews and future ingestion workers."""

import re
from typing import Annotated, Literal, Self
from urllib.parse import urldefrag, urlsplit

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.extraction.errors import suggestion_for

Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=256)]
Fingerprint = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]


class SourceIdentity(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    source_key: Label
    version_label: Label
    title: Label
    corpus_mode: Literal["demo", "institutional"]
    source_uri: Annotated[str, StringConstraints(max_length=4096)]

    @field_validator("source_uri")
    @classmethod
    def validate_uri(cls, value: str) -> str:
        if re.fullmatch(r"urn:ccri-upload:sha256:[a-f0-9]{64}", value):
            return value
        if any(char.isspace() or ord(char) < 32 for char in value):
            raise ValueError("Source URI must not contain whitespace or control characters")
        try:
            parts = urlsplit(value)
            valid = (
                parts.scheme in {"http", "https"}
                and bool(parts.hostname)
                and parts.username is None
                and parts.password is None
            ) or (parts.scheme == "file" and parts.netloc == "" and parts.path.startswith("/"))
            # Trigger validation of malformed ports too.
            _ = parts.port
        except ValueError:
            valid = False
        if not valid:
            raise ValueError(
                "Source URI must be an absolute file URI or HTTP(S) URL without credentials"
            )
        return value


class DocumentProvenance(BaseModel):
    """Document identity travels with each unit, including outside the report envelope."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    source: SourceIdentity
    content_sha256: Fingerprint
    input_format: Literal["pdf", "html", "text"]


class TextUnit(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    ordinal: int = Field(gt=0, strict=True)
    text: str = Field(min_length=1)
    provenance: DocumentProvenance
    citation_location: str = Field(min_length=1)
    page_number: int | None = Field(default=None, gt=0, strict=True)
    url: str | None = None
    heading_path: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_location(self) -> Self:
        source_uri = self.provenance.source.source_uri
        if self.provenance.input_format == "pdf":
            if self.page_number is None:
                raise ValueError("PDF units require their original page number")
            location = f"{urldefrag(source_uri)[0]}#page={self.page_number}"
            link = location if urlsplit(source_uri).scheme in {"http", "https"} else None
            if self.citation_location != location or self.url != link:
                raise ValueError("PDF location does not match its source and page")
        else:
            if self.page_number is not None or self.url is None:
                raise ValueError("Webpage units require a URL and cannot have a PDF page number")
            if urlsplit(self.url).scheme not in {"http", "https"} or (
                urldefrag(self.url)[0] != urldefrag(source_uri)[0]
            ):
                raise ValueError("Webpage location does not match its original source URL")
            if self.provenance.input_format == "text" and (
                self.url != source_uri or self.citation_location != source_uri
            ):
                raise ValueError("Copied webpage text must preserve the complete original URL")
        return self


class ExtractionError(BaseModel):
    code: str
    message: str
    page_number: int | None = None
    suggestion: str | None = None

    @model_validator(mode="after")
    def add_recovery_guidance(self) -> Self:
        if not self.suggestion:
            self.suggestion = suggestion_for(self.code)
        return self


class ExtractionReport(BaseModel):
    schema_version: Literal["2"] = "2"
    extractor_revision: Literal["ccri-extraction-3"] = "ccri-extraction-3"
    source: SourceIdentity
    input_format: str
    content_sha256: Fingerprint | None = None
    status: Literal["extracted", "failed"]
    # Extraction is not review, ingestion readiness, or publication authority.
    publication_status: Literal["unpublished"] = "unpublished"
    units: list[TextUnit] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    error: ExtractionError | None = None

    @model_validator(mode="after")
    def check_unit_provenance(self) -> Self:
        if self.status == "failed":
            if self.units or self.error is None:
                raise ValueError("Failed reports require an error and no partial units")
            return self
        if not self.units or self.error is not None or self.content_sha256 is None:
            raise ValueError("Extracted reports require text units and a document fingerprint")
        for index, unit in enumerate(self.units, 1):
            if (
                unit.ordinal != index
                or unit.provenance.source != self.source
                or (
                    unit.provenance.content_sha256 != self.content_sha256
                    or unit.provenance.input_format != self.input_format
                )
            ):
                raise ValueError("Unit provenance does not match the report's document/version")
        if self.input_format == "pdf":
            pages = [unit.page_number for unit in self.units]
            if pages != sorted(set(pages)):
                raise ValueError("PDF units must preserve unique pages in source order")
        return self


MAX_INPUT_BYTES = 10 * 1024 * 1024
MAX_PAGES = 100
MAX_TEXT_CHARS = 1_000_000
MAX_UNITS = 1000
MAX_PAGE_STREAM_BYTES = 10 * 1024 * 1024
WORKER_TIMEOUT_SECONDS = 20


class ExtractionFailure(Exception):
    def __init__(self, code: str, message: str, page_number: int | None = None):
        self.error = ExtractionError(code=code, message=message, page_number=page_number)
        super().__init__(message)
