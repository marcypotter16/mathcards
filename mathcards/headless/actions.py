from __future__ import annotations

from abc import ABC, abstractmethod
from copy import deepcopy
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from mathematics.base import Category, CommUnitRing
from mathematics.ring import IntegerIdeal, QQ, RingQuot, ZZ, ZZn
from mathematics.products import ProductQuotient, ProductRing, element_typst
from mathematics.ring_maps import ProductConstruction, RingMap, valid_element
from mathematics.tensors import TensorConstruction, TensorRing
from mathematics.simplification import IsomorphismChoice
from mathcards.headless.card import (
    Arity,
    CardId,
    ChangeRingCard,
    QuotientCard,
    ProductCard,
    TensorCard,
    OperatorCard,
    RingElementCard,
    MathCard,
    InsightCard,
    RecursionCard,
    Validation,
    accepts_target_count,
)

if TYPE_CHECKING:
    from mathcards.headless.state import GameState, PlayerId


def _can_act(gs: GameState, pid: PlayerId, *, needs_action: bool = True) -> Validation:
    if gs.winner is not None:
        return False, "round is over"
    if pid not in gs.players:
        return False, f"unknown player {pid}"
    if gs.turn != pid:
        return False, "not your turn"
    if needs_action and gs.players[pid].n_actions_left <= 0:
        return False, "no actions left"
    return True, None


def _hand_card(gs: GameState, pid: PlayerId, cid: CardId, kind: type) -> Validation:
    ok, reason = _can_act(gs, pid)
    if not ok:
        return ok, reason
    if cid not in gs.all_cards:
        return False, f"unknown card {cid}"
    if cid not in gs.hands[pid]:
        return False, "card is not in your hand"
    if not isinstance(gs.all_cards[cid], kind):
        return False, f"expected {kind.__name__}"
    return True, None


def _board_targets(gs: GameState, targets: list[CardId], arity: Arity) -> Validation:
    if not accepts_target_count(arity, len(targets)):
        return False, f"expected {arity} targets"
    if len(set(targets)) != len(targets):
        return False, "targets must be distinct"
    owners = set()
    for cid in targets:
        if not isinstance(gs.all_cards.get(cid), RingElementCard):
            return False, f"target {cid} is not a ring element card"
        owner = gs.table_owner(cid)
        if owner is None:
            return False, f"target {cid} is not on the table"
        owners.add(owner)
    if len(owners) > 1:
        return False, "targets must be on the same board"
    return True, None


@dataclass(frozen=True)
class Action(ABC):
    player_id: PlayerId

    @abstractmethod
    def can_apply(self, gs: GameState) -> Validation:
        """Check legality without mutating state."""

    def apply(self, gs: GameState) -> None:
        """Validate before resolving. Invalid actions raise without changing state.

        A future Match can call can_apply for user feedback and then apply.
        Only EndTurnAction advances the turn. Match may submit it after exhaustion.
        """
        ok, reason = self.can_apply(gs)
        if not ok:
            raise ValueError(reason)
        turn_number = gs.turn_number
        recorded_action = deepcopy(self)
        self._apply(gs)
        gs.action_history.setdefault(turn_number, []).append(recorded_action)

    @abstractmethod
    def _apply(self, gs: GameState) -> None:
        pass


@dataclass(frozen=True)
class PlayCardToSlotAction(Action):
    card_id: CardId
    slot_n: int

    def can_apply(self, gs: GameState) -> Validation:
        ok, reason = _hand_card(gs, self.player_id, self.card_id, RingElementCard)
        if not ok:
            return ok, reason
        board = gs.boards[self.player_id]
        if type(self.slot_n) is not int or not 0 <= self.slot_n < len(board):
            return False, "slot index is out of range"
        if board[self.slot_n].content is not None:
            return False, "slot is occupied"
        card = gs.all_cards[self.card_id]
        assert isinstance(card, RingElementCard)
        if card.ring != gs.active_ring:
            return False, "card ring does not match the active ring"
        return True, None

    def _apply(self, gs: GameState) -> None:
        gs.hands[self.player_id].remove(self.card_id)
        gs.boards[self.player_id][self.slot_n].content = self.card_id
        gs.players[self.player_id].n_actions_left -= 1


