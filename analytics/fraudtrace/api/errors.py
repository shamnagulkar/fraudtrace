"""Every error leaves the API in one JSON shape: {timestamp, status, error, message, path}
(the same shape the backend uses, 02 §5), so Spring Boot can pass it on unchanged."""
import datetime as dt
from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from fraudtrace.api.schemas import ApiError
from fraudtrace.tracing.store import SelfTransferSource, SourceNotFound


def error_response(request: Request, status: int, message: str) -> JSONResponse:
    body = ApiError(timestamp=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                    status=status, error=HTTPStatus(status).phrase, message=message, path=request.url.path)
    return JSONResponse(status_code=status, content=body.model_dump())


def validation_message(exc: RequestValidationError) -> str:
    """e.g. "body.window_hours: Input should be less than or equal to 720"."""
    parts = []
    for err in exc.errors():
        where = ".".join(str(x) for x in err.get("loc", ()))
        parts.append(f"{where}: {err.get('msg')}")
    return "; ".join(parts)


def install(app: FastAPI) -> None:
    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        return error_response(request, exc.status_code, str(exc.detail))

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, exc: RequestValidationError):
        return error_response(request, 422, validation_message(exc))

    @app.exception_handler(SourceNotFound)
    async def unknown_source(request: Request, exc: SourceNotFound):
        return error_response(request, 404, str(exc))

    @app.exception_handler(SelfTransferSource)
    async def self_transfer_source(request: Request, exc: SelfTransferSource):
        return error_response(request, 422, str(exc))
