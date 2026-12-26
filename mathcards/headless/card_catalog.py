"""Author cards here. The catalog feeds the deck builder, game and card faces.

For a Math Card that acts immediately or selects board elements, add a MathCard
under "spells". Give it a stable deck key, a display name, an arity (0, a fixed
count, or "n-ary") and a Typst math formula for its face.

Use category_cring as a targetless example and localize as a targeted example.
The validator reads GameState and selected CardIds and returns (True, None)
or (False, reason). It can run during previews and bot move enumeration, so
keep it free of mutations. The effect receives the same arguments and changes
GameState after validation. Read targets via gs.all_cards[id]. The play action
checks ownership, turn and board targets, then spends the action and discards
the spell. Leave that bookkeeping to the play action.

Operations use OperatorCard and return a value from the selected element
cards. Spells that open a builder use dedicated actions for their extra input.

Add tutor effects under "insights". An InsightCard defines a selection count,
a pure choices(gs, player_id) callback returning card IDs in display order,
and an effect(gs, player_id, selected) callback. See Axiom of Choice below.

Use $...$ for inline Typst math in descriptions and comments, e.g.
description="Choose an element of $ZZ$."
"""
from __future__ import annotations

from collections.abc import Iterable
from copy import deepcopy
from dataclasses import replace
from random import shuffle
from typing import TYPE_CHECKING, Any

from mathematics.base import Category
from mathematics.ring import ZZ, Frac, LocalizationElement
from mathematics.ring_maps import inverse
from mathcards.headless.card import (
    Card,
    CardId,
    ChangeRingCard,
    InsightCard,
    MathCard,
    OperatorCard,
    ProductCard,
    QuotientCard,
    RecursionCard,
    RingElementCard,
    TensorCard,
    Validation,
)

if TYPE_CHECKING:
    from mathcards.headless.state import GameState


def addition_fn(cards: list[RingElementCard]) -> Any:
    ring = cards[0].ring
    result = ring.zero
    for card in cards:
        result = ring.add(result, card.current_value)
    return result


def subtraction_fn(cards: list[RingElementCard]) -> Any:
    return cards[0].ring.sub(cards[0].current_value, cards[1].current_value)


def multiplication_fn(cards: list[RingElementCard]) -> Any:
    ring = cards[0].ring
    result = ring.one
    for card in cards:
        result = ring.multiply(result, card.current_value)
    return result


def inversion_fn(cards: list[RingElementCard]) -> Any:
    card = cards[0]
    return inverse(card.current_value, card.ring)


def is_nonunit(card: RingElementCard) -> bool:
    try:
        inverse(card.current_value, card.ring)
    except (ValueError, ZeroDivisionError):
        return True
    return False


def integer_representative(value) -> int:
    if isinstance(value, Frac):
        if type(value.num) is not int or type(value.denom) is not int:
            raise ValueError("this fraction has no numeric integer representative")
        return value.num // value.denom
    if type(value) is not int:
        raise ValueError("this card has no integer representative")
    return value


def can_view_as_integers(gs: GameState, targets: list[CardId]) -> Validation:
    elements = [card for cid in gs.in_play_cards()
                if isinstance(card := gs.all_cards[cid], RingElementCard)]
    if isinstance(gs.active_ring, ZZ) and all(card.ring == ZZ() for card in elements):
        return False, "all cards and the active ring are already in ZZ"
    try:
        for cid in gs.in_play_cards():
            card = gs.all_cards[cid]
            if isinstance(card, RingElementCard):
                integer_representative(card.current_value)
    except ValueError as error:
        return False, str(error)
    return True, None


def view_as_integers(gs: GameState, targets: list[CardId]) -> None:
    values = {cid: integer_representative(card.current_value)
              for cid in gs.in_play_cards() if isinstance(card := gs.all_cards[cid], RingElementCard)}
    for cid, value in values.items():
        card = gs.all_cards[cid]
        assert isinstance(card, RingElementCard)
        gs.all_cards[cid] = replace(card, ring=ZZ(), current_value=value, base_value=value,
                                   displayed_expression=None)
    gs.active_ring = ZZ()
    gs.ring_maps.clear()


