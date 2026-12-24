"""Why CEPI doesn't do something, for whoever asked."""

from typing import Any

from fastapi import status


class Refusal(ValueError):
    """This isn't possible, and nothing was changed.

    The app gets `code` and `values` and writes the text in the person's language (`refusals` in
    its texts); the message is for Claude and the log.
    """

    status = status.HTTP_422_UNPROCESSABLE_CONTENT
    # Seconds until it is worth trying again, if that is known.
    retry_after: int | None = None

    def __init__(self, code: str, message: str, **values: Any) -> None:
        super().__init__(message)
        self.code = code
        self.values = values
