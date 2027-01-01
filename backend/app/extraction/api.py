"""Opt-in local development upload preview. No source persistence or publication."""

import asyncio
import base64
import binascii
import hashlib
import json
from ipaddress import ip_address
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.concurrency import run_in_threadpool

from app.config import Settings
from app.extraction.errors import suggestion_for
from app.extraction.models import MAX_INPUT_BYTES, ExtractionReport, Label, SourceIdentity
from app.extraction.preview import preview_bytes

MAX_REQUEST_BYTES = 14 * 1024 * 1024
MAX_BASE64_CHARS = 4 * ((MAX_INPUT_BYTES + 2) // 3)


class UploadSource(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    source_key: Label
    version_label: Label
    title: Label
    corpus_mode: Literal["demo", "institutional"]
    source_uri: str | None = Field(default=None, max_length=4096)


class PreviewUpload(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    source: UploadSource
    input_format: str = Field(min_length=1, max_length=32)
    file_base64: str


def reject(status: int, message: str, code: str | None = None) -> None:
    code = code or {
        400: "INVALID_REQUEST",
        403: "PREVIEW_FORBIDDEN",
        408: "UPLOAD_TIMEOUT",
        413: "REQUEST_TOO_LARGE",
        415: "UNSUPPORTED_REQUEST",
        422: "INVALID_REQUEST",
        429: "PREVIEW_BUSY",
        503: "PREVIEW_DISABLED",
    }.get(status, "INVALID_REQUEST")
    raise HTTPException(
        status,
        {
            "code": code,
            "message": message,
            "suggestion": suggestion_for(code),
        },
        headers={"Cache-Control": "no-store"},
    )


def create_preview_router(settings: Settings) -> APIRouter:
    router = APIRouter(prefix="/extraction", tags=["extraction"])
    worker_lock = asyncio.Lock()
    origins = {str(origin).rstrip("/") for origin in settings.cors_origins}

    @router.post("/preview", response_model=ExtractionReport)
    async def preview(request: Request, response: Response) -> ExtractionReport:
        response.headers["Cache-Control"] = "no-store"
        if not settings.extraction_preview_enabled:
            reject(503, "Extraction preview is disabled.")
        try:
            local_client = (
                request.client is not None and ip_address(request.client.host).is_loopback
            )
        except ValueError:
            local_client = False
        if not local_client or request.url.hostname not in {"localhost", "127.0.0.1", "::1"}:
            reject(403, "Extraction preview is available only on the local development service.")
        if request.headers.get("origin") not in origins:
            reject(403, "Preview requests require an allowed browser origin.")
        if request.headers.get("content-type", "").split(";")[0] != "application/json":
            reject(415, "Preview uploads must use JSON.")
        try:
            declared_size = int(request.headers.get("content-length", "0"))
        except ValueError:
            reject(400, "Invalid request length.")
        if declared_size < 0 or declared_size > MAX_REQUEST_BYTES:
            reject(413, "Preview upload exceeds the size limit.")
        if worker_lock.locked():
            reject(429, "Another preview is running. Try again shortly.")
        async with worker_lock:
            body = bytearray()
            try:
                # Bound streaming bodies as well as requests carrying Content-Length.
                async with asyncio.timeout(30):
                    async for chunk in request.stream():
                        if len(body) + len(chunk) > MAX_REQUEST_BYTES:
                            reject(413, "Preview upload exceeds the size limit.")
                        body.extend(chunk)
            except TimeoutError:
                reject(408, "Preview upload timed out.")
            try:
                upload = PreviewUpload.model_validate(json.loads(body))
            except (ValueError, ValidationError, RecursionError):
                reject(422, "Invalid preview file or source details.")
            if len(upload.file_base64) > MAX_BASE64_CHARS:
                reject(413, "File exceeds the 10 MiB limit.")
            try:
                data = base64.b64decode(upload.file_base64, validate=True)
            except (ValueError, binascii.Error):
                reject(422, "Invalid file encoding.", "INVALID_FILE_ENCODING")
            if len(data) > MAX_INPUT_BYTES:
                reject(413, "File exceeds the 10 MiB limit.")
            source_fields = upload.source.model_dump()
            if not source_fields["source_uri"]:
                if upload.input_format in {"html", "text"}:
                    reject(422, "Webpage inputs require the original HTTP(S) URL.", "URL_REQUIRED")
                source_fields["source_uri"] = (
                    "urn:ccri-upload:sha256:" + hashlib.sha256(data).hexdigest()
                )
            try:
                source = SourceIdentity.model_validate(source_fields)
            except ValidationError:
                reject(422, "Invalid source URL or identity.", "INVALID_SOURCE")
            return await run_in_threadpool(preview_bytes, data, upload.input_format, source)

    return router
