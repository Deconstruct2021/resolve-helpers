# Contributing

These are small Python scripts. The runtime code uses the standard library only. pytest is the development dependency.

Use Python 3.10 or newer.

```bash
python -m pip install -e ".[dev]"
python -m pytest
```

On Windows, quote `".[dev]"` so the shell does not treat the brackets as a glob.

Put sequence detection, CSV reading and writing, sidecar reading, and timecode maths in the pure Python modules. Keep calls to Resolve in `resolve_helpers/resolve_calls.py` and `resolve_helpers/connection.py`. Tests should not need Resolve. Use the fake objects in `tests/fakes.py` when a test has to walk a project, a media pool, or a timeline.

New behaviour needs a unit test. The test should say what the input is and what the result is.

Do not add private information. That includes machine names, internal project names, personal paths, email addresses, and usernames. The author name to use is Deconstruct.

Open a pull request to `main`.
