#!/usr/bin/env python3
"""Queue Resolve render jobs from a CSV."""

from __future__ import annotations

import sys
from pathlib import Path


def _prepare_import_path() -> None:
    here = Path(__file__).resolve().parent
    for candidate in (here, here.parent):
        if (candidate / "resolve_helpers" / "__init__.py").is_file():
            location = str(candidate)
            if location not in sys.path:
                sys.path.insert(0, location)
            return


def _load_main():
    try:
        from resolve_helpers.commands import render_main
    except ImportError:
        _prepare_import_path()
        try:
            from resolve_helpers.commands import render_main
        except ImportError as exc:
            print(
                "Could not import resolve_helpers. Install this project, or copy "
                "the resolve_helpers folder next to this script.",
                file=sys.stderr,
            )
            raise SystemExit(1) from exc
    return render_main


def main() -> None:
    render_main = _load_main()
    injected = globals().get("resolve")
    raise SystemExit(
        render_main(
            script_dir=Path(__file__).resolve().parent,
            injected_resolve=injected,
        )
    )


if __name__ == "__main__":
    main()
