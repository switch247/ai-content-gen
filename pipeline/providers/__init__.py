"""Model providers. Every call returns data plus the metadata the run log needs."""

from __future__ import annotations


class ProviderError(RuntimeError):
    def __init__(self, message: str, status: int | None = None, retry_after: float | None = None):
        super().__init__(message)
        self.status = status
        self.retry_after = retry_after
