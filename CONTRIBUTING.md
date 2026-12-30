# Contributing to Fly World

Thanks for your interest in contributing.

## Development setup

Fly World requires macOS and Python 3.12 for the desktop application.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python fly_world.py
```

## Tests

Run the Python model tests and the web-engine tests from the repository root:

```sh
.venv/bin/python -m unittest -v test_native_model
node --test engine.test.mjs
```

## Guidelines

- Keep changes focused and describe the behavior they affect.
- Add or update tests for bug fixes and new behavior.
- Do not commit `.venv/`, `local/`, or local experiment state.
- Do not commit secrets or machine-specific configuration.
- Open a pull request with a concise summary and the test commands you ran.