@dataclass(frozen=True)
class PlayOpCardAction(Action):
    card_id: CardId
    targets: list[CardId]

    def _elements(self, gs: GameState) -> list[RingElementCard]:
        cards = [gs.all_cards[cid] for cid in self.targets]
        assert all(isinstance(card, RingElementCard) for card in cards)
        return cards # type: ignore because I literally asserted this the previous line

    def can_apply(self, gs: GameState) -> Validation:
        ok, reason = _hand_card(gs, self.player_id, self.card_id, OperatorCard)
        if not ok:
            return ok, reason
        card = gs.all_cards[self.card_id]
        assert isinstance(card, OperatorCard)
        ok, reason = _board_targets(gs, self.targets, card.arity)
        if not ok:
            return ok, reason
        if not self.targets:
            return False, "an operator requires at least one board target"
        if card.requires_multiplication and gs.active_cat != Category.CRing:
            return False, "multiplication is unavailable in the active category"
        targets = self._elements(gs)
        if any(target.ring != gs.active_ring for target in targets):
            return False, "convert targets into the active ring first"
        from mathcards.headless.db import is_nonunit
        if card.name == "inversion" and is_nonunit(targets[0]):
            return True, None
        try:
            card.evaluate(targets)
        except (ValueError, ArithmeticError, NotImplementedError) as error:
            return False, str(error)
        return True, None

    def _apply(self, gs: GameState) -> None:
        operator = gs.all_cards[self.card_id]
        assert isinstance(operator, OperatorCard)
        from mathcards.headless.db import is_nonunit
        if operator.name == "inversion" and is_nonunit(self._elements(gs)[0]):
            self._explode(gs)
            return
        value = operator.evaluate(self._elements(gs))
        # Complete mathematical work before moving any cards.
        result = RingElementCard(str(value), gs.active_ring, value, value)
        result_id = gs.add_card(result)
        owner = gs.table_owner(self.targets[0])
        assert owner is not None
        pending = gs.players[owner].cash_in
        for i, cid in enumerate(self.targets):
            if cid in pending:
                if i == 0:
                    pending[pending.index(cid)] = result_id
                else:
                    pending.remove(cid)
            else:
                location = gs.find_on_board(cid)
                assert location is not None
                gs.boards[owner][location[1]].content = result_id if i == 0 else None
            gs.discard_piles[owner].append(cid)
        gs.hands[self.player_id].remove(self.card_id)
        gs.discard_piles[self.player_id].append(self.card_id)
        gs.players[self.player_id].n_actions_left -= 1

    def _explode(self, gs: GameState) -> None:
        target = self.targets[0]
        owner = gs.table_owner(target)
        assert owner is not None
        location = gs.find_on_board(target)
        pending = gs.players[owner].cash_in
        zone = [slot.content for slot in gs.boards[owner]] if location else list(pending)
        start = location[1] if location else pending.index(target)
        destroyed = []
        from mathcards.headless.db import is_nonunit
        frontier = [start]
        visited = set()
        while frontier:
            index = frontier.pop()
            if index in visited or not 0 <= index < len(zone):
                continue
            visited.add(index)
            cid = zone[index]
            card = gs.all_cards.get(cid) if cid is not None else None
            if not isinstance(card, RingElementCard) or not is_nonunit(card):
                continue
            destroyed.append(cid)
            frontier.extend((index - 1, index + 1))
        for cid in destroyed:
            if location:
                slot = gs.find_on_board(cid)
                assert slot is not None
                gs.boards[owner][slot[1]].content = None
            else:
                pending.remove(cid)
            gs.discard_piles[owner].append(cid)
        gs.last_explosion = tuple(destroyed)
        gs.hands[self.player_id].remove(self.card_id)
        gs.discard_piles[self.player_id].append(self.card_id)
        gs.players[self.player_id].n_actions_left -= 1


