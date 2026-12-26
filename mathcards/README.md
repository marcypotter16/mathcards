# Local game and graphical state preview

`python main.py` opens the title menu recovered from the shaders branch.
**Play** starts a fresh local game against the random bot, with shuffled
operation and spell decks, five cards in each hand, empty boards and ZZ as the active ring.
The opening deal replaces the first player's initial turn draw.
**Build Deck** saves the player's selection of operations and spells locally.
Options is disabled.
Use `python main.py --preview` to open the existing sample table directly;
`--capture` also continues to use that sample for rendering checks.

The recovered morphism constructor can be launched separately.

```powershell
.venv\Scripts\python.exe -m mathcards.morphism
```

This opens a demo from ZZ to ZZ/6. Click each image slot to open its element
editor, then use Clear All, Close, or Confirm Morphism. Confirmation prints
the generator-to-image mapping and closes the demo.

The constructor uses the table's cream, green and gold palette. For another pair of rings, create
`MorphismConstructorState(tfr, domain, codomain, on_complete=callback, font=font)`
from `mathcards.morphism`. Call `update(dt)` before rendering, draw with
`render()` in a 1600 by 1000 logical canvas, and call `unload()` on exit.
The `closed` flag signals completion or cancellation. The callback receives
the assigned images. Integer, fraction, and polynomial input widgets were
recovered from the shaders branch. Confirmation validates a unital ring map,
including the source's modulus or polynomial quotient relation.

Click the **Change Ring** spell in hand to open the constructor above the blurred
table. Select a destination with the arrow buttons and adjust a modular ring's
modulus with the minus and plus buttons. Click an image to edit it. Casting
discards the spell and costs one action. Cancelling leaves the game state intact.
This spell requires CRing. Destinations include ZZ, QQ and modular rings.
The current game starts in ZZ and omits polynomial cards and destinations.
Unsupported source rings show a validation message.

**Quotient By** opens its own ideal builder without selecting board cards.
Type integer generators separated by commas. For instance, 6, 9 generates (3)
in ZZ. In the additive category the same controls construct a cyclic subgroup.
The preview shows the constructed quotient before casting. Cancel closes the
builder without spending the spell or an action. Casting costs one action.
The builder preserves the `RingQuot` and the entered generators. Its modular
model handles arithmetic internally. Quotients of localized integers remove
the inverted prime factors from the modulus. The builder requires a nonzero
integer generator and rejects quotients that produce the zero ring. Available
in-play elements convert through the quotient map.

Click the gold **!** beside the active ring to inspect a recognized
isomorphism. The panel shows the source, target, and canonical generator
images. Apply it to transport cards whose ring matches the active ring in
every zone, preserving their IDs and pending cash-ins. The change costs
no action points and appears in the conversion log (**L**).

**View as Integers** returns the active ring and all ring cards in both hands,
boards and cash-in trays to ZZ. Residues use their stored representatives.
Fractions use floor, including negative values. This spell clears the previous
morphism chain. For example, return from ZZ/12 to ZZ, then enter 30 in the ideal builder to
construct ZZ/30. Both spells cost one action and are available to the bot.

**Inversion** in CRing inverts units. A nonunit target explodes into its owner's
discard pile and triggers adjacent nonunits in both directions. Empty slots and
units stop the reaction. Trays use their own left-to-right order. The operator
is discarded and costs one action for the whole reaction.

The latest morphism appears beside the central ring display. Casting automatically
converts ring cards in both hands, both boards and cash-in trays wherever a map is
available. Cards without a conversion retain their ring and value. Cards already
in the destination ring become playable when the active ring matches.
The ring-drop interaction remains available for individual conversions.
Successive selected maps compose when converting a card from an earlier ring.
The bot also chooses validated Change Ring moves.

Run from the repository root.

```powershell
.venv\Scripts\python.exe main.py
```

- **D** draws a card for the local player through the headless action.
- **Left-click your deck** to draw one card for one action.
- **End turn** button passes the turn, including when you have no actions left.
- **E** ends your turn. The opponent then chooses random legal moves.
- **R** starts a fresh game (or resets the sample with `--preview`).
- **Left-drag** moves an element from your hand to a board slot.
- **Click an operator or spell** in your hand to start selecting targets.
- **Click board cards** to select them in order. Click again to deselect.
- **Enter** or the **Play** button confirms the selected action.
- **Right-click** cancels a drag or target selection.
- **Right-click either discard pile** to inspect its cards, newest first. Use the wheel or arrow keys to change pages.
- **Escape** pauses, resumes, or closes the pile inspector. Both overlays suspend bot moves.
- **Drag your board zero to Cash in** to spend one action. Both players can target the visible card there. At the start of your next turn the tray is discarded and each remaining zero sells for five coins. Sell three to win the round.

This is a rendering preview with element placement and operator/spell resolution.
In a regular match, each turn starts with a generated element from the active
ring and a card from the player's deck if one is available. The scripted preview
uses its sample decks. A gold slot outline indicates a legal drop and red indicates
an illegal one. Rejected drops return the card to its hand position.
The sample hand includes integer and fraction cards to exercise their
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
.venv\Scripts\python.exe -B -m mathcards.preview --capture mathcards/artifacts/preview.png --exercise
.venv\Scripts\python.exe -B -m unittest mathcards.test_card_manager mathcards.headless.test_headless
.venv\Scripts\python.exe -B -m mathcards.check_drag_preview
```

The first command waits for formulas, saves the initial table, applies a draw and
a multiplication, checks visual reuse and the fresh result ID, then saves
`preview_after.png`. Both captures use the logical 1600 by 1000 canvas.
The interaction check feeds scripted pointer frames through the real Raylib
renderer and headless rules. It saves dragging, accepted/rejected drop targets,
operator selections, and the resulting board. It also checks ordered targets,
targetless spells, deselection, state preservation, cancellation, and visual reuse.
