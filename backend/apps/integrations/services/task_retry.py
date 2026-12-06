"""Retry classification policy for background integration tasks."""

import json

import redis
import requests
from django.core.exceptions import ObjectDoesNotExist, ValidationError

from .task_errors import PermanentTaskError, SanitizedTaskError

PERMANENT_HTTP_STATUSES = {400, 401, 403, 404, 405, 410, 413, 414, 415, 422}
_PERMANENT_FS_ERRORS = (FileNotFoundError, NotADirectoryError, IsADirectoryError, PermissionError)
_PERMANENT_REDIS_ERRORS = tuple(
    err
    for err in (
        getattr(redis.exceptions, "AuthenticationError", None),
        getattr(redis.exceptions, "AuthorizationError", None),
    )
    if err is not None
)


def classify_task_exception(exc: Exception) -> tuple[bool, str]:
    """
    Classify a task exception as transient (retryable) or permanent (fail fast).
    Returns (is_transient, classification_label).
    """
    if isinstance(exc, SanitizedTaskError):
        return exc.is_transient, exc.classification or (
            "TRANSIENT_RUNTIME" if exc.is_transient else "PERMANENT_TASK_CONFIGURATION"
        )
    if isinstance(exc, PermanentTaskError):
        return False, "PERMANENT_TASK_CONFIGURATION"
    if isinstance(exc, ObjectDoesNotExist):
        return False, "PERMANENT_MISSING_RESOURCE"
    if isinstance(exc, ValidationError):
        return False, "PERMANENT_INVALID_VALUE"
    if isinstance(exc, _PERMANENT_FS_ERRORS):
        return False, "PERMANENT_FILESYSTEM_ERROR"
    if _PERMANENT_REDIS_ERRORS and isinstance(exc, _PERMANENT_REDIS_ERRORS):
        return False, "PERMANENT_REDIS_AUTH_ERROR"
    if isinstance(exc, (TypeError, KeyError)):
        return False, "PERMANENT_INVALID_ARGUMENTS"
    if isinstance(exc, ValueError) and not isinstance(exc, json.JSONDecodeError):
        return False, "PERMANENT_INVALID_VALUE"
    if isinstance(exc, requests.HTTPError):
        resp = getattr(exc, "response", None)
        status_code = getattr(resp, "status_code", None)
        if status_code in PERMANENT_HTTP_STATUSES:
            return False, f"PERMANENT_HTTP_{status_code}"
        return True, f"TRANSIENT_HTTP_{status_code or 'ERROR'}"
    if isinstance(
        exc,
        (
            ConnectionError,
            TimeoutError,
            OSError,
            requests.RequestException,
            redis.exceptions.RedisError,
            json.JSONDecodeError,
        ),
    ):
        return True, "TRANSIENT_INFRASTRUCTURE"
    return True, "TRANSIENT_RUNTIME"