@dataclass(frozen=True)
class PlayMathCardAction(Action):
    card_id: CardId
    targets: list[CardId]

    def can_apply(self, gs: GameState) -> Validation:
        ok, reason = _hand_card(gs, self.player_id, self.card_id, MathCard)
        if not ok:
            return ok, reason
        card = gs.all_cards[self.card_id]
        assert isinstance(card, MathCard)
        ok, reason = _board_targets(gs, self.targets, card.arity)
        if not ok:
            return ok, reason
        return card.validator(gs, self.targets) if card.validator else (True, None)

    def _apply(self, gs: GameState) -> None:
        card = gs.all_cards[self.card_id]
        assert isinstance(card, MathCard)
        card.effect(gs, self.targets)
        gs.hands[self.player_id].remove(self.card_id)
        gs.discard_piles[self.player_id].append(self.card_id)
        gs.players[self.player_id].n_actions_left -= 1


@dataclass(frozen=True)
class PlayInsightCardAction(Action):
    card_id: CardId
    selected: tuple[CardId, ...]

    def can_apply(self, gs: GameState) -> Validation:
        ok, reason = _hand_card(gs, self.player_id, self.card_id, InsightCard)
        if not ok:
            return ok, reason
        card = gs.all_cards[self.card_id]
        assert isinstance(card, InsightCard)
        if len(self.selected) != card.count or len(set(self.selected)) != card.count:
            return False, f"choose {card.count} distinct cards"
        choices = card.selection_choices(gs, self.player_id, self.card_id)
        if any(cid not in choices for cid in self.selected):
            return False, "selection is no longer available"
        return True, None

    def _apply(self, gs: GameState) -> None:
        card = gs.all_cards[self.card_id]
        assert isinstance(card, InsightCard)
        card.effect(gs, self.player_id, self.selected)
        gs.hands[self.player_id].remove(self.card_id)
        gs.discard_piles[self.player_id].append(self.card_id)
        gs.players[self.player_id].n_actions_left -= 1


@dataclass(frozen=True)
class PlayRecursionAction(Action):
    card_id: CardId
    discard_owner: PlayerId
    operator_name: str
    amount: int

    def can_apply(self, gs: GameState) -> Validation:
        ok, reason = _hand_card(gs, self.player_id, self.card_id, RecursionCard)
        if not ok:
            return ok, reason
        if self.discard_owner not in gs.player_ids:
            return False, "choose a discard pile"
        copies = gs.discarded_operators(self.discard_owner).get(self.operator_name)
        if not copies:
            return False, "choose an operator in that discard pile"
        if type(self.amount) is not int or not 1 <= self.amount <= len(copies):
            return False, f"choose between 1 and {len(copies)} copies"
        return True, None

    def _apply(self, gs: GameState) -> None:
        copies = gs.discarded_operators(self.discard_owner)[self.operator_name][:self.amount]
        pile = gs.discard_piles[self.discard_owner]
        recovered = set(copies)
        pile[:] = [cid for cid in pile if cid not in recovered]
        hand = gs.hands[self.player_id]
        hand.remove(self.card_id)
        hand.extend(copies)
        gs.discard_piles[self.player_id].append(self.card_id)
        gs.players[self.player_id].n_actions_left -= 1


@dataclass(frozen=True)
class DrawCardAction(Action):
    amount: int = 1

    def can_apply(self, gs: GameState) -> Validation:
        ok, reason = _can_act(gs, self.player_id)
        if not ok:
            return ok, reason
        if type(self.amount) is not int or self.amount <= 0:
            return False, "draw amount must be a positive integer"
        if len(gs.decks[self.player_id]) < self.amount:
            return False, "not enough cards in the deck"
        return True, None

    def _apply(self, gs: GameState) -> None:
        for _ in range(self.amount):
            gs.hands[self.player_id].append(gs.decks[self.player_id].pop())
        gs.players[self.player_id].n_actions_left -= 1


