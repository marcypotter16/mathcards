
import pyray as rl
from pyray import RenderTexture

from entities.base import Entity
from entities.board import Board
from entities.card.base import BaseCard, CardId
from entities.game_manager.actions import (
    CardEndedDragging,
    PlayCardToSlotAction,
)
from entities.game_manager.events import EVENT_BUS
from entities.player import PlayerId, PlayerView
from entities.slot import Slot
from interfaces import DropResult, DropZone
from mathematics.vector import Vector2


class BoardManager(Entity, DropZone):
    """One horizontal row of indexed slots."""
    N_SLOTS = Board.N_SLOTS
    MARGIN = 10
    SLOT_DIM = Slot.DIMENSIONS + Vector2(Slot.PADDING * 2, Slot.PADDING * 2)

    def __init__(self, center: Vector2, cards: dict[CardId, BaseCard], pw: PlayerView, me: PlayerId) -> None:
        super().__init__()
        self.slotgrid: dict[int, Slot] = {}

        self.pw = pw
        self.me = me
        self.is_mine = pw.viewer == self.me
        self.center = center
        self.cards = cards
        self._fill_grid()

        # self.glow_slots = False

    @property
    def rect(self) -> rl.Rectangle:
        return rl.Rectangle(
            self.topleft.x,
            self.topleft.y,
            self.width,
            self.height
        )

    @property
    def width(self) -> float:
        return (self.N_SLOTS * self.SLOT_DIM.x) + ((self.N_SLOTS - 1) * self.MARGIN)
    
    @property
    def height(self) -> float:
        return self.SLOT_DIM.y
    
    @property
    def topleft(self) -> Vector2:
        return self.center - Vector2(self.width, self.height) * .5

    def place_center(self, new_center: Vector2):
        offset = new_center - self.center
        self.center = new_center
        for slot in self.slotgrid.values():
            slot.place_center(slot.center + offset)

    def sync(self, board_view: Board, cards: dict[CardId, BaseCard]):
        for slot_n, cid in board_view.grid.items():
            slot = self.slotgrid[slot_n]
            
            if cid is not None:
                # If the slot is empty but the state says there's a card, animate it in
                if slot.content is None or slot.content.card_id != cid:
                    card = cards[cid]
                    slot.put_card(card) # This tweens the card to the slot center!
            else:
                # State says empty, so clear it (but render leaving cards!)
                if slot.content is not None and slot.content.state.leaving_to_gy:
                    continue
                slot.content = None

    def try_accept_drop(self, act: CardEndedDragging) -> DropResult:
        if not self.is_mine:
            return DropResult.Outside
        if not act.card.is_playable:
            return DropResult.InsideInvalid
        if self.pw.board.is_full:
            return DropResult.Outside
        for slot_n, slot in self.slotgrid.items():
            if rl.check_collision_point_rec(act.position.raylib_ref, slot.rec):
                if not slot.is_free:
                    return DropResult.InsideInvalid
                EVENT_BUS.emit(PlayCardToSlotAction(self.pw.viewer, act.card.card_id, slot_n))
                return DropResult.Accepted
        return DropResult.Outside

    def _fill_grid(self):
        for slot_n in range(self.N_SLOTS):
            s = Slot()
            x = self.topleft.x + slot_n * (self.SLOT_DIM.x + self.MARGIN)
            s.place_topleft(Vector2(x, self.topleft.y))
            self.slotgrid[slot_n] = s

    def update(self, dt: float) -> None:
        for slot in self.slotgrid.values():
            slot.update(dt)
        # mp = rl.get_mouse_position()
        # Printer.print(mp.x, mp.y)

    def render(self, logical_texture: RenderTexture | None) -> None:
        for slot in self.slotgrid.values():
            slot.render(logical_texture)
        # rl.draw_rectangle(int(self.topleft.x), int(self.topleft.y), int(self.width), int(self.height), rl.GREEN)
        # rl.draw_circle(int(self.center.x), int(self.center.y), 5, rl.RED)

    
