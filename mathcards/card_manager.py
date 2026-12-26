"""Pointer interaction over the renderer's card pool. No rules or graphics calls."""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from math import cos, exp, radians, sin
from typing import Protocol


@dataclass(frozen=True)
class CardPose:
    x: float
    y: float
    scale: float = 1.0
    angle: float = 0.0

    def contains(self, point, width: float = 150, height: float = 225):
        if point is None:
            return False
        dx, dy = point[0] - self.x, point[1] - self.y
        theta = radians(self.angle)
        # Inverse of the rotation used when drawing the card.
        local_x = dx * cos(theta) + dy * sin(theta)
        local_y = -dx * sin(theta) + dy * cos(theta)
        return abs(local_x) <= width * self.scale / 2 and abs(local_y) <= height * self.scale / 2


@dataclass(frozen=True)
class CardDrop:
    card_id: int
    position: tuple[float, float]


@dataclass(frozen=True)
class CardClick:
    card_id: int


def canvas_viewport(window_size, canvas_size):
    """Same letterboxed rectangle for drawing and converting pointer coordinates."""
    sw, sh = window_size
    cw, ch = canvas_size
    scale = min(sw / cw, sh / ch)
    return (sw - cw * scale) / 2, (sh - ch * scale) / 2, scale


def screen_to_canvas(position, window_size, canvas_size):
    x, y, scale = canvas_viewport(window_size, canvas_size)
    if scale <= 0:
        return None
    point = ((position[0] - x) / scale, (position[1] - y) / scale)
    return point if 0 <= point[0] <= canvas_size[0] and 0 <= point[1] <= canvas_size[1] else None


class PositionedCard(Protocol):
    pose: CardPose
    home: CardPose


class CardManager:
    def __init__(self, cards: Mapping[int, PositionedCard]):
        self.cards = cards  # Borrowed pool. The renderer creates and unloads visuals.
        self.order: list[int] = []
        self.hoverable: set[int] = set()
        self.draggable: set[int] = set()
        self.hovered: int | None = None
        self.dragged: int | None = None
        self.pressed_card: int | None = None
        self.grab_offset = (0.0, 0.0)

    def sync(self, order, hoverable, draggable):
        self.cancel()
        self.order = list(order)
        self.hoverable = set(hoverable)
        self.draggable = set(draggable)

    def cancel(self):
        self.hovered = self.dragged = self.pressed_card = None

    @property
    def at_rest(self):
        return self.dragged is None and self.hovered is None and all(
            abs(getattr(card.pose, key) - getattr(card.home, key)) < 0.02
            for card in self.cards.values() for key in ("x", "y", "scale", "angle")
        )

    @property
    def draw_order(self):
        raised = self.dragged if self.dragged is not None else self.hovered
        result = [cid for cid in self.order if cid in self.cards and cid != raised]
        if raised is not None and raised in self.cards:
            result.append(raised)
        return result

    def update(self, dt, position, *, pressed=False, down=False, released=False, cancel=False):
        """Return a click or drop. A rejected or cancelled card eases home."""
        event = None
        if cancel or (self.dragged is not None and
                      (self.dragged not in self.draggable or self.dragged not in self.cards)):
            self.cancel()
        elif self.dragged is not None:
            cid = self.dragged
            if position is not None:
                card = self.cards[cid]
                card.pose = replace(card.pose, x=position[0] + self.grab_offset[0],
                                    y=position[1] + self.grab_offset[1], angle=0)
            if released:
                if position is not None:
                    event = CardDrop(cid, position)
                self.cancel()
            elif not down:
                # Lost release/focus must never leave a card stuck on the cursor.
                self.cancel()
        else:
            previous = self.hovered
            hit_order = self.draw_order
            self.hovered = None
            for cid in reversed(hit_order):
                if cid not in self.hoverable:
                    continue
                card = self.cards[cid]
                if card.pose.contains(position) or (cid == previous and card.home.contains(position)):
                    self.hovered = cid
                    break
            # Only a new press grabs a card. Holding outside and entering cannot grab.
            if pressed and self.hovered is not None and position is not None and self.hovered in self.draggable:
                self.dragged = self.hovered
                card = self.cards[self.dragged]
                self.grab_offset = (card.pose.x - position[0], card.pose.y - position[1])
            elif pressed:
                self.pressed_card = self.hovered
            if released:
                if self.pressed_card is not None and self.pressed_card == self.hovered:
                    event = CardClick(self.pressed_card)
                self.pressed_card = None
            elif not down:
                self.pressed_card = None

        blend = 1 - exp(-18 * max(0, min(dt, 0.1)))
        for cid in self.order:
            if cid not in self.cards or cid == self.dragged:
                continue
            card = self.cards[cid]
            target = card.home
            if cid == self.hovered:
                target = replace(target, y=target.y - 22, scale=target.scale * 1.08, angle=0)
            values = []
            for key in ("x", "y", "scale", "angle"):
                current, goal = getattr(card.pose, key), getattr(target, key)
                values.append(goal if abs(goal - current) < 0.01 else current + (goal - current) * blend)
            card.pose = CardPose(*values)
        return event