@dataclass(frozen=True)
class DiscardAndDrawAction(Action):
    """Discard three selected hand cards, then draw two cards as one action."""

    card_ids: tuple[CardId, ...]

    def can_apply(self, gs: GameState) -> Validation:
        ok, reason = _can_act(gs, self.player_id)
        if not ok:
            return ok, reason
        if len(self.card_ids) != 3 or len(set(self.card_ids)) != 3:
            return False, "select three distinct cards"
        if any(cid not in gs.hands[self.player_id] for cid in self.card_ids):
            return False, "all discarded cards must be in your hand"
        if len(gs.decks[self.player_id]) < 2:
            return False, "not enough cards in the deck"
        return True, None

    def _apply(self, gs: GameState) -> None:
        hand = gs.hands[self.player_id]
        for cid in self.card_ids:
            hand.remove(cid)
            gs.discard_piles[self.player_id].append(cid)
        hand.extend(gs.decks[self.player_id].pop() for _ in range(2))
        gs.players[self.player_id].n_actions_left -= 1


@dataclass(frozen=True)
class EndTurnAction(Action):
    def can_apply(self, gs: GameState) -> Validation:
        return _can_act(gs, self.player_id, needs_action=False)

    def _apply(self, gs: GameState) -> None:
        index = gs.player_ids.index(self.player_id)
        next_player = gs.player_ids[(index + 1) % len(gs.player_ids)]
        gs.start_turn(next_player)


@dataclass(frozen=True)
class CashInZeroAction(Action):
    card_id: CardId

    def can_apply(self, gs: GameState) -> Validation:
        ok, reason = _can_act(gs, self.player_id)
        if not ok:
            return ok, reason
        location = gs.find_on_board(self.card_id)
        card = gs.all_cards.get(self.card_id)
        if location is None or location[0] != self.player_id or not isinstance(card, RingElementCard):
            return False, "choose a zero from your board"
        return (True, None) if card.is_zero else (False, "only a zero can be cashed in")

    def _apply(self, gs: GameState) -> None:
        location = gs.find_on_board(self.card_id)
        assert location is not None
        owner, index = location
        gs.boards[owner][index].content = None
        gs.players[owner].cash_in.append(self.card_id)
        gs.players[owner].n_actions_left -= 1


@dataclass(frozen=True)
class CardRingConverted(Action):
    """Free conversion of your hand or board card into the active ring."""

    card_id: CardId
    to_ring: CommUnitRing

    def _converted_value(self, gs: GameState):
        card = gs.all_cards[self.card_id]
        assert isinstance(card, RingElementCard)
        morphism = gs.conversion_map(card.ring, self.to_ring)
        if morphism is None:
            raise ValueError(f"no canonical map from {card.ring} to {self.to_ring}")
        return morphism(card.current_value)

    def can_apply(self, gs: GameState) -> Validation:
        ok, reason = _can_act(gs, self.player_id)
        if not ok:
            return ok, reason
        card = gs.all_cards.get(self.card_id)
        if not isinstance(card, RingElementCard):
            return False, "only ring element cards can be converted"
        location = gs.find_on_board(self.card_id)
        if self.card_id not in gs.hands[self.player_id] and (location is None or location[0] != self.player_id):
            return False, "card is not in your hand or on your board"
        if self.to_ring != gs.active_ring:
            return False, "conversion target must be the active ring"
        if card.ring == self.to_ring:
            return False, "card already belongs to that ring"
        try:
            self._converted_value(gs)
        except (ValueError, TypeError, ArithmeticError, NotImplementedError) as error:
            return False, str(error)
        return True, None

    def _apply(self, gs: GameState) -> None:
        value = self._converted_value(gs)
        card = gs.all_cards[self.card_id]
        assert isinstance(card, RingElementCard)
        gs.all_cards[self.card_id] = replace(
            card, ring=self.to_ring,
            current_value=value, base_value=value, displayed_expression=None,
        )
        gs.conversion_history.append((self.player_id, f"{card.current_value} in {card.ring} to {value} in {self.to_ring}"))


