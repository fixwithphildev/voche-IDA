"""Errors that services raise and routes turn into an answer."""


class ApprovalError(Exception):
    """Something this person may not do, or that can't be done now. The message is for them to read."""

    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
