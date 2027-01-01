"""Write a private JSON preview: python -m app.extraction --help."""

import argparse
import json
import os
import tempfile
from pathlib import Path

from pydantic import ValidationError

from app.extraction.models import SourceIdentity
from app.extraction.preview import preview_file


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "input", type=Path, help="Local PDF, UTF-8 HTML or copied webpage text file"
    )
    parser.add_argument(
        "--format", required=True, help="pdf, html or text; unknown values record an error"
    )
    parser.add_argument("--source-key", required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--title", required=True)
    parser.add_argument("--mode", choices=["demo", "institutional"], required=True)
    parser.add_argument("--source-uri", help="Original webpage/PDF URL; defaults to local file URI")
    parser.add_argument(
        "--output", type=Path, required=True, help="JSON report, including failures"
    )
    args = parser.parse_args()
    if args.input.resolve() == args.output.resolve():
        parser.error("Output must be a different file from the source input")
    try:
        source = SourceIdentity(
            source_key=args.source_key,
            version_label=args.version,
            title=args.title,
            corpus_mode=args.mode,
            source_uri=args.source_uri or args.input.resolve().as_uri(),
        )
    except ValidationError:
        parser.error(
            "Invalid source identity; use nonempty labels and a file or HTTP(S) source URI"
        )
    report = preview_file(args.input, args.format, source)
    # Atomic replacement prevents a truncated report. Private reports can contain source text.
    temporary = None
    try:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=args.output.parent,
            delete=False,
        ) as stream:
            temporary = Path(stream.name)
            stream.write(report.model_dump_json(indent=2) + "\n")
        os.replace(temporary, args.output)
    except OSError:
        parser.exit(
            2, "Could not save extraction report. Check the output directory permissions.\n"
        )
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    print(
        json.dumps(
            {
                "status": report.status,
                "units": len(report.units),
                "error_code": report.error.code if report.error else None,
                "error_message": report.error.message if report.error else None,
                "suggestion": report.error.suggestion if report.error else None,
            }
        )
    )
    raise SystemExit(0 if report.status == "extracted" else 1)


if __name__ == "__main__":
    main()