@dataclass(frozen=True)
class ChangeRingAction(Action):
    """Free ring-change step for effects. Not offered as a normal legal move."""

    ring: CommUnitRing

    def can_apply(self, gs: GameState) -> Validation:
        ok, reason = _can_act(gs, self.player_id, needs_action=False)
        if not ok:
            return ok, reason
        if not isinstance(self.ring, CommUnitRing):
            return False, "expected a ring"
        return True, None

    def _apply(self, gs: GameState) -> None:
        gs.active_ring = self.ring


@dataclass(frozen=True)
class ApplyIsomorphismAction(Action):
    """Transport cards in the active ring using a registry-verified isomorphism."""

    choice: IsomorphismChoice

    def _transport(self, gs: GameState) -> dict[CardId, RingElementCard]:
        if self.choice.source != gs.active_ring:
            raise ValueError("the active ring has changed")
        morphism = self.choice.build()
        converted = {}
        for cid, card in gs.all_cards.items():
            if not isinstance(card, RingElementCard) or card.ring != gs.active_ring:
                continue
            if not all(valid_element(value, card.ring) for value in (card.current_value, card.base_value)):
                raise ValueError(f"{card.name} has an invalid value in the active ring")
            converted[cid] = replace(
                card, ring=self.choice.target,
                current_value=morphism(card.current_value), base_value=morphism(card.base_value),
                displayed_expression=None,
            )
        return converted

    def can_apply(self, gs: GameState) -> Validation:
        ok, reason = _can_act(gs, self.player_id, needs_action=False)
        if not ok:
            return ok, reason
        try:
            self._transport(gs)
        except (ValueError, TypeError, ArithmeticError, NotImplementedError) as error:
            return False, str(error)
        return True, None

    def _apply(self, gs: GameState) -> None:
        gs.all_cards.update(self._transport(gs))
        gs.active_ring = self.choice.target
        gs.ring_maps.append(self.choice)
        gs.conversion_history.append(
            (self.player_id, f"the active ring from {self.choice.source} to {self.choice.target} by isomorphism")
        )


@dataclass(frozen=True)
class PlayChangeRingAction(Action):
    card_id: CardId
    morphism: RingMap

    def can_apply(self, gs: GameState) -> Validation:
        ok, reason = _hand_card(gs, self.player_id, self.card_id, ChangeRingCard)
        if not ok:
            return ok, reason
        if gs.active_cat != Category.CRing:
            return False, "change ring requires the commutative-ring category"
        if self.morphism.source != gs.active_ring:
            return False, "the source ring has changed"
        if self.morphism.target == gs.active_ring:
            return False, "choose a different ring"
        try:
            self.morphism.build()
        except (ValueError, TypeError, ArithmeticError, NotImplementedError) as error:
            return False, str(error)
        return True, None

    def _apply(self, gs: GameState) -> None:
        converted = gs.convert_all_elements(self.morphism)
        for cid, value in converted.items():
            card = gs.all_cards[cid]
            assert isinstance(card, RingElementCard)
            gs.all_cards[cid] = replace(
                card, ring=self.morphism.target, current_value=value, base_value=value,
                displayed_expression=None,
            )
        gs.active_ring = self.morphism.target
        gs.ring_maps.append(self.morphism)
        gs.hands[self.player_id].remove(self.card_id)
        gs.discard_piles[self.player_id].append(self.card_id)
        gs.players[self.player_id].n_actions_left -= 1


