"""Logging setup with a redaction filter (CLAUDE.md invariant 11).

The code never logs secrets on purpose; the filter is defence in depth against accidental
leaks of bearer credentials, OpenAI keys or `session_key` values.
"""

import logging
import re
import sys

_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]+"), r"\1[REDACTED]"),
    (re.compile(r"(?i)(authorization['\"]?\s*[:=]\s*['\"]?)[^'\",\s}]+"), r"\1[REDACTED]"),
    (re.compile(r"(?i)(session_key['\"]?\s*[:=]\s*['\"]?)[^'\",\s}]+"), r"\1[REDACTED]"),
    (re.compile(r"(?i)(payment_token['\"]?\s*[:=]\s*['\"]?)[^'\",\s}]+"), r"\1[REDACTED]"),
    (re.compile(r"sk-[A-Za-z0-9_-]{8,}"), "sk-[REDACTED]"),
]

_LOGGERS_TO_FILTER = ("", "uvicorn", "uvicorn.error", "uvicorn.access", "fastapi", "app")


def redact(text: str) -> str:
    for pattern, replacement in _PATTERNS:
        text = pattern.sub(replacement, text)
    return text


class RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        redacted = redact(message)
        if redacted != message:
            record.msg = redacted
            record.args = None
        return True


def _stderr_to_stdout(handler: logging.Handler) -> None:
    """Railway marks every line written to stderr as an error (D157)."""
    if isinstance(handler, logging.StreamHandler) and handler.stream is sys.stderr:
        handler.setStream(sys.stdout)


def configure_logging(level: str) -> None:
    root = logging.getLogger()
    if not any(isinstance(h, logging.StreamHandler) for h in root.handlers):
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        root.addHandler(handler)
    root.setLevel(level)

    redacting_filter = RedactingFilter()
    for name in _LOGGERS_TO_FILTER:
        logger = logging.getLogger(name)
        if not any(isinstance(f, RedactingFilter) for f in logger.filters):
            logger.addFilter(redacting_filter)
        for handler in logger.handlers:
            _stderr_to_stdout(handler)
            if not any(isinstance(f, RedactingFilter) for f in handler.filters):
                handler.addFilter(redacting_filter)
