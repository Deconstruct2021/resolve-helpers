"""Obtain the ``resolve`` object.

Inside Resolve the scripting introduction says ``resolve`` is already defined.
This checks the script globals and builtins for an object with
``GetProjectManager``. Otherwise it imports ``DaVinciResolveScript`` and calls
``scriptapp("Resolve")``, which is the example in that introduction.
"""

from __future__ import annotations

import importlib

from resolve_helpers.errors import ResolveHelpersError


def connect_resolve(injected: object = None, module: object = None) -> object:
    if _is_resolve(injected):
        return injected
    if module is None:
        try:
            module = importlib.import_module("DaVinciResolveScript")
        except ImportError as exc:
            raise ResolveHelpersError(
                "Could not import DaVinciResolveScript. From the Scripts menu, "
                "Resolve should already provide a resolve object. From an external "
                "Python, the Modules directory that ships with Resolve has to be on "
                "PYTHONPATH, and Resolve has to be running. See the README."
            ) from exc
    scriptapp = getattr(module, "scriptapp", None)
    if not callable(scriptapp):
        raise ResolveHelpersError("DaVinciResolveScript has no scriptapp function.")
    try:
        app = scriptapp("Resolve")
    except Exception as exc:
        raise ResolveHelpersError(f"scriptapp('Resolve') failed: {exc}") from exc
    if not _is_resolve(app):
        raise ResolveHelpersError(
            "scriptapp('Resolve') did not return a Resolve object. Resolve has to "
            "be running. For a script started outside Resolve, the scripting "
            "introduction says external scripting is configured in DaVinci Resolve "
            "Studio under Preferences > System > General."
        )
    return app


def _is_resolve(value: object) -> bool:
    if value is None:
        return False
    getter = getattr(value, "GetProjectManager", None)
    return callable(getter)
