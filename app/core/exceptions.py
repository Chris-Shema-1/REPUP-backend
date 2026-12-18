from typing import Any


class APIError(Exception):
    """Base class for domain errors handled by the API layer."""

    status_code: int = 400
    code: str = "API_ERROR"
    message: str = "An error occurred."

    def __init__(
        self,
        message: str | None = None,
        *,
        code: str | None = None,
        status_code: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message or self.message)
        if message:
            self.message = message
        if code:
            self.code = code
        if status_code:
            self.status_code = status_code
        self.details = details or {}


class ValidationError(APIError):
    status_code = 422
    code = "VALIDATION_ERROR"
    message = "The submitted data is invalid."


class AuthenticationError(APIError):
    status_code = 401
    code = "AUTHENTICATION_ERROR"
    message = "Authentication is required or has failed."


class ForbiddenError(APIError):
    status_code = 403
    code = "FORBIDDEN"
    message = "You do not have permission to perform this action."


class NotFoundError(APIError):
    status_code = 404
    code = "NOT_FOUND"
    message = "The requested resource was not found."


class ConflictError(APIError):
    status_code = 409
    code = "CONFLICT"
    message = "The request conflicts with the current state."


class RateLimitError(APIError):
    status_code = 429
    code = "RATE_LIMIT_EXCEEDED"
    message = "Too many requests."


class WorkoutValidationFailed(APIError):
    status_code = 422
    code = "WORKOUT_VALIDATION_FAILED"
    message = "The submitted workout could not be verified."


class InvalidResetTokenError(APIError):
    status_code = 400
    code = "INVALID_RESET_TOKEN"
    message = "This password reset link is invalid or has expired."
