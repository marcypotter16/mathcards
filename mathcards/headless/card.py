from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Literal

from mathematics.base import CommUnitRing
from mathematics.ring import Frac, LocalizationElement

if TYPE_CHECKING:
    from mathcards.headless.state import GameState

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
    formula: str = field(default="star", kw_only=True)
    description: str = field(default="", kw_only=True)
    comment: str = field(default="", kw_only=True)


@dataclass
class RingElementCard(Card):
    ring: CommUnitRing
    current_value: Any
    base_value: Any
    displayed_expression: str | None = field(default=None, kw_only=True)

    @property
    def is_zero(self) -> bool:
        value = self.current_value
        if isinstance(self.ring, LocalizationElement):
            return self.ring.equal(value, self.ring.zero)
        if isinstance(value, Frac):
            return value.num == value.ring.zero
        return value == self.ring.zero


@dataclass
class MathCard(Card):
    arity: Arity
    effect: Effect
    # Validators are pure. Effects must check failure conditions before mutation.
    validator: EffectValidator | None = None
    ordered_targets: bool = True


@dataclass
class InsightCard(Card):
    """Choose distinct cards from a group supplied by the insight."""

    count: int
    choices: Callable[[GameState, str], tuple[CardId, ...]]
    effect: Callable[[GameState, str, tuple[CardId, ...]], None]

    def selection_choices(self, gs: GameState, player_id: str, played: CardId) -> tuple[CardId, ...]:
        return tuple(cid for cid in self.choices(gs, player_id) if cid != played)


@dataclass
class RecursionCard(Card):
    """Choose one discard pile, an operator type, and a number of copies."""


@dataclass
class ChangeRingCard(Card):
    """A spell resolved with a destination ring and generator images."""


@dataclass
class QuotientCard(Card):
    """A spell resolved by constructing an ideal independently of table cards."""


@dataclass
class ProductCard(Card):
    """Choose a second factor for the active ring."""


@dataclass
class TensorCard(ProductCard):
    """Choose a second factor for tensoring over ZZ."""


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
