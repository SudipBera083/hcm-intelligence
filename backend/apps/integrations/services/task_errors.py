"""Sanitized task exceptions and credential-redaction utilities."""

import re

_EXPLICIT_SECRET_KEYS = (
    r"(?:x[-_]api[-_]?key|x[-_]auth[-_]?token|"
    r"access[-_]?token|refresh[-_]?token|id[-_]?token|auth[-_]?token|"
    r"api[-_]?key|apikey|client[-_]?secret|secret[-_]?key|passwd)"
)
_PROSE_AMBIGUOUS_SECRET_KEYS = r"(?:password|secret|token)"
_ALL_SECRET_KEYS = rf"(?:{_EXPLICIT_SECRET_KEYS}|{_PROSE_AMBIGUOUS_SECRET_KEYS})"
_CREDENTIAL_URL_RE = re.compile(
    r"(?i)(https?|rediss?|postgres(?:ql)?(?:\+[a-z0-9_+-]+)?)://[^/@\s]+@"
)
_AUTH_HEADER_RE = re.compile(
    r"(?i)(['\"]?authorization['\"]?\s*[:=]\s*['\"]?(?:bearer|basic|token)\s+)([^\s'\";,}\]]+)"
)
_STANDALONE_AUTH_SCHEME_RE = re.compile(
    r"(?i:\b(?:bearer|basic|token)\s+)"
    r"(?:(?=[A-Za-z0-9._~+/=:-]*(?:\d|[._~+/=-]))[A-Za-z0-9._~+/=:-]+"
    r"|(?=[A-Za-z]*[A-Z])(?=[A-Za-z]*[a-z])[A-Za-z]{12,})"
)
_RAW_AUTH_HEADER_RE = re.compile(
    r"(?i)(['\"]?authorization['\"]?\s*[:=]\s*)(?:\"([^\"]{8,})\"|'([^']{8,})'|([A-Za-z0-9._~+/=:-]{8,}))"
)
_KV_DOUBLE_QUOTED_RE = re.compile(
    rf'(?i)(?<!\w)(["\']?{_ALL_SECRET_KEYS}["\']?\s*[=:]\s*")((?:\\.|[^"\\])+)(")'
)
_KV_SINGLE_QUOTED_RE = re.compile(
    rf"(?i)(?<!\w)(['\"]?{_ALL_SECRET_KEYS}['\"]?\s*[=:]\s*')((?:\\.|[^'\\])+)(')"
)
_KV_EQ_RE = re.compile(rf"(?i)(?<!\w)({_ALL_SECRET_KEYS}\s*=\s*)([^&\s,;}}\]\'\"]+)")
_KV_EXPLICIT_COLON_RE = re.compile(
    rf"(?i)(?<!\w)({_EXPLICIT_SECRET_KEYS}\s*:\s*)([^\s,;}}\]\'\"]+)"
)
_KV_AMBIGUOUS_COLON_RE = re.compile(
    rf"(?i)(?<!\w)({_PROSE_AMBIGUOUS_SECRET_KEYS}\s*:\s*)"
    r"((?-i:(?=[A-Za-z0-9._~+/=@$!%^&*-]*(?:\d|[._~+/=@$!%^&*-]|[A-Za-z0-9]{16,}"
    r"|(?=[A-Za-z]*[A-Z])(?=[A-Za-z]*[a-z])[A-Za-z]{8,})))[^\s,;}\]\'\"]+)"
)
_TOKEN_PREFIX_RE = re.compile(
    r"\b(?:AIza[0-9A-Za-z_-]{15,}|sk-[A-Za-z0-9_-]{15,}|gh[pousr]_[A-Za-z0-9]{20,}|xox[abprs]-[A-Za-z0-9-]{15,}|eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,})\b"
)


class PermanentTaskError(Exception):
    """Base exception for non-recoverable task errors that must not be retried."""


class InvalidTaskConfigurationError(PermanentTaskError):
    """Raised when task arguments or connector configuration are invalid."""


class SanitizedTaskError(Exception):
    """
    Exception wrapper carrying only redacted diagnostic details so Celery result
    backends and worker logs never receive raw credential-bearing exception text.
    """

    def __init__(
        self,
        message: str,
        *,
        original_exception_class: str = "",
        classification: str = "",
        is_transient: bool = True,
    ):
        super().__init__(message)
        self.original_exception_class = original_exception_class
        self.classification = classification
        self.is_transient = is_transient


def _sanitize_error_detail(exc: Exception) -> str:
    """Redact URL credentials, auth headers, JSON/query/KV secrets, and token formats."""
    raw = str(exc) or exc.__class__.__name__
    sanitized = _CREDENTIAL_URL_RE.sub(r"\1://***@", raw)
    sanitized = _AUTH_HEADER_RE.sub(r"\1***", sanitized)
    sanitized = _STANDALONE_AUTH_SCHEME_RE.sub(lambda m: f"{m.group(0).split()[0]} ***", sanitized)
    sanitized = _RAW_AUTH_HEADER_RE.sub(
        lambda m: (
            f'{m.group(1)}"***"'
            if m.group(2) is not None
            else (f"{m.group(1)}'***'" if m.group(3) is not None else f"{m.group(1)}***")
        ),
        sanitized,
    )
    sanitized = _KV_DOUBLE_QUOTED_RE.sub(r"\1***\3", sanitized)
    sanitized = _KV_SINGLE_QUOTED_RE.sub(r"\1***\3", sanitized)
    sanitized = _KV_EQ_RE.sub(r"\1***", sanitized)
    sanitized = _KV_EXPLICIT_COLON_RE.sub(r"\1***", sanitized)
    sanitized = _KV_AMBIGUOUS_COLON_RE.sub(r"\1***", sanitized)
    sanitized = _TOKEN_PREFIX_RE.sub("[REDACTED_TOKEN]", sanitized)
    return sanitized[:400]
