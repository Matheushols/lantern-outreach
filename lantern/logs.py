import logging
import traceback
from types import TracebackType


class WithoutContents(logging.Formatter):
    """Says which error happened and where, but not its message.

    The message of a database error may contain the row that caused it, with names in it.
    """

    def formatException(
        self,
        ei: tuple[type[BaseException], BaseException, TracebackType | None]
        | tuple[None, None, None],
    ) -> str:
        kind, _, trace = ei
        places = [f"  {frame.filename}:{frame.lineno}" for frame in traceback.extract_tb(trace)]
        return "\n".join([kind.__name__ if kind else "Error", *places])
