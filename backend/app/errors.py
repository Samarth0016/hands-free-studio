class SetupError(Exception):
    """Needs a credential or account fix. The run waits and resumes by itself; no attempt is used up."""


class QuotaError(Exception):
    """An allowance is used up, or a service is overloaded. The run waits, then resumes by itself; no attempt is used up."""

    def __init__(self, message: str, wait_minutes: int = 60):
        super().__init__(message)
        self.wait_minutes = wait_minutes
