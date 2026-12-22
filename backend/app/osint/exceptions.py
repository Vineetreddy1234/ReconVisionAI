from app.osint.models import FailureReason


class ConnectorError(Exception):
    """A connector could not get a usable answer. The reason is safe to store and show; the message is
    for logs only and never contains request headers or response bodies."""

    def __init__(self, reason: FailureReason, message: str = "") -> None:
        super().__init__(message or reason.value)
        self.reason = reason


class UnknownConnectorError(ValueError):
    pass
