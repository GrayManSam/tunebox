# Contributing

Thanks for helping. Bug reports, measurements from unusual hardware and fixes
are all welcome.

## Before you start

- For anything bigger than a small fix, open an issue first so we can agree on
  the approach.
- Keep changes focused: one fix or feature per pull request.

## Set up

```sh
git clone https://github.com/GrayManSam/tunebox && cd tunebox
uv venv && uv pip install -e '.[dev]'
```

## Check your change

```sh
.venv/bin/pytest -q
.venv/bin/ruff check src tests docs
```

Tests must not need audio hardware or touch the real PipeWire setup. Use the
patterns in `tests/`: a simulated speaker for measurement, a fake PipeWire for
routing, and `run_test()` for the wizard. The test suite points
`XDG_CONFIG_HOME` and `XDG_STATE_HOME` at temporary folders, so your own config
is safe.

If you change the wizard's look, regenerate the screenshots with
`python docs/assets/screenshots.py` and include them.

## Reporting a bug

Please include:

- your distribution, `pipewire --version` and `wireplumber --version`,
- `tunebox status` and `tunebox list` output,
- what you did, what you expected and what happened.

`tunebox list` shows device node names. For USB devices these can contain a
serial number, so edit them out if you'd rather not share them.

## Style

Python 3.10+, type hints, 100-character lines (Ruff enforces this). Write user
messages in plain words and say what to do next.
