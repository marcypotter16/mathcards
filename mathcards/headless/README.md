# Headless card and action classes

The state retains the separate hands, decks, discard piles, and boards dictionaries.
Each board is a list of independent `Slot()` instances. Cards are plain data stored
in `all_cards`, keyed by integer IDs. Use `state.add_card(card)` to register a new
card and then put its ID in a zone.

`make_card("operators", "addition")` copies a database template. Operators receive
a list of ring element cards and return a mathematical value. Spell effects receive
the state and a list of target IDs. Spell validators must check legality without
changing state, and effects must complete failure checks before changing state.
There is no automatic rollback for arbitrary custom effect code.

Call `action.can_apply(state)` for a boolean and rejection reason.
`action.apply(state)` also validates and raises `ValueError` on an illegal move.
`state.get_legal_moves(player_id)` returns validated actions.

## Resolution choices

- An operator discards itself and all targets, then creates a result with a fresh ID.
  The result takes the first target's place on the board or in the cash-in tray.
  Targets go to their owner's discard pile. The operator goes to the actor's.
- Targets must be distinct ring element cards from one player's board and tray.
  Either player can be targeted. Operators require targets in the active ring.
- Moving a board zero to cash in costs one action. At the start of its owner's
  next turn the tray is discarded. Each remaining zero pays five coins and
  counts toward the three sales needed to win.
- Subtraction preserves target order. Legal moves include different result slots
  for commutative operators too.
- Draws, placements, operators, and spells cost one action. A multi-card draw uses
  the requested amount and costs one action.
- Ring conversion is free and applies to the actor's hand or board cards while
  actions remain. It converts into the active ring and retains the card's ID.
  Ring-change steps are free effect helpers and are not ordinary legal moves.
- Inverting a nonunit destroys it and chains through adjacent nonunits in that
  board or cash-in tray. Units and empty slots stop propagation.
- Only `EndTurnAction` changes the turn and resets the next player's budget to
  three. Ordinary actions do not automatically end the turn. The future Match
  should submit an end-turn action when the budget reaches zero.

The old UI events, serialized rule duplicates, and separate start-turn action are
absent. The old unimplemented discard-to-draw placeholder is omitted pending its
rules. Match orchestration remains separate work.

## Checks

From the repository root, run

```powershell
.venv\Scripts\python.exe -B -m unittest mathcards.headless.test_headless -v
```

Tests cover consecutive turns, card ownership, rejected moves, result creation,
target order, effects, conversion, legal moves, and a seeded sequence of 200 actions.
They also check that importing this code does not load Raylib or the old entities.
