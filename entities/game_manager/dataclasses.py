from dataclasses import dataclass
from typing import Any

from entities.board import Board
from entities.card.base import BaseCard, CardId, CardSer
from entities.card.eor_card import RingElementCard
from entities.card.factory import card_from_ser, card_ser_from_dict
from entities.card.op_card import OperatorCard
from entities.card.spell_card import SpellCard
from entities.game_manager.actions import (
    DrawCardAction,
    EndTurnAction,
    GameAction,
    PlayCardToSlotAction,
    PlayOpCardAction,
    PlaySpellCardAction,
)
from entities.player import PlayerId, PlayerState, PlayerStateSer, PlayerView
from mathematics.base import Category, CommUnitRing
from mathematics.serialization import deserialize_ring, serialize_ring
from state_manager import StateManager
from utility import powerset, subsets_of_size_k


@dataclass
class GameState:
    players:            dict[PlayerId, PlayerState]
    boards:             dict[PlayerId, Board]
    cards:              dict[CardId, BaseCard]
    active_ring:        CommUnitRing
    active_category:    Category
    turn:               PlayerId
    n_actions_left:     int
    rng_seed:           int

    def card(self, cid: CardId):
        return self.cards[cid]

    def serialize(self) -> GameStateSer:
        return GameStateSer(
            players         = {pid: pstate.serialize() for pid, pstate in self.players.items()},
            boards          = {pid: b.serialize() for pid, b in self.boards.items()},
            cards           = {pid: c.serialize() for pid, c in self.cards.items()},
            active_ring     = serialize_ring(self.active_ring),
            active_category = self.active_category,
            turn            = self.turn,
            n_actions_left  = self.n_actions_left,
            rng_seed        = self.rng_seed            
        )

    @staticmethod
    def deserialize(gss: GameStateSer, game: StateManager) -> GameState:
        cards = {
            cid: card_from_ser(ser, game) for cid, ser in gss.cards.items()
        }
        if cards:
            BaseCard._set_id_counter(max(cards.keys()) + 1)
        else:
            BaseCard._set_id_counter(1)
        players = {
            pid: PlayerState.deserialize(pss, cards) for pid, pss in gss.players.items()
        }

        return GameState(
            players         = players,
            boards          = {pid: pstate.board for pid, pstate in players.items()},
            cards           = cards,
            active_ring     = deserialize_ring(gss.active_ring),
            active_category = Category(gss.active_category),
            turn            = gss.turn,
            n_actions_left  = gss.n_actions_left,
            rng_seed        = gss.rng_seed
        )


@dataclass(frozen=True)
class GameStateSer:
    players:            dict[PlayerId, PlayerStateSer]
    boards:             dict[PlayerId, dict[int, CardId | None]]
    cards:              dict[CardId, CardSer]
    active_ring:        dict[str, Any]
    active_category:    str
    turn:               PlayerId
    n_actions_left:     int
    rng_seed:           int

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> GameStateSer:
        return cls(
            players={pid: PlayerStateSer.from_dict(p) for pid, p in d["players"].items()},
            boards={
                pid: {Board.slot_n_from_key(k): (None if v is None else int(v)) for k, v in b.items()}
                for pid, b in d["boards"].items()
            },
            cards={int(cid): card_ser_from_dict(cser) for cid, cser in d["cards"].items()},
            active_ring=d["active_ring"],                       # already a plain dict
            active_category=Category(d["active_category"]),     # "GRP"/"RING" -> enum
            turn=d["turn"],
            n_actions_left=int(d["n_actions_left"]),
            rng_seed=int(d["rng_seed"]),
        )


# GameState.serialize stays as-is (modulo the variable name fix)
# GameState.deserialize gains the id-counter advance + Category conversion

@dataclass(frozen=True)
class GameView:
    me:              PlayerId
    players:         dict[PlayerId, PlayerView]
    cards:           dict[CardId, BaseCard]
    active_ring:     CommUnitRing
    active_category: Category
    turn:            PlayerId
    n_actions_left:  int

    @staticmethod
    def to_view(gss: GameState, viewer: PlayerId) -> GameView:
        return GameView(
            me=viewer,
            players={pid: PlayerView.to_view(pss, viewer) for pid, pss in gss.players.items()},
            cards=gss.cards,
            active_ring=gss.active_ring,
            active_category=gss.active_category,
            turn=gss.turn,
            n_actions_left=gss.n_actions_left,
        )

    def legal_actions(self) -> list[GameAction]:
        if self.turn != self.me or self.n_actions_left <= 0:
            return []

        my_view = self.players[self.me]
        assert my_view.hand is not None

        actions: list[GameAction] = []

        for c in my_view.hand:
            card = self.cards[c]
            
            if isinstance(card, RingElementCard):
                for slot_n in my_view.board.grid:
                    if self.can_play_card(c, self.me, slot_n=slot_n):
                        actions.append(PlayCardToSlotAction(self.me, c, slot_n))

            elif isinstance(card, (OperatorCard, SpellCard)):
                action_cls = (
                    PlayOpCardAction
                    if isinstance(card, OperatorCard)
                    else PlaySpellCardAction
                )
                arity = getattr(card, "arity", None)
                if arity is None:
                    continue

                big_set = set()
                for pview in self.players.values():
                    present_cards = [cid for _, cid in pview.board.grid.items() if cid is not None]
                    if arity == "n-ary":
                        big_set.update(powerset(present_cards))
                    else:
                        big_set.update(subsets_of_size_k(present_cards, arity))

                for subset in big_set:
                    if self.can_play_card(c, self.me, targets=list(subset)):
                        actions.append(action_cls(self.me, c, list(subset)))

        draw = DrawCardAction(self.me)
        if draw.can_apply(self):
            actions.append(draw)
        actions.append(EndTurnAction(self.me))
        return actions

    def can_play_card(self, card: CardId, player: PlayerId, **kwargs: Any) -> bool:
        action: GameAction
        match self.cards[card]:
            case RingElementCard():
                slot_n = kwargs.get("slot_n")
                if not isinstance(slot_n, int):
                    return False
                action = PlayCardToSlotAction(player, card, slot_n)

            case OperatorCard():
                targets = kwargs.get("targets")
                if not isinstance(targets, list):
                    return False
                action = PlayOpCardAction(player, card, targets)

            case SpellCard():
                targets = kwargs.get("targets")
                if not isinstance(targets, list):
                    return False
                action = PlaySpellCardAction(player, card, targets)

            case _:
                return False

        return action.can_apply(self)[0]


