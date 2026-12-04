"""Speaking through the screen reader (NVDA) using the Prism library.
If the library is missing, SPEAKER stays None and the client works without speech."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from prism import Backend, Context

# Speech through the screen reader (NVDA). If the library is missing,
# the client still works, it just won't speak new messages.
PRISM_CONTEXT: Context | None
SPEAKER: Backend | None  # None when the library is missing or no screen reader was found
try:
    import prism

    PRISM_CONTEXT = prism.Context()
    SPEAKER = PRISM_CONTEXT.create_best()
except Exception as error:
    PRISM_CONTEXT = None
    SPEAKER = None
    SPEAK_ERROR = str(error)
else:
    SPEAK_ERROR = ""
