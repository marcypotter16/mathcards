from __future__ import annotations

from dataclasses import dataclass, field
from itertools import combinations, permutations
from typing import TYPE_CHECKING, Any, ClassVar

from mathematics.base import Category, CommUnitRing
from rewrite.headless.card import Card, CardId, OperatorCard, RingElementCard, SpellCard

if TYPE_CHECKING:
    from rewrite.headless.actions import GameAction

type PlayerId = str
Hand = Deck = DiscardPile = list[CardId]


@dataclass
class Slot:
    content: CardId | None = None


@dataclass
class Player:
    n_actions_left: int = 3
    coins: int = 0
    zeros_sold: int = 0
    cash_in: list[CardId] = field(default_factory=list)


Board = list[Slot]


@dataclass
class GameState:
    BOARD_SIZE:         ClassVar[int] = 6
    ACTIONS_PER_TURN:   ClassVar[int] = 3

    all_cards:      dict[CardId, Card]
    player_ids:     list[PlayerId]
    players:        dict[PlayerId, Player]
    hands:          dict[PlayerId, Hand]
    decks:          dict[PlayerId, Deck]
    discard_piles:  dict[PlayerId, DiscardPile]
    boards:         dict[PlayerId, Board]
    turn:           PlayerId
    active_ring:    CommUnitRing
    active_cat:     Category
    winner: PlayerId | None = None
    conversion_history: list[tuple[PlayerId, str]] = field(default_factory=list)

    def start_turn(self, pid: PlayerId) -> None:
        self.turn = pid
        player = self.players[pid]
        player.n_actions_left = self.ACTIONS_PER_TURN
        pending = (self.all_cards[cid] for cid in player.cash_in)
        sold = sum(card.is_zero for card in pending if isinstance(card, RingElementCard))
        player.zeros_sold += sold
        player.coins += 5 * sold
        self.discard_piles[pid].extend(player.cash_in)
        player.cash_in.clear()
        if player.zeros_sold >= 3:
            self.winner = pid
        for _ in range(min(2, len(self.decks[pid]))):
            self.hands[pid].append(self.decks[pid].pop())

    def add_card(self, card: Card) -> CardId:
        """Register a new card. Callers place its ID in a zone afterwards."""
        cid = max(self.all_cards, default=0) + 1
        self.all_cards[cid] = card
        return cid

    def find_on_board(self, cid: CardId) -> tuple[PlayerId, int] | None:
        for pid in self.player_ids:
            for index, slot in enumerate(self.boards[pid]):
                if slot.content == cid:
                    return pid, index
        return None

    def table_owner(self, cid: CardId) -> PlayerId | None:
        location = self.find_on_board(cid)
        if location is not None:
            return location[0]
        return next((pid for pid in self.player_ids if cid in self.players[pid].cash_in), None)

    def get_legal_moves(self, pid: PlayerId) -> list[GameAction]:
        from rewrite.headless.actions import (
            CardRingConverted,
            CashInZeroAction,
            DrawCardAction,
            EndTurnAction,
            PlayCardToSlotAction,
            PlayOpCardAction,
            PlaySpellCardAction,
        )

        if self.winner is not None or pid not in self.players or self.turn != pid:
            return []

        candidates: list[GameAction] = [EndTurnAction(pid)]
        if self.players[pid].n_actions_left > 0:
            candidates.append(DrawCardAction(pid))
            candidates.extend(CashInZeroAction(pid, slot.content) for slot in self.boards[pid]
                              if slot.content is not None)
            for cid in self.hands[pid]:
                card = self.all_cards[cid]
                if isinstance(card, RingElementCard):
                    candidates.extend(
                        PlayCardToSlotAction(pid, cid, index)
                        for index in range(len(self.boards[pid]))
                    )
                elif isinstance(card, (OperatorCard, SpellCard)):
                    action_cls = PlayOpCardAction if isinstance(card, OperatorCard) else PlaySpellCardAction
                    if card.arity == 0:
                        candidates.append(action_cls(pid, cid, []))
                        continue
                    for owner, board in self.boards.items():
                        present = [slot.content for slot in board if slot.content is not None]
                        present.extend(self.players[owner].cash_in)
                        sizes = range(1, len(present) + 1) if card.arity == "n-ary" else (card.arity,)
                        select = permutations if card.ordered_targets else combinations
                        for size in sizes:
                            for targets in select(present, size):
                                candidates.append(action_cls(pid, cid, list(targets)))
                                if isinstance(card, OperatorCard) and not card.ordered_targets:
                                    # The first target chooses the result slot, even
                                    # when the mathematical operation is commutative.
                                    for index in range(1, len(targets)):
                                        reordered = (targets[index],) + targets[:index] + targets[index + 1:]
                                        candidates.append(action_cls(pid, cid, list(reordered)))

            # Conversion is free, but only offered before the action budget expires.
            owned = self.hands[pid] + [
                slot.content for slot in self.boards[pid] if slot.content is not None
            ]
            for cid in owned:
                card = self.all_cards[cid]
                if isinstance(card, RingElementCard) and card.ring != self.active_ring:
                    candidates.append(CardRingConverted(pid, cid, self.active_ring))
        return [action for action in candidates if action.can_apply(self)[0]]

    def can_play_card(self, card: CardId, player: PlayerId, **kwargs: Any) -> bool:
        from rewrite.headless.actions import (
            PlayCardToSlotAction,
            PlayOpCardAction,
            PlaySpellCardAction,
        )

        data = self.all_cards.get(card)
        if isinstance(data, RingElementCard):
            index = kwargs.get("slot_n")
            if type(index) is not int:
                return False
            action = PlayCardToSlotAction(player, card, index)
        elif isinstance(data, (OperatorCard, SpellCard)):
            targets = kwargs.get("targets")
            if not isinstance(targets, (list, tuple)):
                return False
            action_cls = PlayOpCardAction if isinstance(data, OperatorCard) else PlaySpellCardAction
            action = action_cls(player, card, list(targets))
        else:
            return False
        return action.can_apply(self)[0]
