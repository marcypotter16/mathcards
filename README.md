# Mathcards

Python 3.14 card-game prototype using the Raylib 6 bindings.

The active implementation lives in `mathcards/`. `mathematics/` contains the shared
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
and R starts a fresh match.

Use **Build Deck** to choose the operation and spell cards for your deck.
The opening hand contains three cards from the deck and two generated ring
elements. At each subsequent turn start, the player gets one random element
of the active ring and one deck card if the deck has any left.

Quotients and localizations keep their constructed form in the active ring.
A gold **!** beside the ring opens a panel with recognized equivalent models
and their maps. For example, localizing **ZZ/12** at **2** keeps the displayed
localization until you apply the isomorphism to **ZZ/3**. The map sends **1/2**
to **2**. The element **3/1** already counts as zero in the localization.
**Apply isomorphism** changes the representation for free. **Cancel** or
**Esc** closes the panel. Use the arrows when there is more than one model.

Recognition covers integer and nested modular quotients, modular
localizations, localization at a unit, combined localizations over the
integers, localization at an integer and its squarefree part, and quotients of
localized integers by nonzero integer ideals. The engine provides both
directions of each recognized map. Constructions that yield the zero ring
are rejected in play.

Play **R × S** to build a product with the active ring as its left factor.
Enter `ZZ`, `QQ`, a modulus from 2 through 9999, or `0` for the zero factor.
The spell uses a unital map into the product when available. Otherwise it
sends elements of the active ring to `(a, 0)`. In **Quotient By**, click the
denominator’s **?** and enter the generators. For a product, separate the
two factor ideals with a semicolon, for example `4; 6`. The usual
**Localize** spell accepts a pair as its target.

The gold **!** can show product symmetry, regrouping, componentwise quotients,
zero-factor elimination, idempotent decomposition, and componentwise
localization. A zero factor is allowed when the full ring is nonzero.
**Tensor Product** forms a tensor over ZZ, with the underlying additive
groups as ZZ-modules and the usual multiplication on pure tensors.
The gold **!** exposes the tensor unit, cyclic gcd models, integer quotient
and localization base changes, symmetry, and associativity. For example,
tensoring ZZ/12 with ZZ/18 gives ZZ/6. Tensoring with QQ kills torsion and
leaves one QQ factor per rational rank for the supported products.
The spell rejects an entirely zero tensor product.

See [the implementation guide](mathcards/README.md) for the code structure and
current limitations.

## Checks

```powershell
uv run python -m unittest mathcards.test_card_manager mathcards.headless.test_headless mathcards.headless.test_isomorphism mathcards.headless.test_products
uv run python -m mathematics.test
uv run python -m mathcards.check_drag_preview
```

## Recovery

The local branch `archive/pre-rewrite-cleanup-2026-12-14` preserves the full staged
project immediately before the legacy cleanup, including the then-current rewrite.
Its snapshot commit is `d0c868f`.
