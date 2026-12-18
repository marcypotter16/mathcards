# Mathcards — Headless-first development plan

Discussion summary, 13 December 2026.

## Direction

Build a playable local match that runs without Raylib before continuing networking or reorganizing the renderer. Preserve the mathematical engine and the existing action-based approach.

The current game uses separate player boards. The round economy and turn rules below supersede the earlier shared construction cell and scoring proposal.

The first milestone is two players completing consecutive legal turns, with printed hands, boards, and remaining actions.

## Ownership and responsibilities

Reduce the number of objects that independently track the same information. Each piece of mutable gameplay data should have one owner.

| Component | Responsibility |
|---|---|
| `GameState` | Authoritative cards, players, zones, active ring/category, current player, and action budget |
| `Match` | Validate and resolve actions, record accepted actions, and advance turns |
| `GameAction` | Describe a requested move and implement its rules through one execution path |
| `RandomBot` | Choose an action from the legal actions available to it |
| `MatchState` | Connect gameplay, input, presentation, and bot timing |
| `Renderer` | Own graphical card instances, layout, animation, and mouse interaction |

Boards should exist in one canonical location, such as each player's state. Card zones can store card IDs that refer to the central card data collection.

Separate card data, including mathematical values and effects, from graphical cards containing textures, positions, tweens, and dragging state. The rules must be usable without creating graphical cards or initializing Raylib.

## One action path

Keep actions such as drawing, playing a card, applying an operator, and ending a turn. Route both human and bot actions through `Match.submit(action)`.

1. Validate the action against the authoritative state.
2. Reject invalid actions with a useful reason and no state changes.
3. Apply an accepted action once.
4. Record the action.
5. Advance the turn when explicitly requested or when its action budget is exhausted.
6. Return the result for presentation or logging.

Make the turn transition atomic. Switching the active player and resetting the action budget belong in the same operation. Give that operation one owner so an explicit end-turn action cannot advance the turn twice.

Use synchronous gameplay execution initially. An ordinary local action does not need an asynchronous task or a simulated network request. Asynchronous formula rendering can remain independent of this flow.

## State and serialization

Maintain one implementation of validation and resolution. Avoid separate gameplay implementations in `apply()` and `apply_ser()`, or in their validation counterparts.

Serialization should encode and decode data at a boundary. A serialized representation should not require a second rules engine.

Keep player-specific views for hiding private information when needed. Views should not mutate authoritative card data. If the renderer compares old and new views, use independent snapshots of the relevant values and card IDs so later mutations do not silently change both views.

## First implementation sequence

1. Establish plain gameplay state and card data that can be used without graphics.
2. Implement synchronous submission, validation, action resolution, and atomic turn changes.
3. Script a short match using the current board setup and print the state after each action.
4. Connect a simple bot through the same submission path.
5. Verify repeated turns and important invalid moves.
6. Reconnect graphical input and rendering once the rules work reliably.

Start with only the actions needed to exercise a complete turn. Add effects incrementally, using the existing mathematics library. Defer file moves and broad folder reorganization until the responsibilities are established.

## Verification goals

- Players can take consecutive turns and voluntarily end their turns.
- Exhausting the action budget advances the turn exactly once.
- An action from the wrong player is rejected.
- Playing a card requires the player to own it in the appropriate source zone.
- Invalid targets and empty-deck draws are rejected without changing state.
- Card movement preserves zone consistency. A card cannot accidentally occupy two zones or disappear.
- Legal-action enumeration includes only actions that pass validation.
- The bot handles a lack of playable moves, for example by ending its turn.
- Headless execution works without a window or graphics initialization.

Use short deterministic scenarios first, then longer bot simulations to expose turn and zone consistency problems.

## Renderer simplification after the headless milestone

The direction started in `new_manager.py`, including `compute_hand_layout()`, is useful. Layout calculations can be ordinary functions returning target positions and rotations.

Let one renderer own a pool of graphical cards keyed by card ID. Moving a card between zones changes its target layout while preserving its graphical instance.

Hand, board, deck, and discard managers can gradually become layout functions, hit-testing functions, or small widgets. Specialized ring and category widgets can remain where their interaction state justifies them. Keep the application state manager, tweening, and formula renderer where they serve clear responsibilities.

Use a direct gameplay flow from input to action submission to view synchronization. Avoid global event subscriptions for core rule execution. Choose one reconciliation path for card placement and animation so an immediate synchronization cannot cancel an animation started elsewhere.

## Findings from the initial review

These observations refer to the code inspected during the discussion and should be checked against later edits.

- A headless check reproduced divergent serialized boards. Card placement changed `gss.boards`, while the player's board and resulting bot view still showed an empty slot.
- A headless check reproduced an illegal draw in the legal-action list. Validation returned `(False, reason)`, but the code tested the tuple itself, which is truthy. Unpack and check the boolean.
- Turn switching and action-budget resetting were split across end-turn logic and a separately emitted start-turn action.
- Some placement validation omitted the check that the card belonged to the player's hand.
- Player views retained mutable state references, making old/new comparisons unreliable.
- Gameplay and graphics were coupled through graphical card construction and mutations such as `is_playable` during view generation.

The review did not validate a complete graphical match or comprehensively audit the mathematical engine.

## Round economy and turns

Each player starts their turn by selling all pending zeros for five coins each and drawing up to two cards from their deck for free. Moving a zero from your own board to your cash-in zone costs one action. It sells at the start of your next turn and then goes to your discard pile. The first player to sell three zeros wins the round. Coins are intended for item purchases throughout the match. The item shop and spending rules are future work.

Card ring conversions are public moves, including conversions from a hand. Both players can review them in the conversion log. Operators can target either player's board and cash-in area. All targets for a single operator must belong to the same player, and the first target determines where the result goes. For example, adding a board element to a pending zero can block its sale. At settlement all cards in that player's cash-in area go to discard, and only the remaining zeros pay out.

## Networking later

The current game starts in ZZ and offers integer, rational and modular rings.
Polynomial destinations and sample cards are disabled. Quotient By opens a separate
ideal or cyclic subgroup builder with integer generators, then forms a RingQuot.
The gold recognition indicator allows an explicit, free change to a verified
equivalent representation. View as Integers resets the active ring and all
in-play number cards to ZZ, floors fractions, and clears the previous morphism
chain. It supplies a way to construct larger moduli after returning to ZZ.
Inversion destroys a nonunit and chains through adjacent nonunits on that board
or within that cash-in tray. Units and empty slots stop the reaction.

Once the local game works, reuse the same `Match` implementation on the server. Clients send action requests. The server validates and resolves them, then returns player-specific views.

Existing serialization work can be reused at that boundary. The local bot can continue choosing actions directly without acting as a fake network server.
