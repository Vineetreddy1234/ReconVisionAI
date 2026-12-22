"""Domain errors raised by services; mapped to HTTP responses in app/main.py."""


class ServiceError(Exception):
    status_code = 400

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


class NotFoundError(ServiceError):
    status_code = 404


class ConflictError(ServiceError):
    status_code = 409


class AuthenticationError(ServiceError):
    status_code = 401


class VerificationError(ServiceError):
    """A one-time code or email-verification token that is wrong, expired or already used."""

    status_code = 400


class RateLimitedError(ServiceError):
    status_code = 429


class InactiveUserError(ServiceError):
    status_code = 403


class PayloadTooLargeError(ServiceError):
    status_code = 413


class UnprocessableError(ServiceError):
    """A request that is well-formed but whose content is rejected (e.g. a file that is not a valid image)."""

    status_code = 422


class ServiceUnavailableError(ServiceError):
    """A required local component (e.g. a model file) is not installed or cannot be loaded."""

    status_code = 503