def can_localize(gs: GameState, targets: list[CardId]) -> Validation:
    if gs.active_cat != Category.CRing:
        return False, "localization requires the commutative-ring category"
    if len(targets) != 1:
        return False, "localization requires one target"
    card = gs.all_cards.get(targets[0])
    if not isinstance(card, RingElementCard) or card.ring != gs.active_ring:
        return False, "localization requires an element of the active ring"
    if card.is_zero:
        return False, "cannot localize at zero"
    try:
        localized = LocalizationElement(gs.active_ring, card.current_value)
        if localized.zero == localized.one:
            return False, "localization would produce the zero ring"
    except (ValueError, TypeError, ArithmeticError, NotImplementedError) as error:
        return False, str(error)
    return True, None


def localize(gs: GameState, targets: list[CardId]) -> None:
    ok, reason = can_localize(gs, targets)
    if not ok:
        raise ValueError(reason)
    card = gs.all_cards[targets[0]]
    assert isinstance(card, RingElementCard)
    gs.active_ring = LocalizationElement(gs.active_ring, card.current_value)


def category_cring(gs: GameState, targets: list[CardId]) -> None:
    gs.active_cat = Category.CRing


def axiom_choices(gs: GameState, player_id: str) -> tuple[CardId, ...]:
    return tuple(reversed(gs.decks[player_id][-5:]))


def axiom_of_choice(gs: GameState, player_id: str, selected: tuple[CardId, ...]) -> None:
    (chosen,) = selected
    gs.decks[player_id].remove(chosen)
    gs.hands[player_id].append(chosen)


def hand_choices(gs: GameState, player_id: str) -> tuple[CardId, ...]:
    return tuple(gs.hands[player_id])


def three_cycle(gs: GameState, player_id: str, selected: tuple[CardId, ...]) -> None:
    for _ in selected:
        gs.draw_element(player_id)
    for cid in selected:
        gs.hands[player_id].remove(cid)
        gs.discard_piles[player_id].append(cid)

def ses_choices(gs: GameState, pid: str) -> tuple[CardId, ...]:
    return tuple(gs.decks[pid])

def ses(gs: GameState, pid: str, selected: tuple[CardId, ...]) -> None:
    cid = selected[0]
    gs.decks[pid].remove(cid)
    gs.hands[pid].append(cid)
    shuffle(gs.decks[pid])

def raa(gs: GameState, pid: str, selected: tuple[CardId, ...]) -> None:
    cid = selected[0]
    gs.hands[pid].remove(cid)
    gs.discard_piles[pid].append(cid)
    for _ in range(2):
        gs.hands[pid].append(gs.decks[pid].pop())

def induction(gs: GameState, pid: str, selected: tuple[CardId, ...]) -> None:
    """Draw a card, if another operator has been played this turn, also draw an element"""
    gs.draw_non_element(pid)
    if gs.has_played_operator_this_turn(pid):
        gs.draw_element(pid)
    if gs.has_played_element_this_turn(pid):
        gs.draw_non_element(pid)

def utils_stack(elements: Iterable[str]) -> str:
    rows = ", ".join(f"${element}$" for element in elements)
    return f"#align(center, stack(dir: ttb, spacing: 0.3em, {rows}))"

