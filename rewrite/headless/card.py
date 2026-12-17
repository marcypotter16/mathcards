from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal

from mathematics.base import CommUnitRing
from mathematics.ring import Frac, LocalizationElement, ZZn

if TYPE_CHECKING:
    from rewrite.headless.state import GameState

type CardId = int
type Arity = Literal["n-ary"] | int
type Validation = tuple[bool, str | None]
type Operation = Callable[[list[RingElementCard]], Any]
type Effect = Callable[[GameState, list[CardId]], None]
type EffectValidator = Callable[[GameState, list[CardId]], Validation]


@dataclass
class Card:
    """Card data only. Its ID is the key in GameState.all_cards."""

    name: str


@dataclass
class RingElementCard(Card):
    ring: CommUnitRing
    current_value: Any
    base_value: Any

    @property
    def is_zero(self) -> bool:
        value = self.current_value
        if isinstance(self.ring, LocalizationElement) and isinstance(self.ring.ring, ZZn):
            # a/s^k vanishes if some power of s annihilates a modulo n.
            n = self.ring.ring.n
            return (value.num * pow(self.ring.inverted_el, n.bit_length(), n)) % n == 0
        if isinstance(value, Frac):
            return value.num == value.ring.zero
        return value == self.ring.zero


@dataclass
class SpellCard(Card):
    arity: Arity
    effect: Effect
    # Validators are pure. Effects must check failure conditions before mutation.
    validator: EffectValidator | None = None
    ordered_targets: bool = True


@dataclass
class OperatorCard(Card):
    arity: Arity
    # Operations receive element cards, return a mathematical value, and are pure.
    operation: Operation
    requires_multiplication: bool = False
    ordered_targets: bool = True

    def evaluate(self, targets: list[RingElementCard]) -> Any:
        if not targets or not accepts_target_count(self.arity, len(targets)):
            raise ValueError(f"{self.name} expects {self.arity} nonempty targets")
        if any(card.ring != targets[0].ring for card in targets):
            raise ValueError("operator targets must belong to the same ring")
        return self.operation(targets)


def accepts_target_count(arity: Arity, count: int) -> bool:
    """An n-ary card needs at least one target. Arity 0 is targetless."""
    return count >= 1 if arity == "n-ary" else count == arity
