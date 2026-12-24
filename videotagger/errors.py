from __future__ import annotations

from typing import Any

from .i18n import DEFAULT_LANGUAGE, t, translate


class AppError(Exception):
    """Fachlicher Fehler mit HTTP-Status und Meldung für das Frontend.

    ``key`` ist der Schlüssel der Meldung in ``locales/*.json``, ``params`` füllt ihre Platzhalter.
    ``extra`` geht als zusätzliche Felder an das Frontend.
    """

    def __init__(self, status: int, key: str, params: dict[str, Any] | None = None, **extra: Any):
        self.key = key
        self.params = params or {}
        self.message = t(key, **self.params)  # in der Sprache der Anfrage
        super().__init__(self.message)
        self.status = status
        self.extra = extra

    @property
    def log_message(self) -> str:
        """Meldung für das Log, unabhängig von der gewählten Sprache deutsch."""
        return translate(DEFAULT_LANGUAGE, self.key, self.params)
