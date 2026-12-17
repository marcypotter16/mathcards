from __future__ import annotations

from copy import deepcopy
from typing import TYPE_CHECKING, Any

from mathematics.base import Category
from mathematics.ring import ZZ, LocalizationElement
from rewrite.headless.card import (
    Card,
    CardId,
    OperatorCard,
    RingElementCard,
    SpellCard,
    Validation,
)

if TYPE_CHECKING:
    from rewrite.headless.state import GameState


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
    # ZZ has no finite element table for the generic mult_inv implementation.
    if isinstance(card.ring, ZZ):
        result = card.current_value if card.current_value in (-1, 1) else None
    else:
        result = card.ring.mult_inv(card.current_value)
    if result is None:
        raise ValueError(f"{card.current_value} is not invertible in {card.ring}")
    return result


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


ALL_BASE_CARDS = {
    "operators": {
        "addition": OperatorCard("addition", "n-ary", addition_fn, ordered_targets=False),
        "subtraction": OperatorCard("subtraction", 2, subtraction_fn),
        "multiplication": OperatorCard(
            "multiplication", "n-ary", multiplication_fn,
            requires_multiplication=True, ordered_targets=False,
        ),
        "inversion": OperatorCard(
            "inversion", 1, inversion_fn, requires_multiplication=True,
        ),
    },
    "spells": {
        "localize": SpellCard("localize", 1, localize, can_localize),
        "category cring": SpellCard("category cring", 0, category_cring),
    },
}


def make_card(group: str, name: str) -> Card:
    """Copy a template so distinct IDs never share mutable card data."""
    return deepcopy(ALL_BASE_CARDS[group][name])
