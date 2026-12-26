from __future__ import annotations

from dataclasses import dataclass, field
from itertools import combinations, permutations
from typing import TYPE_CHECKING, Any, ClassVar

from mathematics.base import Category, CommUnitRing, Morphism
from mathematics.canonical_maps import Conversion
from mathematics.ring import ZZ, ZZn
from mathematics.ring_maps import (
    ProductConstruction,
    RingMap,
    ring_choices,
    suggested_map,
)
from mathematics.simplification import IsomorphismChoice
from mathematics.tensors import TensorConstruction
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
)

if TYPE_CHECKING:
    from mathcards.headless.actions import Action, GameAction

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
    ring_maps: list[RingMap | IsomorphismChoice | ProductConstruction | TensorConstruction] = field(default_factory=list)
    last_explosion: tuple[CardId, ...] = ()
    generate_elements: bool = True
    turn_number: int = 1
    action_history: dict[int, list[Action]] = field(default_factory=dict)

    @property
    def actions_this_turn(self) -> tuple[Action, ...]:
        return tuple(self.action_history.get(self.turn_number, ()))

    def has_played_operator_this_turn(self, player_id: PlayerId) -> bool:
        from mathcards.headless.actions import PlayOpCardAction

        return any(isinstance(action, PlayOpCardAction) and action.player_id == player_id
                   for action in self.actions_this_turn)
    
    def has_played_element_this_turn(self, pid: PlayerId) -> bool:
        from mathcards.headless.actions import PlayCardToSlotAction

        return any(isinstance(action, PlayCardToSlotAction) and action.player_id == pid
                   for action in self.actions_this_turn)
    
    def draw_non_element(self, pid: str):
        self.hands[pid].append(self.decks[pid].pop())

    def conversion_map(self, source: CommUnitRing, target: CommUnitRing, *,
                       through: RingMap | ProductConstruction | TensorConstruction | None = None) -> Morphism | None:
        # Walk the played maps backwards to compose conversions across turns.
        maps = self.ring_maps + [through] if through is not None else self.ring_maps
        def find(current: CommUnitRing, stop: int) -> Morphism | None:
            if source == current:
                return Morphism(source, current, lambda value: value)
            for i in range(stop - 1, -1, -1):
                selected = maps[i]
                if selected.target != current:
                    continue
                first = find(selected.source, i)
                if first is not None:
                    second = selected.build()
                    return Morphism(source, current, lambda value: second(first(value)))
            return Conversion.try_get(source, current)
        return find(target, len(maps))

    def convert_all_elements(self, choice: RingMap | ProductConstruction | TensorConstruction) -> dict[CardId, Any]:
        """Prepare available conversions through the chosen map without mutation."""
        target = choice.target
        converted = {}
        active_cards = self.in_play_cards()
        for cid in active_cards:
            card = self.all_cards[cid]
            if not isinstance(card, RingElementCard) or card.ring == target:
                continue
            try:
                morphism = self.conversion_map(card.ring, target, through=choice)
                if morphism is not None:
                    converted[cid] = morphism(card.current_value)
            except (ValueError, TypeError, ArithmeticError, NotImplementedError):
                # Partial canonical conversions can reject individual elements.
                continue
        return converted

    def in_play_cards(self) -> set[CardId]:
        active_cards: set[CardId] = set()
        for pid in self.player_ids:
            active_cards.update(self.hands[pid])
            active_cards.update(self.players[pid].cash_in)
            active_cards.update(slot.content for slot in self.boards[pid] if slot.content is not None)
        return active_cards

    def start_turn(self, pid: PlayerId) -> None:
        self.turn_number += 1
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
        if self.generate_elements:
            self.draw_element(pid)
        for _ in range(min(1 if self.generate_elements else 2, len(self.decks[pid]))):
            self.hands[pid].append(self.decks[pid].pop())

    def draw_element(self, pid: PlayerId) -> None:
        ring = self.active_ring
        value = ring.get_random_element()
        self.hands[pid].append(self.add_card(RingElementCard(str(value), ring, value, value)))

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

    def discarded_operators(self, owner: PlayerId) -> dict[str, list[CardId]]:
        """Group one discard pile's operators by name, newest copy first."""
        groups: dict[str, list[CardId]] = {}
        for cid in reversed(self.discard_piles[owner]):
            card = self.all_cards[cid]
            if isinstance(card, OperatorCard):
                groups.setdefault(card.name, []).append(cid)
        return groups

    def get_legal_moves(self, pid: PlayerId) -> list[GameAction]:
        from mathcards.headless.actions import (
            CardRingConverted,
            CashInZeroAction,
            DiscardAndDrawAction,
            DrawCardAction,
            EndTurnAction,
            PlayCardToSlotAction,
            PlayChangeRingAction,
            PlayInsightCardAction,
            PlayMathCardAction,
            PlayOpCardAction,
            PlayProductAction,
            PlayQuotientAction,
            PlayRecursionAction,
            PlayTensorAction,
        )

        if self.winner is not None or pid not in self.players or self.turn != pid:
            return []

        candidates: list[GameAction] = [EndTurnAction(pid)]
        if self.players[pid].n_actions_left > 0:
            candidates.append(DrawCardAction(pid))
            if len(self.hands[pid]) >= 3 and len(self.decks[pid]) >= 2:
                candidates.extend(
                    DiscardAndDrawAction(pid, tuple(cards))
                    for cards in combinations(self.hands[pid], 3)
                )
            candidates.extend(CashInZeroAction(pid, slot.content) for slot in self.boards[pid]
                              if slot.content is not None)
            for cid in self.hands[pid]:
                card = self.all_cards[cid]
                if isinstance(card, ProductCard):
                    action_cls = PlayTensorAction if isinstance(card, TensorCard) else PlayProductAction
                    factors = (ZZ(), ZZn(2), ZZn(3), ZZn(5))
                    candidates.extend(action_cls(pid, cid, factor) for factor in factors)
                elif isinstance(card, QuotientCard):
                    candidates.extend(PlayQuotientAction(pid, cid, (value,))
                                      for value in (2, 3, 5, 6, 7, 12, 30))
                elif isinstance(card, ChangeRingCard):
                    for target in ring_choices(self.active_ring):
                        try:
                            choice = suggested_map(self.active_ring, target)
                        except (ValueError, TypeError, ArithmeticError, NotImplementedError):
                            continue
                        candidates.append(PlayChangeRingAction(pid, cid, choice))
                elif isinstance(card, RecursionCard):
                    for owner in self.player_ids:
                        for name, copies in self.discarded_operators(owner).items():
                            candidates.extend(PlayRecursionAction(pid, cid, owner, name, amount)
                                              for amount in range(1, len(copies) + 1))
                elif isinstance(card, InsightCard):
                    candidates.extend(PlayInsightCardAction(pid, cid, selection)
                                      for selection in combinations(card.selection_choices(self, pid, cid), card.count))
                elif isinstance(card, RingElementCard):
                    candidates.extend(
                        PlayCardToSlotAction(pid, cid, index)
                        for index in range(len(self.boards[pid]))
                    )
                elif isinstance(card, (OperatorCard, MathCard)):
                    action_cls = PlayOpCardAction if isinstance(card, OperatorCard) else PlayMathCardAction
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
        from mathcards.headless.actions import (
            PlayCardToSlotAction,
            PlayChangeRingAction,
            PlayInsightCardAction,
            PlayMathCardAction,
            PlayOpCardAction,
            PlayProductAction,
            PlayQuotientAction,
            PlayRecursionAction,
            PlayTensorAction,
        )

        data = self.all_cards.get(card)
        if isinstance(data, RecursionCard):
            owner, name, amount = (kwargs.get(key) for key in ("discard_owner", "operator_name", "amount"))
            return (isinstance(owner, str) and isinstance(name, str) and type(amount) is int
                    and PlayRecursionAction(player, card, owner, name, amount).can_apply(self)[0])
        if isinstance(data, InsightCard):
            selected = kwargs.get("selected")
            return (isinstance(selected, (list, tuple))
                    and PlayInsightCardAction(player, card, tuple(selected)).can_apply(self)[0])
        if isinstance(data, ProductCard):
            factor = kwargs.get("factor")
            construction = PlayTensorAction if isinstance(data, TensorCard) else PlayProductAction
            return isinstance(factor, CommUnitRing) and construction(player, card, factor).can_apply(self)[0]
        if isinstance(data, QuotientCard):
            values = kwargs.get("generators")
            right = kwargs.get("right_generators")
            return (isinstance(values, (list, tuple))
                    and (right is None or isinstance(right, (list, tuple)))
                    and PlayQuotientAction(player, card, tuple(values),
                                           None if right is None else tuple(right)).can_apply(self)[0])
        if isinstance(data, ChangeRingCard):
            choice = kwargs.get("morphism")
            return isinstance(choice, RingMap) and PlayChangeRingAction(player, card, choice).can_apply(self)[0]
        if isinstance(data, RingElementCard):
            index = kwargs.get("slot_n")
            if type(index) is not int:
                return False
            action = PlayCardToSlotAction(player, card, index)
        elif isinstance(data, (OperatorCard, MathCard)):
            targets = kwargs.get("targets")
            if not isinstance(targets, (list, tuple)):
                return False
            action_cls = PlayOpCardAction if isinstance(data, OperatorCard) else PlayMathCardAction
            action = action_cls(player, card, list(targets))
        else:
            return False
        return action.can_apply(self)[0]
