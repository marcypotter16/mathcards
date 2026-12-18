from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
from math import gcd
from typing import TYPE_CHECKING, Any

from mathematics.base import Category
from mathematics.ring import ZZ, ZZn, Frac, LocalizationElement
from mathematics.ring_maps import inverse
from rewrite.headless.card import (
    Card,
    CardId,
    ChangeRingCard,
    QuotientCard,
    ProductCard,
    TensorCard,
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
        gs.all_cards[cid] = replace(card, ring=ZZ(), current_value=value, base_value=value)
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
        "direct product": ProductCard("R x S"),
        "tensor product": TensorCard("Tensor Product"),
        "quotient by": QuotientCard("quotient by"),
        "view as integers": SpellCard("view as integers", 0, view_as_integers, can_view_as_integers),
        "change ring": ChangeRingCard("change ring"),
        "localize": SpellCard("localize", 1, localize, can_localize),
        "category cring": SpellCard("category cring", 0, category_cring),
    },
}


def make_card(group: str, name: str) -> Card:
    """Copy a template so distinct IDs never share mutable card data."""
    return deepcopy(ALL_BASE_CARDS[group][name])
