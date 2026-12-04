"""Speaking through the screen reader (NVDA) using the Prism library.
If the library is missing, SPEAKER stays None and the client works without speech."""

# Speech through the screen reader (NVDA). If the library is missing,
# the client still works, it just won't speak new messages.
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