@dataclass(frozen=True)
class PlayProductAction(Action):
    card_id: CardId
    factor: CommUnitRing
    card_type = ProductCard

    def construction(self, gs: GameState) -> ProductConstruction | TensorConstruction:
        return ProductConstruction(gs.active_ring, ProductRing(gs.active_ring, self.factor))

    def can_apply(self, gs: GameState) -> Validation:
        ok, reason = _hand_card(gs, self.player_id, self.card_id, self.card_type)
        if not ok:
            return ok, reason
        if type(gs.all_cards[self.card_id]) is not self.card_type:
            return False, "choose the matching construction"
        if gs.active_cat != Category.CRing:
            return False, "direct product requires the commutative-ring category"
        if not isinstance(self.factor, (ZZ, QQ, ZZn)):
            return False, "choose ZZ, QQ, a modulus or the zero ring"
        try:
            self.construction(gs)
        except ValueError as error:
            return False, str(error)
        return True, None

    def _apply(self, gs: GameState) -> None:
        choice = self.construction(gs)
        converted = gs.convert_all_elements(choice)
        for cid, value in converted.items():
            card = gs.all_cards[cid]
            assert isinstance(card, RingElementCard)
            expression = None
            if isinstance(choice, TensorConstruction) and card.ring == choice.source:
                term = card.displayed_expression or element_typst(card.current_value)
                if card.displayed_expression is not None or str(card.current_value).startswith("-"):
                    term = f"lr(({term}))"
                expression = f"{term} times.circle 1"
            gs.all_cards[cid] = replace(card, ring=choice.target, current_value=value, base_value=value,
                                       displayed_expression=expression)
        gs.active_ring = choice.target
        gs.ring_maps.append(choice)
        gs.hands[self.player_id].remove(self.card_id)
        gs.discard_piles[self.player_id].append(self.card_id)
        gs.players[self.player_id].n_actions_left -= 1
        gs.conversion_history.append((self.player_id, f"the active ring to {choice.target}"))


class PlayTensorAction(PlayProductAction):
    card_type = TensorCard

    def construction(self, gs: GameState) -> TensorConstruction:
        return TensorConstruction(gs.active_ring, TensorRing(gs.active_ring, self.factor))


@dataclass(frozen=True)
class PlayQuotientAction(Action):
    card_id: CardId
    generators: tuple[int, ...]
    right_generators: tuple[int, ...] | None = None

    def quotient(self, gs: GameState) -> RingMap:
        if not self.generators or any(type(value) is not int for value in self.generators):
            raise ValueError("enter at least one integer generator")
        if isinstance(gs.active_ring, ProductRing):
            right = self.right_generators if self.right_generators is not None else self.generators
            if not right or any(type(value) is not int for value in right):
                raise ValueError("enter integer generators for both factors")
            if not any(self.generators) and not any(right):
                raise ValueError("choose a nonzero ideal")
            target = ProductQuotient(gs.active_ring, self.generators, right)
        else:
            if self.right_generators is not None:
                raise ValueError("a second ideal requires a product ring")
            ideal = IntegerIdeal(set(self.generators), gs.active_ring)
            if ideal.generator == 0:
                raise ValueError("choose a nonzero ideal or subgroup")
            target = RingQuot(gs.active_ring, ideal)
        result = RingMap(gs.active_ring, target, (target.one,))
        result.build()
        return result

    def can_apply(self, gs: GameState) -> Validation:
        ok, reason = _hand_card(gs, self.player_id, self.card_id, QuotientCard)
        if not ok:
            return ok, reason
        try:
            self.quotient(gs)
        except (ValueError, TypeError, ArithmeticError, NotImplementedError) as error:
            return False, str(error)
        return True, None

    def _apply(self, gs: GameState) -> None:
        choice = self.quotient(gs)
        converted = gs.convert_all_elements(choice)
        for cid, value in converted.items():
            card = gs.all_cards[cid]
            assert isinstance(card, RingElementCard)
            gs.all_cards[cid] = replace(card, ring=choice.target, current_value=value, base_value=value,
                                       displayed_expression=None)
        gs.active_ring = choice.target
        gs.ring_maps.append(choice)
        gs.hands[self.player_id].remove(self.card_id)
        gs.discard_piles[self.player_id].append(self.card_id)
        gs.players[self.player_id].n_actions_left -= 1


type GameAction = (
    PlayCardToSlotAction | PlayOpCardAction | PlayMathCardAction | DrawCardAction
    | EndTurnAction | CardRingConverted | ChangeRingAction | CashInZeroAction | PlayChangeRingAction
    | DiscardAndDrawAction
    | PlayQuotientAction | ApplyIsomorphismAction | PlayProductAction | PlayInsightCardAction | PlayRecursionAction
)
