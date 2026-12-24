import socket

import httpx
import httpx2


class SetupError(Exception):
    """Needs a credential or account fix. The run waits and resumes by itself; no attempt is used up."""


class QuotaError(Exception):
    """An allowance is used up, or a service is overloaded. The run waits, then resumes by itself; no attempt is used up."""

    def __init__(self, message: str, wait_minutes: int = 60):
        super().__init__(message)
        self.wait_minutes = wait_minutes


def pause(error: BaseException) -> tuple[str, int] | None:
    """Why and for how many minutes a run should wait, when a failure is nobody's mistake or needs a fix from outside. None when it is a real failure."""
    if isinstance(error, SetupError):
        return str(error), 15
    if isinstance(error, QuotaError):
        return str(error), error.wait_minutes
    seen: BaseException | None = error
    while seen:  # libraries wrap the connection error in their own
        if isinstance(seen, (socket.gaierror, httpx.ConnectError, httpx.ConnectTimeout, httpx2.ConnectError, httpx2.ConnectTimeout)):
            return "No internet connection right now", 5
        seen = seen.__cause__ or seen.__context__
    return None
