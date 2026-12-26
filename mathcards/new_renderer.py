"""One card pool and layout functions. This module never applies game actions."""

from dataclasses import dataclass
from math import cos, sin, tau

import pyray as rl

from mathematics.simplification import RingIsomorphismRegistry
from mathcards.card_effects import CardEffects
from mathcards.card_manager import CardClick, CardDrop, CardManager, CardPose
from mathcards.card_visual import CardVisual, Formula, ZenCardVisual, text
from mathcards.formula_renderer import TypstFormulaRenderer
from mathcards.headless.actions import (
    CardRingConverted,
    CashInZeroAction,
    GameAction,
    PlayCardToSlotAction,
    PlayOpCardAction,
    PlayMathCardAction,
    PlayInsightCardAction,
    PlayChangeRingAction,
    DiscardAndDrawAction,
    PlayQuotientAction,
    PlayProductAction,
    PlayRecursionAction,
    DrawCardAction,
    EndTurnAction,
)
from mathcards.headless.card import (
    ChangeRingCard, InsightCard, MathCard, OperatorCard, ProductCard, QuotientCard, RecursionCard, RingElementCard,
)
from mathcards.headless.state import GameState
from mathcards.rules_overlay import RULES_LABEL
from mathcards.settings import ASSET_DIR, OPPONENT_PLAY_HOLD_SECONDS
from mathcards.symbol_button import draw_symbol_button, hovered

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


@dataclass(frozen=True)
class CardFlight:
    start: CardPose
    end: CardPose
    face_up: bool

    def pose_at(self, progress: float) -> CardPose:
        t = progress * progress * (3 - 2 * progress)
        return CardPose(
            self.start.x + (self.end.x - self.start.x) * t,
            self.start.y + (self.end.y - self.start.y) * t,
            self.start.scale + (self.end.scale - self.start.scale) * t,
            self.start.angle + (self.end.angle - self.start.angle) * t,
        )


@dataclass
class OpponentPlay:
    action: GameAction
    card_id: int
    flight: CardFlight
    targets: tuple[int, ...] = ()
    flip: bool = False
    elapsed: float = 0.0
    hold_elapsed: float = 0.0


