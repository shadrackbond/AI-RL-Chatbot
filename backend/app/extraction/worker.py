"""Internal subprocess entry point. Use the public preview_file wrapper."""

import base64
import json
import sys

from app.extraction.models import SourceIdentity


def main() -> None:
    # Linux/macOS worker guards, independent of the parent's wall-clock timeout.
    # Windows still has input/page/text limits and the parent timeout.
    try:
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (512 * 1024 * 1024, 512 * 1024 * 1024))
        resource.setrlimit(resource.RLIMIT_CPU, (15, 15))
    except (ImportError, ValueError, OSError):
        pass
    from app.extraction.parsers import extract_bytes

    payload = json.load(sys.stdin)
    report = extract_bytes(
        base64.b64decode(payload["data"], validate=True),
        payload["input_format"],
        SourceIdentity.model_validate(payload["source"]),
    )
    sys.stdout.write(report.model_dump_json())


if __name__ == "__main__":
    main()
