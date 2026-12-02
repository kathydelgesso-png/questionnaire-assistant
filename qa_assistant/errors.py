"""Errors a person can act on. Messages must never include an API key."""


class QaError(Exception):
    """Bad input, missing configuration, or a failed model call."""


class ConfigError(QaError):
    """Bad input or missing configuration. The command exits with status 2."""


class ApiError(QaError):
    """The model call failed. The command exits with status 1."""