ALL_BASE_CARDS = {
    "operators": {
        "addition": OperatorCard("addition", "n-ary", addition_fn, ordered_targets=False, formula="+",
                                 description="Just the ordinary sum, takes n arguments. Keep in mind the ambient group though!"),
        "subtraction": OperatorCard("subtraction", 2, subtraction_fn, formula="-",
                                    description="Difference between 2 (ordered) elements. Again keep in mind the ambient group."),
        "multiplication": OperatorCard(
            "multiplication", "n-ary", multiplication_fn,
            requires_multiplication=True, ordered_targets=False, formula="times",
            description="Product of n elements. Can be used only when the current category supports multiplication (e.g. the category of Commutative Rings)"
        ),
        "inversion": OperatorCard(
            "inversion", 1, inversion_fn, requires_multiplication=True, formula="x^(-1)",
            description="Tries to calculate the MULTIPLICATIVE inverse of an element. Requires a category that supports multiplication. If played on an element which is NOT invertible, that element will EXPLODE, along with its non-invertible neighbours. Use with caution.",
            comment="BOOM, the sun explodes - P. Martinetti"
        ),
    },
    "spells": {
        "direct product": ProductCard("Direct Product", formula="R times S",
                                      description="Create a ring $S$ and update the current active ring $R$ with $R x S$"),
        "tensor product": TensorCard("Tensor Product", formula="R times.circle_ZZ S",
                                     description="Create a ring $S$ and update the current active ring $R$ with $R times.circle_ZZ S$"),
        "quotient by": QuotientCard("Quotient Structure", formula="R slash (a)",
                                    ),
        "view as integers": MathCard("Integers", 0, view_as_integers, can_view_as_integers, formula="ZZ",
                                     description="Change the current active ring to $ZZ$, forcing conversion (for example $4/47$ becomes $0$)"),
        "change ring": ChangeRingCard("Change Ring", formula="R arrow.r S", description="Change the current active ring $R$ to $S$ using a non-zero, unital ring morphism $R -> S$. If no such morphism exists, the card is not playable, for example suppose $R = ZZ/(5)$, then any ring morphism to another ring $S$ should send $1 |-> 1$, the available choices for now are: quotients of $ZZ$, $QQ$ (I think), so no such morphism exists."),
        "localize element": MathCard("Localize at Element", 1, localize, can_localize, formula="R_x", description="Change the current active ring $R$ to $R_x = { a/x^n : a in R, n in NN }$ with $x in R$ (non nilpotent)."),
        "category cring": MathCard("category cring", 0, category_cring, formula='text("CRing")', description="Change the current active category to the category of Commutative Unital Rings"),
    },
    "insights": {
        "axiom of choice": InsightCard(
            "Axiom of Choice", 1, axiom_choices, axiom_of_choice,
            formula='\"AC\"',
            description="Look at the top 5 cards of your deck and add 1 of those cards to your hand.",
            comment="One of the few certainties in my life",
        ),
        "3-cycle": InsightCard("3-cycle", 3, hand_choices, three_cycle,
                               formula='(a b c)',
                               description="Discard 3 cards, draw 3 elements."),
        "short exact sequence": InsightCard(
            "Short Exact Sequence", 1, ses_choices, ses,
            formula=utils_stack(("0", "arrow.b", "A", "arrow.b", "B", "arrow.b", "C", "arrow.b", "0")),
            description="Search your deck for any card, put it into your hand, then shuffle.",
            comment="Definitely shorter than long exact sequences, trust me",
        ),
        "reductio ad absurdum": InsightCard(
            "Reductio ad Absurdum", 1, hand_choices, raa,
            formula=utils_stack(("not A tack.r tack.t", "arrow.b", "A")),
            description="Discard a card, then draw 2 cards.",
            comment="Fuck intuitionistic logic",
        ),
        "induction": InsightCard(
            "Induction", 0, hand_choices, induction,
            formula=utils_stack(("P(n)", "arrow.b.double", "P(n+1)")),
            description="""Draw a card. If another operator has been played this turn, also draw an element. 
            If another element has been played this turn, draw a card."""
        ),
        "recursion": RecursionCard(
            "Recursion", formula="f(f(...))",
            description="Choose either discard pile and one operator in it. Move any positive number "
                        "of copies of that operator from the chosen pile to your hand.",
        ),
    },
}


def make_card(group: str, name: str) -> Card:
    """Copy a template so distinct IDs never share mutable card data."""
    return deepcopy(ALL_BASE_CARDS[group][name])
