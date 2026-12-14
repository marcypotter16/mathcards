"""One card pool and layout functions. This module never applies game actions."""

import pyray as rl

from rewrite.card_manager import CardClick, CardDrop, CardManager
from rewrite.card_effects import CardEffects
from rewrite.card_visual import CardVisual, Formula, text
from rewrite.headless.actions import PlayCardToSlotAction, PlayOpCardAction, PlaySpellCardAction
from rewrite.headless.card import OperatorCard, RingElementCard, SpellCard
from rewrite.headless.state import GameState
from rewrite.formula_renderer import TypstFormulaRenderer
from rewrite.settings import ASSET_DIR

CREAM = rl.Color(246, 239, 222, 255)
FADED = rl.Color(162, 187, 172, 255)
LINE = rl.Color(69, 105, 88, 255)
GOLD = rl.Color(224, 185, 112, 255)


def compute_hand_layout(count, center_x=800, base_y=840, max_width=1020):
    spacing = min(150, max_width / max(count - 1, 1))
    positions = []
    for i in range(count):
        t = 2 * i / (count - 1) - 1 if count > 1 else 0
        x = center_x + (i - (count - 1) / 2) * spacing
        positions.append((x, base_y + t * t * 15, t * 5))
    return positions


class NewRenderer:
    WIDTH, HEIGHT = 1600, 1000

    def __init__(self, tfr: TypstFormulaRenderer, font, viewer="p1"):
        self.tfr, self.font, self.viewer = tfr, font, viewer
        self.gs: GameState | None = None
        self.card_pool: dict[int, CardVisual] = {}
        self.card_manager = CardManager(self.card_pool)
        self.card_effects = CardEffects()
        self.frame_dt = 0.0
        self.back = rl.load_texture(str(ASSET_DIR / "backs" / "orbit.png"))
        rl.set_texture_filter(self.back, rl.TextureFilter.TEXTURE_FILTER_BILINEAR)
        self.ring_formula = None
        self.ring_source = None
        self.message = "Drag elements / click operators or spells     D  Draw     E  End turn     R  Reset"
        self.pointer = None
        self.selected_card: int | None = None
        self.selected_targets: list[int] = []

    def sync(self, gs: GameState):
        self.gs = gs
        self.selected_card = None
        self.selected_targets.clear()
        # Hidden hands/decks need only a shared card back, not formula textures.
        visible = set(gs.hands[self.viewer])
        for pid in gs.player_ids:
            visible.update(slot.content for slot in gs.boards[pid] if slot.content is not None)
            if gs.discard_piles[pid]:
                visible.add(gs.discard_piles[pid][-1])
        for cid in set(self.card_pool) - visible:
            self.card_pool.pop(cid).unload()
        self.card_effects.retain(visible)
        for cid in visible:
            if cid in self.card_pool:
                self.card_pool[cid].sync(gs.all_cards[cid])
            else:
                self.card_pool[cid] = CardVisual(cid, gs.all_cards[cid], self.tfr, self.font)
            # sync runs between frames, so a newly drawn card has a baked face
            # (or a loading face) before its first draw.
            self.card_pool[cid].update()
        order = []
        for pid in gs.player_ids:
            y = 600 if pid == self.viewer else 310
            for i, slot in enumerate(gs.boards[pid]):
                if slot.content is not None:
                    self.card_pool[slot.content].set_layout(self.slot_x(i, len(gs.boards[pid])), y, 0.8)
                    order.append(slot.content)
            if gs.discard_piles[pid]:
                cid = gs.discard_piles[pid][-1]
                self.card_pool[cid].set_layout(1400, y, 0.8)
                order.append(cid)
        hand = gs.hands[self.viewer]
        for cid, (x, y, angle) in zip(hand, compute_hand_layout(len(hand))):
            self.card_pool[cid].set_layout(x, y, 0.82, angle)
            order.append(cid)
        self.card_manager.sync(order, hand, [])
        self._set_interaction_targets()
        if gs.active_ring.typst_str != self.ring_source:
            if self.ring_formula:
                self.ring_formula.unload()
            self.ring_source = gs.active_ring.typst_str
            self.ring_formula = Formula(self.tfr, self.ring_source)

    @property
    def ready(self):
        return (self.ring_formula is not None and self.ring_formula.future is None
                and all(card.ready for card in self.card_pool.values()))

    @staticmethod
    def slot_x(index, count):
        return 800 + (index - (count - 1) / 2) * 145

    def board_slot_at(self, position):
        if self.gs is None or position is None:
            return None
        for i in range(len(self.gs.boards[self.viewer])):
            x = self.slot_x(i, len(self.gs.boards[self.viewer]))
            if abs(position[0] - x) <= 60 and abs(position[1] - 600) <= 90:
                return i
        return None

    def action_for_drop(self, drop: CardDrop):
        index = self.board_slot_at(drop.position)
        return PlayCardToSlotAction(self.viewer, drop.card_id, index) if index is not None else None

    def _set_interaction_targets(self):
        assert self.gs is not None
        gs = self.gs
        hand = gs.hands[self.viewer]
        self.card_manager.hoverable = set(hand)
        self.card_manager.draggable = set()
        if self.selected_card is not None:
            self.card_manager.hoverable.update(
                slot.content for board in gs.boards.values() for slot in board if slot.content is not None
            )
        elif gs.turn == self.viewer and gs.players[self.viewer].n_actions_left > 0:
            self.card_manager.draggable = {
                cid for cid in hand if isinstance(gs.all_cards[cid], RingElementCard)
            }

    def cancel_selection(self):
        self.selected_card = None
        self.selected_targets.clear()
        self.card_manager.cancel()
        self._set_interaction_targets()

    def select_card(self, cid):
        """Clicks edit a prospective action. They do not mutate gameplay state."""
        assert self.gs is not None
        gs = self.gs
        if gs.turn != self.viewer or gs.players[self.viewer].n_actions_left <= 0:
            self.message = "You can play cards only on your turn, while actions remain."
            return
        card = gs.all_cards[cid]
        if cid in gs.hands[self.viewer] and isinstance(card, (OperatorCard, SpellCard)):
            if cid == self.selected_card:
                self.cancel_selection()
            else:
                self.selected_card = cid
                self.selected_targets.clear()
                self.card_manager.cancel()
                self._set_interaction_targets()
        elif self.selected_card is not None and gs.find_on_board(cid) is not None:
            if gs.all_cards[self.selected_card].arity == 0:
                return
            if cid in self.selected_targets:
                self.selected_targets.remove(cid)
            else:
                self.selected_targets.append(cid)

    def selection_action(self):
        if self.gs is None or self.selected_card is None:
            return None
        card = self.gs.all_cards[self.selected_card]
        action_cls = PlayOpCardAction if isinstance(card, OperatorCard) else PlaySpellCardAction
        return action_cls(self.viewer, self.selected_card, list(self.selected_targets))

    def confirmation_at(self, position):
        return (self.selected_card is not None and position is not None
                and 1090 <= position[0] <= 1240 and 30 <= position[1] <= 85)

    def update(self, dt=0, position=None, *, pressed=False, down=False, released=False, cancel=False):
        self.frame_dt = dt
        # Bake before the main render target is active. No nested texture modes.
        for card in self.card_pool.values():
            card.update()
        if self.ring_formula:
            self.ring_formula.update()
        self.pointer = position
        if cancel:
            self.cancel_selection()
        event = self.card_manager.update(dt, position, pressed=pressed, down=down,
                                         released=released, cancel=cancel)
        if isinstance(event, CardClick):
            self.select_card(event.card_id)
            return None
        return event

    def _back(self, x, y, scale=0.8):
        w, h = 150 * scale, 225 * scale
        rl.draw_texture_pro(self.back, rl.Rectangle(0, 0, self.back.width, self.back.height),
                            rl.Rectangle(x, y, w, h), rl.Vector2(w / 2, h / 2), 0, rl.WHITE)

    def _slot(self, x, y, number=None):
        rect = rl.Rectangle(x - 60, y - 90, 120, 180)
        rl.draw_rectangle_rounded(rect, 0.1, 8, rl.Color(26, 66, 54, 255))
        rl.draw_rectangle_rounded_lines_ex(rect, 0.1, 8, 1, LINE)
        if number is not None:
            text(self.font, str(number), x - 5, y - 8, 17, LINE)

    def _board(self, pid, y):
        assert self.gs is not None
        board = self.gs.boards[pid]
        for i, slot in enumerate(board):
            x = self.slot_x(i, len(board))
            self._slot(x, y, i + 1)
        self._slot(200, y)
        if self.gs.decks[pid]:
            for offset in (6, 3, 0):
                self._back(200 + offset, y - offset, 0.8)
        text(self.font, f"DECK  /  {len(self.gs.decks[pid]):02}", 140, y + 103, 15, FADED)
        self._slot(1400, y)
        text(self.font, f"DISCARD  /  {len(self.gs.discard_piles[pid]):02}", 1340, y + 103, 15, FADED)

    def render(self):
        if self.gs is None:
            return
        gs = self.gs
        opponent = next(pid for pid in gs.player_ids if pid != self.viewer)
        rl.clear_background(rl.Color(20, 52, 43, 255))
        rl.draw_rectangle_gradient_v(0, 0, self.WIDTH, self.HEIGHT,
                                    rl.Color(25, 65, 54, 255), rl.Color(13, 41, 34, 255))
        text(self.font, "Mathcards", 70, 32, 38, CREAM)
        text(self.font, "A TABLE OF POSSIBILITIES", 72, 79, 12, FADED)
        current = "YOUR TURN" if gs.turn == self.viewer else "OPPONENT'S TURN"
        text(self.font, current, 1290, 38, 19, GOLD)
        budget = gs.players[gs.turn].n_actions_left
        for i in range(gs.ACTIONS_PER_TURN):
            rl.draw_circle(1300 + i * 27, 80, 6, GOLD if i < budget else LINE)
        text(self.font, f"{budget} actions", 1390, 71, 15, FADED)
        rl.draw_line(70, 110, 1530, 110, LINE)
        selection = self.selection_action()
        if selection is not None:
            ok, reason = selection.can_apply(gs)
            card = gs.all_cards[self.selected_card]
            count = len(self.selected_targets)
            title = f"{card.name.upper()}  /  {count} TARGET{'S' if count != 1 else ''}"
            text(self.font, title, 365, 30, 20, GOLD)
            if ok:
                hint = "Ready. Target 1 receives the result." if isinstance(card, OperatorCard) else "Ready to cast."
            elif not count and card.arity != 0:
                hint = "Choose board cards in order. Click again to deselect."
            else:
                hint = reason or "Choose targets."
            text(self.font, hint, 365, 59, 16, CREAM if ok else FADED)
            text(self.font, "Right-click cancels", 365, 83, 12, FADED)
            rl.draw_rectangle_rounded(rl.Rectangle(1090, 30, 150, 55), 0.15, 8, GOLD if ok else LINE)
            text(self.font, "PLAY / ENTER", 1102, 48, 16, rl.Color(20, 52, 43, 255) if ok else FADED)

        count = len(gs.hands[opponent])
        for i in range(count):
            spacing = min(45, 600 / max(count - 1, 1))
            self._back(800 + (i - (count - 1) / 2) * spacing, 155, 0.32)
        text(self.font, f"OPPONENT  /  {count} CARDS", 365, 193, 14, FADED)
        self._board(opponent, 310)

        rl.draw_line(365, 455, 625, 455, LINE)
        rl.draw_line(975, 455, 1235, 455, LINE)
        rl.draw_rectangle_rounded(rl.Rectangle(650, 422, 300, 66), 0.15, 8, CREAM)
        text(self.font, "ACTIVE RING", 668, 433, 11)
        assert self.ring_formula is not None
        self.ring_formula.draw(792, 432, 138, 44)
        text(self.font, "CRing" if gs.active_cat.name == "CRing" else "AbGp", 668, 451, 20)

        text(self.font, "YOUR BOARD", 365, 492, 14, FADED)
        self._board(self.viewer, 600)
        text(self.font, f"YOUR HAND  /  {len(gs.hands[self.viewer])} CARDS", 365, 732, 14, FADED)
        dragged = self.card_manager.dragged
        slot = self.board_slot_at(self.pointer)
        if dragged is not None and slot is not None:
            ok, _ = PlayCardToSlotAction(self.viewer, dragged, slot).can_apply(gs)
            color = GOLD if ok else rl.Color(222, 111, 95, 255)
            x = self.slot_x(slot, len(gs.boards[self.viewer]))
            rl.draw_rectangle_rounded_lines_ex(rl.Rectangle(x - 62, 508, 124, 184), 0.1, 8, 3, color)
        for cid in self.card_manager.draw_order:
            visual = self.card_pool[cid]
            pose = visual.pose
            if cid == self.selected_card or cid in self.selected_targets:
                w, h = visual.WIDTH * pose.scale + 7, visual.HEIGHT * pose.scale + 7
                rl.draw_rectangle_pro(rl.Rectangle(pose.x, pose.y, w, h),
                                      rl.Vector2(w / 2, h / 2), pose.angle, GOLD)
            self.card_effects.draw(visual, hovered=cid == self.card_manager.hovered,
                                   pointer=self.pointer, dt=self.frame_dt)
            if cid in self.selected_targets:
                number = self.selected_targets.index(cid) + 1
                x, y = pose.x - visual.WIDTH * pose.scale / 2, pose.y - visual.HEIGHT * pose.scale / 2
                rl.draw_circle(int(x), int(y), 13, GOLD)
                text(self.font, number, x - 5, y - 10, 18)
        rl.draw_line(70, 956, 1530, 956, LINE)
        text(self.font, self.message, 72, 972, 15, FADED)
        text(self.font, "STATE PREVIEW", 1370, 972, 13, FADED)

    def unload(self):
        self.card_effects.unload()
        for card in self.card_pool.values():
            card.unload()
        if self.ring_formula:
            self.ring_formula.unload()
        rl.unload_texture(self.back)
