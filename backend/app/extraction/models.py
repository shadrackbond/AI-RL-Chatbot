"""Versioned extraction contract shared by previews and future ingestion workers."""

import re
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=256)]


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


class TextUnit(BaseModel):
    ordinal: int
    text: str
    citation_location: str
    page_number: int | None = None
    url: str | None = None
    heading_path: list[str] = Field(default_factory=list)


class ExtractionError(BaseModel):
    code: str
    message: str
    page_number: int | None = None


class ExtractionReport(BaseModel):
    schema_version: Literal["1"] = "1"
    extractor_revision: Literal["ccri-extraction-1"] = "ccri-extraction-1"
    source: SourceIdentity
    input_format: str
    content_sha256: str | None = None
    status: Literal["extracted", "failed"]
    # Extraction is not review, ingestion readiness, or publication authority.
    publication_status: Literal["unpublished"] = "unpublished"
    units: list[TextUnit] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    error: ExtractionError | None = None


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
