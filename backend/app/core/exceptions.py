"""Application exceptions."""

from fastapi import HTTPException, status


class CareerOSError(Exception):
    """Base application error."""

    def __init__(self, message: str, code: str = "error"):
        self.message = message
        self.code = code
        super().__init__(message)


class NotFoundError(CareerOSError):
    def __init__(self, message: str = "Resource not found"):
        super().__init__(message, code="not_found")


class AuthError(CareerOSError):
    def __init__(self, message: str = "Authentication failed"):
        super().__init__(message, code="auth_error")


class PermissionError(CareerOSError):
    def __init__(self, message: str = "Permission denied"):
        super().__init__(message, code="permission_denied")


class ValidationError(CareerOSError):
    def __init__(self, message: str = "Validation failed"):
        super().__init__(message, code="validation_error")


class IntegrationError(CareerOSError):
    def __init__(self, message: str = "Integration error"):
        super().__init__(message, code="integration_error")


class SubmissionError(CareerOSError):
    def __init__(self, message: str = "Submission failed"):
        super().__init__(message, code="submission_error")


def to_http_exception(exc: CareerOSError) -> HTTPException:
    status_map = {
        "not_found": status.HTTP_404_NOT_FOUND,
        "auth_error": status.HTTP_401_UNAUTHORIZED,
        "permission_denied": status.HTTP_403_FORBIDDEN,
        "validation_error": status.HTTP_422_UNPROCESSABLE_ENTITY,
        "integration_error": status.HTTP_502_BAD_GATEWAY,
        "submission_error": status.HTTP_502_BAD_GATEWAY,
    }
    return HTTPException(
        status_code=status_map.get(exc.code, status.HTTP_400_BAD_REQUEST),
        detail={"message": exc.message, "code": exc.code},
    )
