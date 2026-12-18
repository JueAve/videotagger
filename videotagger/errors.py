from __future__ import annotations

from typing import Any


class AppError(Exception):
    """Fachlicher Fehler mit HTTP-Status und deutscher Meldung für das Frontend."""

    def __init__(self, status: int, message: str, **extra: Any):
        super().__init__(message)
        self.status = status
        self.message = message
        self.extra = extra
