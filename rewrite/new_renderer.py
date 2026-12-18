"""One card pool and layout functions. This module never applies game actions."""

import pyray as rl
from math import cos, sin, tau

from mathematics.simplification import RingIsomorphismRegistry
from rewrite.card_effects import CardEffects
from rewrite.card_manager import CardClick, CardDrop, CardManager
from rewrite.card_visual import CardVisual, Formula, ZenCardVisual, text
from rewrite.formula_renderer import TypstFormulaRenderer
from rewrite.headless.actions import (
    CardRingConverted,
    CashInZeroAction,
    PlayCardToSlotAction,
    PlayOpCardAction,
    PlaySpellCardAction,
    PlayChangeRingAction,
    DiscardAndDrawAction,
    PlayQuotientAction,
    PlayProductAction,
    DrawCardAction,
    EndTurnAction,
)
from rewrite.headless.card import ChangeRingCard, ProductCard, QuotientCard, OperatorCard, RingElementCard, SpellCard
from rewrite.headless.state import GameState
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
    RING_BOUNDS = (650, 422, 300, 66)
    ISOMORPHISM_BOUNDS = (962, 437, 36, 36)
    CASH_BOUNDS = (28, 747, 250, 184)
    OPPONENT_CASH_TOP = 16
    END_TURN_BOUNDS = (1290, 110, 190, 48)

    def __init__(self, tfr: TypstFormulaRenderer, font, viewer="p1", *,
                 card_visual: type[CardVisual] = ZenCardVisual):
        self.tfr, self.font, self.viewer = tfr, font, viewer
        self.gs: GameState | None = None
        self.card_pool: dict[int, CardVisual] = {}
        self.card_visual = card_visual
        self.card_manager = CardManager(self.card_pool)
        self.card_effects = CardEffects()
        self.frame_dt = 0.0
        self.back = rl.load_texture(str(ASSET_DIR / "backs" / "orbit.png"))
        rl.set_texture_filter(self.back, rl.TextureFilter.TEXTURE_FILTER_BILINEAR)
        self.ring_formula = None
        self.ring_source = None
        self.isomorphisms = ()
        self.category_formula = None
        self.category_source = None
        self.message = ""
        self.pointer = None
        self.selected_card: int | None = None
        self.selected_targets: list[int] = []
        self.pending_cards: set[int] = set()
        self.discard_selection = False
        self.discard_selected: list[int] = []
        self.morphism_formula = None
        self.morphism_source = None
        self.explosion_source = ()
        self.explosion_positions = []
        self.explosion_time = 0.0

    def sync(self, gs: GameState):
        self.gs = gs
        if gs.last_explosion != self.explosion_source:
            self.explosion_source = gs.last_explosion
            self.explosion_positions = [
                (self.card_pool[cid].pose.x, self.card_pool[cid].pose.y)
                for cid in gs.last_explosion if cid in self.card_pool
            ]
            self.explosion_time = 0.65
        self.selected_card = None
        self.selected_targets.clear()
        self.discard_selection = False
        self.discard_selected.clear()
        # Hidden hands/decks need only a shared card back, not formula textures.
        visible = set(gs.hands[self.viewer])
        self.pending_cards = {cid for player in gs.players.values() for cid in player.cash_in}
        visible.update(self.pending_cards)
        for pid in gs.player_ids:
            visible.update(slot.content for slot in gs.boards[pid] if slot.content is not None)
            if gs.discard_piles[pid]:
                visible.add(gs.discard_piles[pid][-1])
        for cid in set(self.card_pool) - visible:
            self.card_pool.pop(cid).unload()
        self.card_effects.retain(visible)
        playable = {
            action.card_id for action in gs.get_legal_moves(self.viewer)
            if isinstance(action, (PlayCardToSlotAction, PlayOpCardAction, PlaySpellCardAction, PlayChangeRingAction, PlayQuotientAction, PlayProductAction))
        }
        for cid in visible:
            if cid in self.card_pool:
                self.card_pool[cid].sync(gs.all_cards[cid])
            else:
                self.card_pool[cid] = self.card_visual(cid, gs.all_cards[cid], self.tfr, self.font)
            self.card_pool[cid].playable = cid not in gs.hands[self.viewer] or cid in playable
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
            pending = gs.players[pid].cash_in
            x, top, width, _ = self.cash_bounds(pid)
            spacing = min(78, (width - 92) / max(1, len(pending) - 1))
            for i, cid in enumerate(pending):
                center = x + width / 2 + (i - (len(pending) - 1) / 2) * spacing
                self.card_pool[cid].set_layout(center, top + 113, 0.50)
                order.append(cid)
        hand = gs.hands[self.viewer]
        for cid, (x, y, angle) in zip(hand, compute_hand_layout(len(hand), center_x=850, max_width=930)):
            self.card_pool[cid].set_layout(x, y, 0.82, angle)
            order.append(cid)
        self.card_manager.sync(order, hand, [])
        self._set_interaction_targets()
        source = gs.ring_maps[-1].typst_str if gs.ring_maps else None
        if source != self.morphism_source:
            if self.morphism_formula:
                self.morphism_formula.unload()
            self.morphism_source = source
            self.morphism_formula = Formula(self.tfr, source) if source else None
        if gs.active_ring.typst_str != self.ring_source:
            if self.ring_formula:
                self.ring_formula.unload()
            self.ring_source = gs.active_ring.typst_str
            self.ring_formula = Formula(self.tfr, self.ring_source)
            self.isomorphisms = RingIsomorphismRegistry.recognize(gs.active_ring)
        if gs.active_cat.name != self.category_source:
            if self.category_formula:
                self.category_formula.unload()
            self.category_source = gs.active_cat.name
            self.category_formula = Formula(self.tfr, f'bb("{self.category_source}")')

    @property
    def ready(self):
        return (self.ring_formula is not None and self.ring_formula.future is None
                and self.category_formula is not None and self.category_formula.future is None
                and (self.morphism_formula is None or self.morphism_formula.future is None)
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
        if self.cash_at(drop.position):
            return CashInZeroAction(self.viewer, drop.card_id)
        conversion = self.ring_drop_action(drop.card_id, drop.position)
        if conversion is not None:
            return conversion
        index = self.board_slot_at(drop.position)
        return PlayCardToSlotAction(self.viewer, drop.card_id, index) if index is not None else None

    def ring_drop_action(self, card_id: int, position):
        if self.gs is None or position is None:
            return None
        x, y, width, height = self.RING_BOUNDS
        if x <= position[0] <= x + width and y <= position[1] <= y + height:
            return CardRingConverted(self.viewer, card_id, self.gs.active_ring)
        return None

    def cash_at(self, position):
        x, y, w, h = self.CASH_BOUNDS
        return position is not None and x <= position[0] <= x+w and y <= position[1] <= y+h

    def isomorphism_at(self, position) -> bool:
        return bool(self.isomorphisms and position is not None and rl.check_collision_point_rec(
            rl.Vector2(*position), rl.Rectangle(*self.ISOMORPHISM_BOUNDS)))

    def table_action_at(self, position):
        if position is None:
            return None
        x, y, width, height = self.END_TURN_BOUNDS
        if x <= position[0] <= x+width and y <= position[1] <= y+height:
            return EndTurnAction(self.viewer)
        if 140 <= position[0] <= 266 and 504 <= position[1] <= 696:
            return DrawCardAction(self.viewer)
        return None

    def cash_bounds(self, owner):
        x, y, w, h = self.CASH_BOUNDS
        return x, y if owner == self.viewer else self.OPPONENT_CASH_TOP, w, h

    def discard_at(self, position):
        if self.gs is None or position is None or abs(position[0] - 1400) > 60:
            return None
        for pid in self.gs.player_ids:
            y = 600 if pid == self.viewer else 310
            if abs(position[1] - y) <= 90:
                return pid
        return None

    def conversion_action(self):
        gs = self.gs
        if gs is None or self.selected_card is not None or self.card_manager.dragged is not None:
            return None
        cid = self.card_manager.hovered
        if cid is None:
            index = self.board_slot_at(self.pointer)
            if index is None:
                return None
            cid = gs.boards[self.viewer][index].content
        if cid is None or not isinstance(gs.all_cards[cid], RingElementCard):
            return None
        return CardRingConverted(self.viewer, cid, gs.active_ring)

    def _set_interaction_targets(self):
        assert self.gs is not None
        gs = self.gs
        hand = gs.hands[self.viewer]
        self.card_manager.hoverable = set(hand)
        self.card_manager.draggable = set()
        if self.discard_selection:
            return
        if self.selected_card is not None:
            self.card_manager.hoverable.update(self.pending_cards)
            self.card_manager.hoverable.update(
                slot.content for board in gs.boards.values() for slot in board if slot.content is not None
            )
        elif gs.winner is None and gs.turn == self.viewer and gs.players[self.viewer].n_actions_left > 0:
            own_cards = set(hand)
            own_cards.update(slot.content for slot in gs.boards[self.viewer] if slot.content is not None)
            self.card_manager.draggable = {
                cid for cid in own_cards if isinstance(gs.all_cards[cid], RingElementCard)
            }
            self.card_manager.hoverable.update(self.card_manager.draggable)

    def cancel_selection(self):
        self.selected_card = None
        self.selected_targets.clear()
        self.discard_selection = False
        self.discard_selected.clear()
        self.card_manager.cancel()
        self._set_interaction_targets()

    def begin_discard_selection(self):
        self.cancel_selection()
        self.discard_selection = True
        self._set_interaction_targets()

    def select_card(self, cid):
        """Clicks edit a prospective action. They do not mutate gameplay state."""
        assert self.gs is not None
        gs = self.gs
        if gs.turn != self.viewer or gs.players[self.viewer].n_actions_left <= 0:
            self.message = "You can play cards only on your turn, while actions remain."
            return
        card = gs.all_cards[cid]
        if self.discard_selection:
            if cid in self.discard_selected:
                self.discard_selected.remove(cid)
            elif cid in gs.hands[self.viewer] and len(self.discard_selected) < 3:
                self.discard_selected.append(cid)
            return
        if cid in gs.hands[self.viewer] and isinstance(card, (OperatorCard, SpellCard, ChangeRingCard, QuotientCard, ProductCard)):
            if cid == self.selected_card:
                self.cancel_selection()
            else:
                self.selected_card = cid
                self.selected_targets.clear()
                self.card_manager.cancel()
                self._set_interaction_targets()
        elif self.selected_card is not None and gs.table_owner(cid) is not None:
            selected = gs.all_cards[self.selected_card]
            assert isinstance(selected, (OperatorCard, SpellCard))
            if selected.arity == 0:
                return
            if cid in self.selected_targets:
                self.selected_targets.remove(cid)
            else:
                self.selected_targets.append(cid)

    def selection_action(self):
        if self.gs is None:
            return None
        if self.discard_selection:
            return DiscardAndDrawAction(self.viewer, tuple(self.discard_selected))
        if self.selected_card is None:
            return None
        card = self.gs.all_cards[self.selected_card]
        if isinstance(card, (ChangeRingCard, QuotientCard, ProductCard)):
            return None
        action_cls = PlayOpCardAction if isinstance(card, OperatorCard) else PlaySpellCardAction
        return action_cls(self.viewer, self.selected_card, list(self.selected_targets))

    def confirmation_at(self, position):
        return ((self.selected_card is not None or self.discard_selection) and position is not None
                and 1090 <= position[0] <= 1240 and 30 <= position[1] <= 85)

    def update(self, dt: float = 0, position=None, *, pressed=False, down=False, released=False, cancel=False):
        self.frame_dt = dt
        self.explosion_time = max(0, self.explosion_time - dt)
        # Bake before the main render target is active. No nested texture modes.
        for card in self.card_pool.values():
            card.update()
        if self.ring_formula:
            self.ring_formula.update()
        if self.category_formula:
            self.category_formula.update()
        if self.morphism_formula:
            self.morphism_formula.update()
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

    def _slot(self, x, y):
        rect = rl.Rectangle(x - 60, y - 90, 120, 180)
        rl.draw_rectangle_rounded(rect, 0.1, 8, rl.Color(26, 66, 54, 255))
        rl.draw_rectangle_rounded_lines_ex(rect, 0.1, 8, 1, LINE)

    def _board(self, pid, y):
        assert self.gs is not None
        board = self.gs.boards[pid]
        for i in range(len(board)):
            x = self.slot_x(i, len(board))
            self._slot(x, y)
        self._slot(200, y)
        if self.gs.decks[pid]:
            for offset in (6, 3, 0):
                self._back(200 + offset, y - offset, 0.8)
        self._slot(1400, y)
        for x, pile in ((200, self.gs.decks[pid]), (1400, self.gs.discard_piles[pid])):
            count = str(len(pile))
            width = rl.measure_text_ex(self.font, count, 15, 0.6).x
            text(self.font, count, x - width / 2, y + 103, 15, FADED)

    def render(self):
        if self.gs is None:
            return
        gs = self.gs
        opponent = next(pid for pid in gs.player_ids if pid != self.viewer)
        rl.clear_background(rl.Color(20, 52, 43, 255))
        rl.draw_rectangle_gradient_v(0, 0, self.WIDTH, self.HEIGHT,
                                    rl.Color(25, 65, 54, 255), rl.Color(13, 41, 34, 255))
        count = len(gs.hands[opponent])
        spacing = min(85, 880 / max(count - 1, 1))
        for i in range(count):
            self._back(800 + (i - (count - 1) / 2) * spacing, 4, 0.82)
        current = "YOUR TURN" if gs.turn == self.viewer else "OPPONENT'S TURN"
        if gs.winner:
            current = "YOU WON" if gs.winner == self.viewer else "BOT WON"
        text(self.font, current, 1290, 38, 19, GOLD)
        budget = gs.players[gs.turn].n_actions_left
        for i in range(gs.ACTIONS_PER_TURN):
            rl.draw_circle(1300 + i * 27, 80, 6, GOLD if i < budget else LINE)
        end_turn = EndTurnAction(self.viewer)
        enabled, _ = end_turn.can_apply(gs)
        rect = rl.Rectangle(*self.END_TURN_BOUNDS)
        hovered = enabled and isinstance(self.table_action_at(self.pointer), EndTurnAction)
        fill = CREAM if hovered else GOLD if enabled else LINE
        rl.draw_rectangle_rounded(rect, 0.15, 8, fill)
        label = "End turn"
        size = rl.measure_text_ex(self.font, label, 21, 0.6)
        text(self.font, label, rect.x+(rect.width-size.x)/2, rect.y+(rect.height-size.y)/2,
             21, rl.Color(20, 52, 43, 255) if enabled else FADED)
        selection = self.selection_action()
        if selection is not None:
            rl.draw_rectangle_rounded(rl.Rectangle(340, 16, 916, 91), 0.12, 8, rl.Color(22, 56, 46, 250))
            ok, reason = selection.can_apply(gs)
            if self.discard_selection:
                count = len(self.discard_selected)
                title = f"DISCARD AND DRAW  /  {count} OF 3 SELECTED"
                hint = "Choose three hand cards. This costs one action." if not ok else "Ready to discard three and draw two."
                text(self.font, title, 365, 30, 20, GOLD)
                text(self.font, hint if ok else (reason or hint), 365, 59, 16, CREAM if ok else FADED)
            else:
                assert self.selected_card is not None
                card = gs.all_cards[self.selected_card]
                assert isinstance(card, (OperatorCard, SpellCard))
                count = len(self.selected_targets)
                title = f"{card.name.upper()}  /  {count} TARGET{'S' if count != 1 else ''}"
                text(self.font, title, 365, 30, 20, GOLD)
                if ok:
                    hint = "Ready. Target 1 receives the result." if isinstance(card, OperatorCard) else "Ready to cast."
                    if card.name == "inversion":
                        hint = "Invert a unit, or explode adjacent nonunits."
                elif not count and card.arity != 0:
                    hint = "Choose cards from one player's board or cash-in area."
                else:
                    hint = reason or "Choose targets."
                text(self.font, hint, 365, 59, 16, CREAM if ok else FADED)
            text(self.font, "Right-click cancels", 365, 83, 12, FADED)
            rl.draw_rectangle_rounded(rl.Rectangle(1090, 30, 150, 55), 0.15, 8, GOLD if ok else LINE)
            label = "DISCARD / ENTER" if self.discard_selection else "PLAY / ENTER"
            size = rl.measure_text_ex(self.font, label, 16, 0.6)
            text(self.font, label, 1090 + (150 - size.x) / 2, 30 + (55 - size.y) / 2,
                 16, rl.Color(20, 52, 43, 255) if ok else FADED)

        self._board(opponent, 310)

        rl.draw_line(365, 455, 625, 455, LINE)
        rl.draw_line(975, 455, 1235, 455, LINE)
        dragged = self.card_manager.dragged
        ring_color = CREAM
        ring_border = None
        if dragged is not None:
            conversion = self.ring_drop_action(dragged, self.pointer)
            if conversion is not None:
                ok, _ = conversion.can_apply(gs)
                ring_color = rl.Color(179, 222, 187, 255) if ok else rl.Color(239, 181, 169, 255)
                ring_border = rl.Color(88, 192, 118, 255) if ok else rl.Color(222, 85, 68, 255)
        ring_rect = rl.Rectangle(*self.RING_BOUNDS)
        rl.draw_rectangle_rounded(ring_rect, 0.15, 8, ring_color)
        if ring_border is not None:
            rl.draw_rectangle_rounded_lines_ex(ring_rect, 0.15, 8, 4, ring_border)
        assert self.ring_formula is not None
        self.ring_formula.draw(792, 432, 138, 44)
        if self.isomorphisms:
            x, y, width, height = self.ISOMORPHISM_BOUNDS
            rl.draw_rectangle_rounded(rl.Rectangle(x, y, width, height), 0.4, 8, GOLD)
            size = rl.measure_text_ex(self.font, "!", 27, 0.6)
            text(self.font, "!", x+(width-size.x)/2, y+(height-size.y)/2, 27, rl.BLACK)
        assert self.category_formula is not None
        self.category_formula.draw(666, 435, 112, 40)
        if self.morphism_formula:
            rect = rl.Rectangle(1240, 414, 310, 86)
            rl.draw_rectangle_rounded(rect, 0.1, 8, CREAM)
            self.morphism_formula.draw(1250, 419, 290, 76)

        self._board(self.viewer, 600)
        draw = self.table_action_at(self.pointer)
        if isinstance(draw, DrawCardAction) and draw.can_apply(gs)[0]:
            rl.draw_rectangle_rounded_lines_ex(rl.Rectangle(138, 508, 130, 190), 0.1, 8, 2, GOLD)
        for pid in (opponent, self.viewer):
            x, top, w, h = self.cash_bounds(pid)
            player = gs.players[pid]
            rect = rl.Rectangle(x, top, w, h)
            color = LINE
            if pid == self.viewer and dragged is not None and self.cash_at(self.pointer):
                ok, _ = CashInZeroAction(pid, dragged).can_apply(gs)
                color = GOLD if ok else rl.Color(222, 85, 68, 255)
            rl.draw_rectangle_rounded(rect, 0.14, 8, rl.Color(18, 45, 37, 255))
            rl.draw_rectangle_rounded_lines_ex(rect, 0.14, 8, 2, color)
            text(self.font, "Cash in", x+14, top+12, 19, CREAM)
            text(self.font, f"{player.zeros_sold}/3 sold   {player.coins} coins", x+95, top+15, 15, GOLD)
            rl.draw_line(x+14, top+43, x+w-14, top+43, LINE)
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
            if cid in self.discard_selected:
                w, h = visual.WIDTH * pose.scale + 7, visual.HEIGHT * pose.scale + 7
                rl.draw_rectangle_pro(rl.Rectangle(pose.x, pose.y, w, h),
                                      rl.Vector2(w / 2, h / 2), pose.angle, GOLD)
            self.card_effects.draw(visual, hovered=cid == self.card_manager.hovered,
                                   pointer=self.pointer, dt=self.frame_dt, holo=cid in self.pending_cards)
            if cid in self.selected_targets:
                number = self.selected_targets.index(cid) + 1
                x, y = pose.x - visual.WIDTH * pose.scale / 2, pose.y - visual.HEIGHT * pose.scale / 2
                rl.draw_circle(int(x), int(y), 13, GOLD)
                text(self.font, number, x - 5, y - 10, 18)
        if self.explosion_time > 0:
            progress = 1 - self.explosion_time / 0.65
            color = rl.Color(240, 156, 80, int(255 * (1-progress)))
            for x, y in self.explosion_positions:
                rl.draw_circle_lines(int(x), int(y), 15 + progress * 85, color)
                for i in range(12):
                    angle = i * tau / 12
                    radius = 15 + progress * 110
                    rl.draw_circle(int(x + cos(angle)*radius), int(y + sin(angle)*radius),
                                   2 + (1-progress)*5, color)
        rl.draw_line(70, 956, 1530, 956, LINE)
        text(self.font, self.message, 72, 972, 15, FADED)
        text(self.font, "F  Discard 3 / draw 2     Right-click discard to inspect     L  Log     D  Draw     E  End turn     Esc  Pause     R  Reset", 805, 972, 15, FADED)
        if gs.winner is not None:
            rl.draw_rectangle(0, 0, self.WIDTH, self.HEIGHT, rl.Color(9, 24, 21, 166))
            panel = rl.Rectangle(460, 360, 680, 280)
            rl.draw_rectangle_rounded(panel, 0.06, 12, CREAM)
            rl.draw_rectangle_rounded_lines_ex(panel, 0.06, 12, 2, GOLD)
            title = "Round won" if gs.winner == self.viewer else "Opponent won the round"
            sold = gs.players[gs.winner].zeros_sold
            for label, y, size, color in (
                (title, 405, 42, rl.Color(20, 52, 43, 255)),
                (f"{sold} zeros sold", 480, 23, rl.Color(69, 105, 88, 255)),
                ("Press R to start a new round", 566, 20, rl.Color(69, 105, 88, 255)),
            ):
                width = rl.measure_text_ex(self.font, label, size, 0.6).x
                text(self.font, label, (self.WIDTH-width)/2, y, size, color)

    def unload(self):
        self.card_effects.unload()
        for card in self.card_pool.values():
            card.unload()
        if self.ring_formula:
            self.ring_formula.unload()
        if self.category_formula:
            self.category_formula.unload()
        if self.morphism_formula:
            self.morphism_formula.unload()
        rl.unload_texture(self.back)
