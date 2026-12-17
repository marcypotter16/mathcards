# Graphical state preview

Run from the repository root.

```powershell
.venv\Scripts\python.exe main.py
```

- **D** draws a card for the local player through the headless action.
- **E** ends your turn. The opponent then chooses random legal moves.
- **R** resets the sample state.
- **Left-drag** moves an element from your hand to a board slot.
- **Click an operator or spell** in your hand to start selecting targets.
- **Click board cards** to select them in order. Click again to deselect.
- **Enter** or the **Play** button confirms the selected action.
- **Right-click** cancels a drag or target selection.
- **Right-click either discard pile** to inspect its cards, newest first. Use the wheel or arrow keys to change pages.
- **Escape** pauses, resumes, or closes the pile inspector. Both overlays suspend bot moves.
- **Drag your board zero to Cash in** to spend one action. Both players can target the visible card there. At the start of your next turn the tray is discarded and each remaining zero sells for five coins. Sell three to win the round.

This is a rendering preview with element placement and operator/spell resolution.
Both players draw up to two cards for free at turn start. A gold slot outline indicates a legal drop and red indicates
an illegal one. Rejected drops return the card to its hand position.
The sample hand includes integer, fraction, and polynomial cards to exercise their
appearance. Their printed rings are preserved, even when they differ from the
active ring.

## Follow the code in this order

1. `preview.py` constructs a headless state, owns the Raylib window and Typst
   renderer, and applies the few keyboard actions.
2. `new_renderer.py` synchronizes a pool of visible cards by ID and lays out the
   hands, boards, and piles. It never applies an action.
3. `card_visual.py` draws a headless card using Raylib, a font, and the Typst
   renderer. Formula compilation happens in the existing worker pool. Texture
   uploads, card baking, and cleanup happen on the main thread.
   The shared compiler is in `formula_renderer.py`, and `settings.py` resolves
   the bundled font, artwork, and cache paths relative to the project.
4. `card_manager.py` handles pointer interaction over the renderer's card pool.
   It borrows the visuals and owns only draw order, hover, and drag capture.
   Its input is a logical pointer position and explicit button transitions.
   It returns a `CardDrop` or `CardClick`, without applying rules or sending global events.

The renderer stores the selected operator/spell ID and an ordered list of target
IDs. Selecting cards changes only that prospective action. The banner validates
it through the existing headless action and explains why it cannot be played.
Confirmation goes through the preview's same validation/apply/sync path as drops.
Targets are numbered because subtraction order and the result slot depend on it.
Targetless spells can be confirmed immediately. A state synchronization or
cancellation clears the selection, and dragging is disabled while selecting.
Ring-changing spells update the ring display. Localization requires a nonzero element. Drop an element on the ring to convert it. Press **L** to see both players' conversions this round, newest first.

Each visual has a `home` pose set by layout and a current `pose` used for drawing.
The manager moves the current pose toward home, or toward a lifted hover pose.
During a drag, it follows the pointer while preserving the grab offset. A drop
goes through `renderer.action_for_drop()` to produce a headless action, which the
preview validates and applies. A successful synchronization changes the home pose
to the board slot. A rejected drop leaves home unchanged, so the card returns.

Only element cards in the local player's hand or board are draggable, and only while that
player has actions left. Other hand cards can be hovered. Turn changes, reset,
right-click, loss of focus, or release outside the canvas clear drag capture.
The viewport function is shared by drawing and mouse-coordinate conversion.

The flow is `action.apply(gs)`, then `renderer.sync(gs)`. Each frame calls
`renderer.update()` before drawing the table. The update finishes pending formula
loads and bakes changed cards before the main render target is active.

The card pool contains visible faces only. Opponent hands and decks use a shared
back texture. Visuals whose IDs remain visible are reused, and their appearance
snapshots detect changes to mutable card data.

The colors and formula layout follow the existing cards. Cream panels, restrained
dividers, and the green table borrow from the local Figma export.

The default window is 1920 by 1080, configured by `WINDOW_SIZE` in `settings.py`.
Card faces are baked at twice their logical resolution, with transparent padding
for glow. Formula images use 360 PPI. Formula textures, card faces, card backs,
the font atlas, and the main canvas all use bilinear filtering.

`card_effects.py` restores the original hover glow and perspective tilt, using
the current card pose and logical mouse position. The GLSL files in `shaders/`
were recovered from the pre-cleanup branch. `glow.vs` and `glow.fs` are active.
The alternative `holo_glow.fs` is preserved too, but is not enabled by default,
matching the old shader initialization. Shader uniforms retain the CFFI pointer
calls required by pyray.

## Reproduce the rendering check

```powershell
.venv\Scripts\python.exe -B -m rewrite.preview --capture rewrite/artifacts/preview.png --exercise
.venv\Scripts\python.exe -B -m unittest rewrite.test_card_manager rewrite.headless.test_headless
.venv\Scripts\python.exe -B -m rewrite.check_drag_preview
```

The first command waits for formulas, saves the initial table, applies a draw and
a multiplication, checks visual reuse and the fresh result ID, then saves
`preview_after.png`. Both captures use the logical 1600 by 1000 canvas.
The interaction check feeds scripted pointer frames through the real Raylib
renderer and headless rules. It saves dragging, accepted/rejected drop targets,
operator selections, and the resulting board. It also checks ordered targets,
targetless spells, deselection, state preservation, cancellation, and visual reuse.
