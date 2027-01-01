"""Safe recovery guidance shared by parser, worker, CLI and upload errors."""

SUGGESTIONS = {
    "EMPTY_INPUT": "Choose a non-empty PDF, HTML or TXT file and try again.",
    "EMPTY_DOCUMENT": "Check that the source contains visible text, then export a fresh copy.",
    "NO_EXTRACTABLE_TEXT": "Use a text-based PDF, or run OCR on a scanned copy first.",
    "OCR_REQUIRED": "Run OCR on the indicated page, or ask the owner for a text-based PDF.",
    "MALFORMED_PDF": "Open the original document and export a fresh PDF, then try again.",
    "ENCRYPTED_PDF": "Ask the document owner for an unlocked, text-based copy.",
    "UNSUPPORTED_FORMAT": "Export the document as PDF, saved HTML or UTF-8 TXT first.",
    "FORMAT_MISMATCH": "Select PDF as the input format, or choose the correct source file.",
    "MALFORMED_HTML": "Save the webpage as HTML, or use TXT format for copied webpage text.",
    "MALFORMED_TEXT": "Export a fresh UTF-8 HTML or TXT file; do not rename a binary file as text.",
    "INVALID_ENCODING": "Save the HTML or TXT file with UTF-8 encoding and try again.",
    "UNSUPPORTED_MARKUP": "Export the source as a standard HTML page or UTF-8 TXT file.",
    "URL_REQUIRED": "Enter the original HTTP(S) webpage URL for the citation.",
    "INPUT_UNAVAILABLE": "Check that the local file exists and you have permission to read it.",
    "LIMIT_EXCEEDED": "Use a smaller file or split the document into smaller source files.",
    "RESOURCE_LIMIT": "Try a smaller or simpler source file, then retry the preview.",
    "EXTRACTION_TIMEOUT": "Try a smaller or simpler source file, then retry the preview.",
    "WORKER_FAILED": "Retry the preview once; if it fails again, export a fresh or smaller copy.",
    "INVALID_REQUEST": "Check the selected file, source details and original URL, then try again.",
    "INVALID_SOURCE": "Check the source ID, title, version and original source URL.",
    "INVALID_FILE_ENCODING": "Choose the file again and retry the upload.",
    "REQUEST_TOO_LARGE": "Choose a file no larger than 10 MiB.",
    "UPLOAD_TIMEOUT": "Check your connection and retry the upload with a smaller file.",
    "PREVIEW_BUSY": "Wait for the active preview to finish, then try again.",
    "PREVIEW_DISABLED": "Enable the local preview service and restart the backend.",
    "PREVIEW_FORBIDDEN": "Open the frontend and backend on their configured local addresses.",
    "UNSUPPORTED_REQUEST": "Use the source preview form to upload a PDF, HTML or TXT file.",
}


def suggestion_for(code: str) -> str:
    return SUGGESTIONS.get(
        code, "Try another source file; if the issue persists, report the error code."
    )
