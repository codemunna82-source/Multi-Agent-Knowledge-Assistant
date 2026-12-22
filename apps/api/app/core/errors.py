from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


class AppError(Exception):
    def __init__(self, code: str, message: str, status: int = 400, field_errors: dict | None = None) -> None:
        self.code, self.message, self.status, self.field_errors = code, message, status, field_errors or {}


def _body(request: Request, code: str, message: str, field_errors: dict | None = None) -> dict:
    return {
        "code": code,
        "message": message,
        "field_errors": field_errors or {},
        "request_id": getattr(request.state, "request_id", None),
    }


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(_body(request, exc.code, exc.message, exc.field_errors), status_code=exc.status)

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        return JSONResponse(_body(request, f"http_{exc.status_code}", str(exc.detail)), status_code=exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        fields: dict[str, str] = {}
        for err in exc.errors():
            fields[".".join(str(p) for p in err["loc"] if p != "body")] = err["msg"]
        return JSONResponse(_body(request, "validation_error", "Invalid request", fields), status_code=422)

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
        # Never leak internals; the request_id lets support find the log line.
        return JSONResponse(_body(request, "internal_error", "Something went wrong"), status_code=500)