class NewRenderer:
    WIDTH, HEIGHT = 1600, 1000
    RING_BOUNDS = (650, 422, 300, 66)
    RING_FORMULA_BOUNDS = (792, 432, 138, 44)
    ISOMORPHISM_BOUNDS = (962, 437, 36, 36)
    CASH_BOUNDS = (28, 747, 250, 184)
    OPPONENT_CASH_TOP = 16
    END_TURN_BOUNDS = (1290, 110, 190, 48)
    RULES_BOUNDS = (1290, 170, 104, 29)
    CONFIRM_BOUNDS = (1090, 30, 150, 55)
    CANCEL_BOUNDS = (1028, 30, 52, 55)
    DECK_X = 200
    PLAY_DISPLAY = CardPose(334, 455, 0.96)
    REVEAL_SECONDS = 0.46
    FLIGHT_SECONDS = 0.48

    def __init__(self, tfr: TypstFormulaRenderer, font, viewer="p1", *,
                 card_visual: type[CardVisual] = ZenCardVisual,
                 opponent_play_hold: float = OPPONENT_PLAY_HOLD_SECONDS):
        self.tfr, self.font, self.viewer = tfr, font, viewer
        self.gs: GameState | None = None
        self.card_pool: dict[int, CardVisual] = {}
        self.card_visual = card_visual
        self.card_manager = CardManager(self.card_pool)
        self.card_effects = CardEffects()
        self.frame_dt = 0.0
        self.back = rl.load_texture(str(ASSET_DIR / "backs" / "orbit.png"))
        rl.set_texture_filter(self.back, rl.TextureFilter.TEXTURE_FILTER_BILINEAR)
        self.felt = rl.load_texture(str(ASSET_DIR / "table-felt.jpg"))
        if self.felt.id:
            rl.set_texture_filter(self.felt, rl.TextureFilter.TEXTURE_FILTER_BILINEAR)
            rl.set_texture_wrap(self.felt, rl.TextureWrap.TEXTURE_WRAP_REPEAT)
        self.ring_formula = None
        self.rules_label = Formula(tfr, RULES_LABEL, fill="#ffffff", margin_pt=0.5)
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
        self.opponent_play_hold = max(0.0, opponent_play_hold)
        self.opponent_play: OpponentPlay | None = None
        self.flights: dict[int, CardFlight] = {}
        self.flight_elapsed = 0.0

    def sync(self, gs: GameState):
        if gs is not self.gs:
            self.explosion_source = ()
            self.explosion_time = 0.0
        self.opponent_play = None
        self.flights.clear()
        self.flight_elapsed = 0.0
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
            if isinstance(action, (PlayCardToSlotAction, PlayOpCardAction, PlayMathCardAction, PlayChangeRingAction,
                                   PlayQuotientAction, PlayProductAction, PlayInsightCardAction, PlayRecursionAction))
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
    def animating(self):
        return bool(self.opponent_play or self.flights)

    @property
    def opponent_play_ready(self):
        play = self.opponent_play
        return (play is not None and play.elapsed >= self.REVEAL_SECONDS
                and self._opponent_face_ready(play)
                and play.hold_elapsed >= self.opponent_play_hold)

    def _opponent_face_ready(self, play):
        return (not play.flip and not play.flight.face_up) or self.card_pool[play.card_id].ready

    def _ring_center(self, scale):
        x, y, width, height = self.RING_FORMULA_BOUNDS
        return CardPose(x + width / 2, y + height / 2, scale)

    @staticmethod
    def _opponent_hand_poses(hand):
        spacing = min(85, 880 / max(len(hand) - 1, 1))
        return {
            cid: CardPose(800 + (i - (len(hand) - 1) / 2) * spacing, 4, 0.82)
            for i, cid in enumerate(hand)
        }

    def stage_opponent_play(self, action: GameAction) -> bool:
        """Preview a validated public play against the board before it resolves."""
        gs = self.gs
        assert gs is not None
        if action.player_id == self.viewer or not isinstance(action, (
            PlayCardToSlotAction, PlayOpCardAction, PlayMathCardAction, PlayInsightCardAction, PlayRecursionAction,
            PlayChangeRingAction, PlayProductAction, PlayQuotientAction, CashInZeroAction, CardRingConverted,
        )):
            return False
        cid = action.card_id
        from_hand = cid in gs.hands[action.player_id]
        converting = isinstance(action, CardRingConverted)
        flip = from_hand and not converting
        if flip:
            self.card_pool[cid] = self.card_visual(cid, gs.all_cards[cid], self.tfr, self.font)
        start = (self._opponent_hand_poses(gs.hands[action.player_id])[cid] if from_hand
                 else self.card_pool[cid].pose)
        end = self._ring_center(0.65) if converting else self.PLAY_DISPLAY
        targets = ()
        if isinstance(action, (PlayOpCardAction, PlayMathCardAction)):
            targets = tuple(action.targets)
        elif isinstance(action, PlayInsightCardAction):
            targets = action.selected
        self.opponent_play = OpponentPlay(action, cid, CardFlight(start, end, not from_hand), targets, flip)
        return True

    def _animate_draws(self, pid, card_ids, deck_ids, *, discard_start=None):
        assert self.gs is not None
        hand_poses = self._opponent_hand_poses(self.gs.hands[pid]) if pid != self.viewer else {}
        for cid in card_ids:
            if discard_start is not None:
                start = discard_start
            elif cid in deck_ids:
                start = CardPose(self.DECK_X, 600 if pid == self.viewer else 310, 0.8)
            else:
                start = self._ring_center(0.22)
            end = self.card_pool[cid].home if pid == self.viewer else hand_poses[cid]
            self.flights[cid] = CardFlight(start, end, pid == self.viewer)

    def sync_opening_deal(self, gs: GameState):
        self.sync(gs)
        for pid, hand in gs.hands.items():
            # Opening decks hold operators and spells. The opening elements are generated.
            deck_ids = {cid for cid in hand if not isinstance(gs.all_cards[cid], RingElementCard)}
            self._animate_draws(pid, hand, deck_ids)

    def sync_action(self, gs: GameState, action: GameAction, previous_hands, previous_decks):
        """Present the result of a committed action using its original draw sources."""
        play = self.opponent_play
        discard_poses = (
            self._opponent_hand_poses(previous_hands[action.player_id])
            if isinstance(action, DiscardAndDrawAction) and action.player_id != self.viewer else {}
        )
        self.sync(gs)
        for pid, hand in gs.hands.items():
            discard_start = None
            if isinstance(action, PlayRecursionAction) and pid == action.player_id:
                discard_start = CardPose(1400, 600 if action.discard_owner == self.viewer else 310, 0.8)
            self._animate_draws(pid, (cid for cid in hand if cid not in previous_hands[pid]),
                                previous_decks[pid], discard_start=discard_start)
        if play is not None and play.action is action:
            card = self.card_pool.get(play.card_id)
            if card is not None:
                self.flights[play.card_id] = CardFlight(play.flight.end, card.home, True)
                card.pose = card.home
            elif play.card_id in gs.hands[action.player_id]:
                end = self._opponent_hand_poses(gs.hands[action.player_id])[play.card_id]
                self.flights[play.card_id] = CardFlight(play.flight.end, end, False)
        if isinstance(action, DiscardAndDrawAction) and discard_poses:
            for cid in action.card_ids:
                self.flights[cid] = CardFlight(discard_poses[cid], CardPose(1400, 310, 0.8), False)

    @property
    def ready(self):
        return (self.ring_formula is not None and self.ring_formula.future is None
                and self.category_formula is not None and self.category_formula.future is None
                and self.rules_label.future is None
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
            if y - 90 <= position[1] <= y + 126:
                return pid
        return None

    def face_up_card_at(self, position):
        for cid, flight in reversed(self.flights.items()):
            if flight.pose_at(self.flight_elapsed / self.FLIGHT_SECONDS).contains(position):
                return cid if flight.face_up else None
        play = self.opponent_play
        if play is not None:
            pose, face_up, width_scale = self._opponent_play_frame(play)
            if width_scale > 0 and pose.contains(position, CardVisual.WIDTH * width_scale, CardVisual.HEIGHT):
                return play.card_id if face_up else None
        for cid in reversed(self.card_manager.draw_order):
            if cid in self.flights or (play is not None and cid == play.card_id):
                continue
            if self.card_pool[cid].pose.contains(position):
                return cid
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
        if cid in gs.hands[self.viewer] and isinstance(
            card, (OperatorCard, MathCard, ChangeRingCard, QuotientCard, ProductCard, InsightCard, RecursionCard),
        ):
            if cid == self.selected_card:
                self.cancel_selection()
            else:
                self.selected_card = cid
                self.selected_targets.clear()
                self.card_manager.cancel()
                self._set_interaction_targets()
        elif self.selected_card is not None and gs.table_owner(cid) is not None:
            selected = gs.all_cards[self.selected_card]
            if not isinstance(selected, (OperatorCard, MathCard)) or selected.arity == 0:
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
        if isinstance(card, (ChangeRingCard, QuotientCard, ProductCard, InsightCard, RecursionCard)):
            return None
        action_cls = PlayOpCardAction if isinstance(card, OperatorCard) else PlayMathCardAction
        return action_cls(self.viewer, self.selected_card, list(self.selected_targets))

    def confirmation_at(self, position):
        return (self.selected_card is not None or self.discard_selection) and hovered(
            rl.Rectangle(*self.CONFIRM_BOUNDS), position,
        )

    def cancellation_at(self, position):
        return (self.selected_card is not None or self.discard_selection) and hovered(
            rl.Rectangle(*self.CANCEL_BOUNDS), position,
        )

    def rules_at(self, position):
        return hovered(rl.Rectangle(*self.RULES_BOUNDS), position)

    def update(self, dt: float = 0, position=None, *, pressed=False, down=False, released=False, cancel=False):
        self.frame_dt = dt
        self.explosion_time = max(0, self.explosion_time - dt)
        # Bake before the main render target is active. No nested texture modes.
        for card in self.card_pool.values():
            card.update()
        if self.flights:
            self.flight_elapsed += dt
            if self.flight_elapsed >= self.FLIGHT_SECONDS:
                self.flights.clear()
        play = self.opponent_play
        if play is not None:
            if play.elapsed < self.REVEAL_SECONDS:
                play.elapsed += dt
            elif self._opponent_face_ready(play):
                play.hold_elapsed += dt
        if self.ring_formula:
            self.ring_formula.update()
        self.rules_label.update()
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

    def _back(self, x, y, scale=0.8, *, width_scale=1.0, angle=0.0):
        w, h = 150 * scale * width_scale, 225 * scale
        rl.draw_texture_pro(self.back, rl.Rectangle(0, 0, self.back.width, self.back.height),
                            rl.Rectangle(x, y, w, h), rl.Vector2(w / 2, h / 2), angle, rl.WHITE)

    def _draw_moving_card(self, cid, pose, face_up, width_scale=1.0):
        if not face_up:
            self._back(pose.x, pose.y, pose.scale, width_scale=width_scale, angle=pose.angle)
            return
        card = self.card_pool[cid]
        previous_pose = card.pose
        card.pose = pose
        try:
            card.draw(width_scale=width_scale)
        finally:
            card.pose = previous_pose

    def _opponent_play_frame(self, play):
        progress = min(1.0, play.elapsed / self.REVEAL_SECONDS)
        width_scale = abs(1 - 2 * progress) if play.flip else 1.0
        face_up = play.flight.face_up or (play.flip and progress >= 0.5)
        return play.flight.pose_at(progress), face_up, width_scale

    def _target_marker(self, pose, number):
        x, y = pose.x - 75 * pose.scale, max(19, pose.y - 112.5 * pose.scale)
        rl.draw_circle(int(x), int(y), 13, GOLD)
        label = str(number)
        width = rl.measure_text_ex(self.font, label, 18, 0.6).x
        text(self.font, label, x - width / 2, y - 10, 18)

    def _slot(self, x, y):
        rect = rl.Rectangle(x - 60, y - 90, 120, 180)
        roundness = self.card_visual.SLOT_ROUNDNESS
        rl.draw_rectangle_rounded(rect, roundness, 8, rl.Color(26, 66, 54, 255))
        rl.draw_rectangle_rounded_lines_ex(rect, roundness, 8, 1, LINE)

    def _board(self, pid, y):
        assert self.gs is not None
        board = self.gs.boards[pid]
        for i in range(len(board)):
            x = self.slot_x(i, len(board))
            self._slot(x, y)
        self._slot(self.DECK_X, y)
        if self.gs.decks[pid]:
            for offset in (6, 3, 0):
                self._back(self.DECK_X + offset, y - offset, 0.8)
        self._slot(1400, y)
        for x, pile in ((self.DECK_X, self.gs.decks[pid]), (1400, self.gs.discard_piles[pid])):
            count = str(len(pile))
            width = rl.measure_text_ex(self.font, count, 15, 0.6).x
            text(self.font, count, x - width / 2, y + 103, 15, FADED)

    def _draw_table(self):
        rl.clear_background(rl.Color(20, 52, 43, 255))
        if self.felt.id:
            tile_size = 512
            source = rl.Rectangle(0, 0, self.felt.width * self.WIDTH / tile_size,
                                  self.felt.height * self.HEIGHT / tile_size)
            rl.draw_texture_pro(self.felt, source, rl.Rectangle(0, 0, self.WIDTH, self.HEIGHT),
                                rl.Vector2(0, 0), 0, rl.Color(174, 199, 255, 255))
        alpha = 128 if self.felt.id else 255
        rl.draw_rectangle_gradient_v(0, 0, self.WIDTH, self.HEIGHT,
                                    rl.Color(25, 65, 54, alpha), rl.Color(13, 41, 34, alpha))

    def render(self):
        if self.gs is None:
            return
        gs = self.gs
        opponent = next(pid for pid in gs.player_ids if pid != self.viewer)
        slot_roundness = self.card_visual.SLOT_ROUNDNESS
        self._draw_table()
        play = self.opponent_play
        opponent_hand = self._opponent_hand_poses(gs.hands[opponent])
        for cid, pose in opponent_hand.items():
            if cid not in self.flights and (play is None or cid != play.card_id):
                self._back(pose.x, pose.y, pose.scale)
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
        rules = rl.Rectangle(*self.RULES_BOUNDS)
        rl.draw_rectangle_rounded_lines_ex(rules, 0.14, 8, 1, GOLD if self.rules_at(self.pointer) else FADED)
        self.rules_label.draw(rules.x + 8, rules.y + 5, rules.width - 16, rules.height - 10, tint=CREAM)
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
                assert isinstance(card, (OperatorCard, MathCard))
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
            draw_symbol_button(self.font, rl.Rectangle(*self.CANCEL_BOUNDS), "cancel",
                               hover=self.cancellation_at(self.pointer))
            draw_symbol_button(self.font, rl.Rectangle(*self.CONFIRM_BOUNDS), "confirm",
                               hover=self.confirmation_at(self.pointer), enabled=ok)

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
        self.ring_formula.draw(*self.RING_FORMULA_BOUNDS)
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
            rl.draw_rectangle_rounded_lines_ex(rl.Rectangle(138, 508, 130, 190), slot_roundness, 8, 2, GOLD)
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
            rl.draw_rectangle_rounded_lines_ex(rl.Rectangle(x - 62, 508, 124, 184), slot_roundness, 8, 3, color)
        for cid in self.card_manager.draw_order:
            if cid in self.flights or (play is not None and cid == play.card_id):
                continue
            visual = self.card_pool[cid]
            pose = visual.pose
            if (cid == self.selected_card or cid in self.selected_targets or cid in self.discard_selected
                    or (play is not None and cid in play.targets)):
                visual.draw_highlight(GOLD)
            self.card_effects.draw(visual, hovered=cid == self.card_manager.hovered,
                                   pointer=self.pointer, dt=self.frame_dt, holo=cid in self.pending_cards)
            if cid in self.selected_targets:
                self._target_marker(pose, self.selected_targets.index(cid) + 1)
            if play is not None and cid in play.targets:
                self._target_marker(pose, play.targets.index(cid) + 1)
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
        if play is not None:
            if isinstance(play.action, PlayCardToSlotAction):
                x = self.slot_x(play.action.slot_n, len(gs.boards[opponent]))
                rl.draw_rectangle_rounded_lines_ex(rl.Rectangle(x - 62, 218, 124, 184), slot_roundness, 8, 3, GOLD)
            elif isinstance(play.action, PlayRecursionAction):
                y = 600 if play.action.discard_owner == self.viewer else 310
                rl.draw_rectangle_rounded_lines_ex(rl.Rectangle(1338, y - 92, 124, 184),
                                                   slot_roundness, 8, 3, GOLD)
            for number, cid in enumerate(play.targets, 1):
                if cid in opponent_hand:
                    self._target_marker(opponent_hand[cid], number)
                elif cid in gs.decks[opponent]:
                    rl.draw_rectangle_rounded_lines_ex(
                        rl.Rectangle(self.DECK_X - 62, 218, 124, 184), slot_roundness, 8, 3, GOLD)
            self._draw_moving_card(play.card_id, *self._opponent_play_frame(play))
        for cid, flight in self.flights.items():
            pose = flight.pose_at(self.flight_elapsed / self.FLIGHT_SECONDS)
            self._draw_moving_card(cid, pose, flight.face_up)
        rl.draw_line(70, 956, 1530, 956, LINE)
        message = self.message
        if play is not None and isinstance(play.action, PlayRecursionAction):
            owner = "your" if play.action.discard_owner == self.viewer else "their"
            message = f"Recursion: {play.action.amount} × {play.action.operator_name} from {owner} discard pile"
        text(self.font, message, 72, 972, 15, FADED)
        text(self.font, "Right-click a card for details or a discard count for the pile", 72, 958, 14, FADED)
        text(self.font, "F  Discard 3 / draw 2     L  Log     D  Draw     E  End turn     Esc  Pause     R  Reset", 805, 972, 15, FADED)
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
        self.rules_label.unload()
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
        if self.felt.id:
            rl.unload_texture(self.felt)
