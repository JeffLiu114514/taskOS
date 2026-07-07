from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class TaskOSError(Exception):
    def __init__(self, message: str, status_code: int = 400, code: str = "taskos_error") -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(TaskOSError)
    async def handle_taskos_error(_: Request, exc: TaskOSError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": exc.code, "message": exc.message}},
        )

    @app.exception_handler(ValueError)
    async def handle_value_error(_: Request, exc: ValueError) -> JSONResponse:
        return JSONResponse(
            status_code=400,
            content={"error": {"code": "validation_error", "message": str(exc)}},
        )
