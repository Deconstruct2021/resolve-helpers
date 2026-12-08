"""Errors the command line turns into a non-zero exit code."""


class ResolveHelpersError(Exception):
    """A problem the user can correct, or a Resolve call that returned failure."""
