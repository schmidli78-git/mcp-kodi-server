# Contributing

## Development setup

```bash
git clone https://github.com/schmidli78-git/mcp-kodi-server.git
cd mcp-kodi-server
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

## Running tests

```bash
pytest
```

The tests run without a Kodi installation; all Kodi JSON-RPC communication
is mocked.

## Code style

```bash
ruff check src tests
ruff format src tests
```

## Pull requests

- Keep tool names, parameters and return formats stable; changes to the
  public interface must be justified and documented.
- Add tests for new or changed behaviour.
- Documentation must be provided in both German and English.