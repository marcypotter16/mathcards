from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from mathematics.base import Category, CommUnitRing
from mathematics.canonical_maps import Conversion
from rewrite.headless.card import (
    Arity,
    CardId,
    OperatorCard,
    RingElementCard,
    SpellCard,
    Validation,
    accepts_target_count,
)

if TYPE_CHECKING:
    from rewrite.headless.state import GameState, PlayerId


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
        self._apply(gs)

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
        try:
            card.evaluate(targets)
        except (ValueError, ArithmeticError, NotImplementedError) as error:
            return False, str(error)
        return True, None

    def _apply(self, gs: GameState) -> None:
        operator = gs.all_cards[self.card_id]
        assert isinstance(operator, OperatorCard)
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


@dataclass(frozen=True)
class PlaySpellCardAction(Action):
    card_id: CardId
    targets: list[CardId]

    def can_apply(self, gs: GameState) -> Validation:
        ok, reason = _hand_card(gs, self.player_id, self.card_id, SpellCard)
        if not ok:
            return ok, reason
        card = gs.all_cards[self.card_id]
        assert isinstance(card, SpellCard)
        ok, reason = _board_targets(gs, self.targets, card.arity)
        if not ok:
            return ok, reason
        return card.validator(gs, self.targets) if card.validator else (True, None)

    def _apply(self, gs: GameState) -> None:
        card = gs.all_cards[self.card_id]
        assert isinstance(card, SpellCard)
        card.effect(gs, self.targets)
        gs.hands[self.player_id].remove(self.card_id)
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
        morphism = Conversion.try_get(card.ring, self.to_ring)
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
            current_value=value, base_value=value,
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


type GameAction = (
    PlayCardToSlotAction | PlayOpCardAction | PlaySpellCardAction | DrawCardAction
    | EndTurnAction | CardRingConverted | ChangeRingAction | CashInZeroAction
)
