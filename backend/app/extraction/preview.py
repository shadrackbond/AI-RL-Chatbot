"""Bounded local input and a short-lived parser process for untrusted documents."""

import base64
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

from app.extraction.models import (
    MAX_INPUT_BYTES,
    WORKER_TIMEOUT_SECONDS,
    ExtractionError,
    ExtractionReport,
    SourceIdentity,
)


def preview_file(path: Path, input_format: str, source: SourceIdentity) -> ExtractionReport:
    """Return a full preview or a structured failure, without changing database state."""
    digest = None

    def failed(code: str, message: str) -> ExtractionReport:
        return ExtractionReport(
            source=source,
            input_format=input_format,
            status="failed",
            content_sha256=digest,
            error=ExtractionError(code=code, message=message),
        )

    try:
        if not path.is_file():
            return failed("INPUT_UNAVAILABLE", "Input must be an existing regular local file.")
        # Bounded read also handles a file growing between stat and open.
        with path.open("rb") as stream:
            data = stream.read(MAX_INPUT_BYTES + 1)
    except OSError:
        return failed("INPUT_UNAVAILABLE", "Input file could not be read.")
    if len(data) > MAX_INPUT_BYTES:
        return failed("LIMIT_EXCEEDED", "Input exceeds the 10 MiB byte limit.")
    return preview_bytes(data, input_format, source)


def preview_bytes(data: bytes, input_format: str, source: SourceIdentity) -> ExtractionReport:
    """Preview uploaded bytes without writing source content to disk."""
    digest = hashlib.sha256(data).hexdigest()

    def failed(code: str, message: str) -> ExtractionReport:
        return ExtractionReport(
            source=source,
            input_format=input_format,
            status="failed",
            content_sha256=digest,
            error=ExtractionError(code=code, message=message),
        )

    if len(data) > MAX_INPUT_BYTES:
        return failed("LIMIT_EXCEEDED", "Input exceeds the 10 MiB byte limit.")
    payload = json.dumps(
        {
            "source": source.model_dump(),
            "input_format": input_format,
            "data": base64.b64encode(data).decode("ascii"),
        }
    )
    try:
        result = subprocess.run(
            [sys.executable, "-m", "app.extraction.worker"],
            input=payload,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            timeout=WORKER_TIMEOUT_SECONDS,
            check=False,
            cwd=Path(__file__).resolve().parents[2],
            # The parser needs no application secrets or proxy configuration.
            env={
                key: value
                for key, value in os.environ.items()
                if key
                in {
                    "PATH",
                    "SYSTEMROOT",
                    "WINDIR",
                    "LANG",
                    "LC_ALL",
                }
            },
        )
    except subprocess.TimeoutExpired:
        return failed("EXTRACTION_TIMEOUT", "Extraction exceeded the 20-second time limit.")
    except OSError:
        return failed("WORKER_FAILED", "Extraction worker could not start.")
    if result.returncode != 0:
        return failed(
            "WORKER_FAILED", "Extraction worker stopped; input may exceed resource limits."
        )
    try:
        return ExtractionReport.model_validate_json(result.stdout)
    except ValueError:
        return failed("WORKER_FAILED", "Extraction worker returned an invalid report.")
