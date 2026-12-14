# Mathcards

Python 3.14 card-game prototype using the Raylib 6 bindings.

The active implementation lives in `rewrite/`. `mathematics/` contains the shared
algebra library, and `assets/` contains reusable artwork and the local font.

## Setup

```powershell
uv sync
```

Install Typst and make the `typst` command available on PATH for formula rendering.

## Run

```powershell
uv run main.py
```

Drag element cards onto your board. Click an operator or spell, select board
targets, and press Enter to play. Right-click cancels. D draws, E ends the turn,
and R resets the sample match.

See [the implementation guide](rewrite/README.md) for the code structure and
current limitations.

## Checks

```powershell
uv run python -m unittest rewrite.test_card_manager rewrite.headless.test_headless
uv run python -m mathematics.test
uv run python -m rewrite.check_drag_preview
```

## Recovery

The local branch `archive/pre-rewrite-cleanup-2026-12-14` preserves the full staged
project immediately before the legacy cleanup, including the then-current rewrite.
Its snapshot commit is `d0c868f`.
