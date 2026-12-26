"""Math symbols and hover labels for common interface actions."""

from typing import Literal

import pyray as rl

from mathcards.card_visual import text


def hovered(rect, position):
    return position is not None and rl.check_collision_point_rec(rl.Vector2(*position), rect)


def draw_tooltip(font, rect, label, *, beside=False):
    size = 17
    width = rl.measure_text_ex(font, label, size, 0.6).x
    if beside:
        x = rect.x + rect.width + 18
        y = rect.y + (rect.height - size) / 2
    else:
        x = rect.x + (rect.width - width) / 2
        y = rect.y - 32 if rect.y >= 36 else rect.y + rect.height + 8
    rl.draw_rectangle_rounded(rl.Rectangle(x - 9, y - 4, width + 18, 26),
                              0.2, 8, rl.Color(12, 19, 26, 255))
    text(font, label, x, y, size, rl.RAYWHITE)


def draw_symbol_button(font, rect, action: Literal["confirm", "cancel", "back"], *,
                       hover=False, enabled=True):
    base = rl.Color(61, 72, 86, 255) if hover and enabled else rl.Color(35, 46, 58, 255)
    if not enabled:
        base = rl.Color(47, 53, 56, 255)
    rl.draw_rectangle_rounded(rect, 0.17, 8, base)
    x, y = rect.x + rect.width / 2, rect.y + rect.height / 2

    def stroke(dx1, dy1, dx2, dy2, color):
        rl.draw_line_ex(rl.Vector2(x + dx1, y + dy1), rl.Vector2(x + dx2, y + dy2), 1.8, color)

    if action == "confirm":
        ink = rl.Color(142, 223, 157, 255) if enabled else rl.Color(150, 165, 155, 255)
        stroke(-7, -10, -7, 10, ink)
        stroke(-7, 0, 9, 0, ink)
    elif action == "cancel":
        ink = rl.Color(253, 144, 141, 255)
        rl.draw_ring(rl.Vector2(x, y), 8.7, 10.5, 0, 360, 32, ink)
        stroke(-6.5, -6.5, 6.5, 6.5, ink)
        stroke(-6.5, 6.5, 6.5, -6.5, ink)
    else:
        stroke(8, -9, -8, -2, rl.RAYWHITE)
        stroke(-8, -2, 8, 5, rl.RAYWHITE)
        stroke(-8, 9, 8, 9, rl.RAYWHITE)
    if hover:
        draw_tooltip(font, rect, action.capitalize())
