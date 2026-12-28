from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


class AppError(Exception):
    """Business rule violation. Returned to the client with the given status."""

    def __init__(self, message: str, status_code: int = 400, fields: dict[str, str] | None = None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.fields = fields or {}


class NotFoundError(AppError):
    def __init__(self, what: str = "Record"):
        super().__init__(f"{what} was not found.", status_code=404)


def error_body(message: str, fields: dict[str, Any] | None = None) -> dict[str, Any]:
    """Every error response has the same shape: {"error": str, "fields": {...}}."""
    return {"error": message, "fields": fields or {}}


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError):
        return JSONResponse(status_code=exc.status_code, content=error_body(exc.message, exc.fields))

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError):
        fields: dict[str, str] = {}
        for err in exc.errors():
            loc = [str(p) for p in err.get("loc", []) if p not in ("body", "query", "path")]
            name = ".".join(loc) or "request"
            fields.setdefault(name, err.get("msg", "Invalid value."))
        return JSONResponse(status_code=422, content=error_body("Please check the highlighted fields.", fields))

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException):
        message = exc.detail if isinstance(exc.detail, str) else "Request failed."
        return JSONResponse(status_code=exc.status_code, content=error_body(message))
