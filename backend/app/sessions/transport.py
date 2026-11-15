"""Staged transport sink abstraction separating session secrets from metadata."""

from abc import ABC, abstractmethod
from typing import Protocol

from fastapi import Response


class TokenTransportSink(Protocol):
    """Protocol defining the staged token sink interface."""

    def stage(self, raw_token: str) -> None:
        """Stage the raw token in private memory during the uncommitted transaction."""
        ...

    def discard(self) -> None:
        """Discard and zero out the staged token on transaction rollback."""
        ...

    def publish_after_commit(self) -> None:
        """Publish the token to the transport mechanism strictly after db.commit()."""
        ...


class BaseStagedTokenSink(ABC):
    """Base class enforcing two-stage staging and commit-gated publishing."""

    __slots__ = ("_is_discarded", "_is_published", "_staged_token")

    def __init__(self) -> None:
        self._staged_token: str | None = None
        self._is_published: bool = False
        self._is_discarded: bool = False

    def stage(self, raw_token: str) -> None:
        """Stage the raw token in private memory during the uncommitted transaction."""
        if self._staged_token is not None or self._is_published or self._is_discarded:
            raise RuntimeError("Token sink cannot be re-staged or reused.")
        self._staged_token = raw_token

    def discard(self) -> None:
        """Discard and zero out the staged token on transaction rollback."""
        self._staged_token = None
        self._is_discarded = True

    @abstractmethod
    def publish_after_commit(self) -> None:
        """Publish the token to the transport mechanism strictly after db.commit()."""
        ...


class WebCookieTransportSink(BaseStagedTokenSink):
    """Staged sink writing an HttpOnly, Secure, SameSite=Lax cookie strictly post-commit."""

    def __init__(
        self,
        response: Response,
        *,
        max_age_seconds: int,
        secure: bool = True,
    ) -> None:
        super().__init__()
        self._response = response
        self._max_age = max_age_seconds
        self._secure = secure

    def set_max_age_seconds(self, max_age_seconds: int) -> None:
        """Set the cookie lifetime while the token is staged but unpublished."""
        if self._is_discarded or self._is_published or self._staged_token is None:
            raise RuntimeError(
                "Cookie lifetime can only change while a token is staged."
            )
        if max_age_seconds < 1:
            raise ValueError("Cookie max-age must be at least one second.")
        self._max_age = max_age_seconds

    def publish_after_commit(self) -> None:
        """Set the session cookie on the FastAPI Response object."""
        if self._is_discarded or self._staged_token is None:
            raise RuntimeError("Cannot publish: sink was discarded or never staged.")
        token = self._staged_token
        self._staged_token = None
        self._is_published = True

        self._response.set_cookie(
            key="uc_session",
            value=token,
            max_age=self._max_age,
            httponly=True,
            secure=self._secure,
            samesite="lax",
            path="/",
        )


class MobileMemoryTokenSink(BaseStagedTokenSink):
    """Staged sink exposing the token strictly post-commit for JSON assembly."""

    def __init__(self) -> None:
        super().__init__()
        self._extracted_token: str | None = None

    def __repr__(self) -> str:
        return "<MobileMemoryTokenSink: [WRITE-ONLY SINK]>"

    def publish_after_commit(self) -> None:
        """Mark the staged token as committed and ready for single extraction."""
        if self._is_discarded or self._staged_token is None:
            raise RuntimeError("Cannot publish: sink was discarded or never staged.")
        self._extracted_token = self._staged_token
        self._staged_token = None
        self._is_published = True

    def extract_token_for_response(self) -> str:
        """Extract the published token for JSON assembly. Must be called after publish."""
        if not self._is_published or self._extracted_token is None:
            raise RuntimeError(
                "Token is not published. Call publish_after_commit() after successful db.commit()."
            )
        token = self._extracted_token
        self._extracted_token = None  # Single-use extraction
        return token


class TestingTokenSink(BaseStagedTokenSink):
    """Test-only sink allowing unit tests to verify staging and publishing behavior."""

    __test__ = False

    def __init__(self) -> None:
        super().__init__()
        self.published_token: str | None = None

    def publish_after_commit(self) -> None:
        if self._is_discarded or self._staged_token is None:
            raise RuntimeError("Cannot publish: sink was discarded or never staged.")
        self.published_token = self._staged_token
        self._staged_token = None
        self._is_published = True
