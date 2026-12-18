"""Title menu recovered from shaders:states/menu.py for the current renderer."""

import pyray as rl
from json import dumps, loads
from rewrite.headless.new_game import CATALOG, DEFAULT_DECK
from rewrite.settings import CACHE_DIR

DECK_PATH = CACHE_DIR / "player-deck.json"


def load_deck():
    try:
        rows = loads(DECK_PATH.read_text(encoding="utf-8"))
        deck = tuple(tuple(row) for row in rows)
        if len(deck) >= 3 and all(card in CATALOG for card in deck):
            return deck
    except (OSError, ValueError, TypeError):
        pass
    return DEFAULT_DECK


def save_deck(deck):
    DECK_PATH.parent.mkdir(parents=True, exist_ok=True)
    draft = DECK_PATH.with_suffix(".tmp")
    draft.write_text(dumps(deck), encoding="utf-8")
    draft.replace(DECK_PATH)


class MainMenuState:
    ITEMS = (("Play", "play"), ("Build Deck", "deck"), ("Options", None), ("Quit", "quit"))

    def __init__(self, font):
        self.font = font
        self.hovered = None

    def buttons(self, width, height):
        btn_w, btn_h, gap = 260, 56, 14
        total_h = len(self.ITEMS) * btn_h + (len(self.ITEMS) - 1) * gap
        y = (height - total_h) / 2 + 40
        return [rl.Rectangle((width - btn_w) / 2, y + i * (btn_h + gap), btn_w, btn_h)
                for i in range(len(self.ITEMS))]

    def update(self):
        mouse = rl.get_mouse_position()
        self.hovered = None
        for i, rect in enumerate(self.buttons(rl.get_screen_width(), rl.get_screen_height())):
            if rl.check_collision_point_rec(mouse, rect):
                self.hovered = i
                if rl.is_mouse_button_released(rl.MouseButton.MOUSE_BUTTON_LEFT):
                    return self.ITEMS[i][1]
        if rl.is_key_pressed(rl.KeyboardKey.KEY_ESCAPE):
            return "quit"
        return None

    def render(self):
        width, height = rl.get_screen_width(), rl.get_screen_height()
        buttons = self.buttons(width, height)
        rl.clear_background(rl.Color(16, 20, 28, 255))
        title = "MATHCARDS"
        tw = rl.measure_text(title, 64)
        rl.draw_text(title, int((width - tw) / 2), int(buttons[0].y - 184), 64, rl.WHITE)
        for i, ((label, action), rect) in enumerate(zip(self.ITEMS, buttons)):
            color = rl.Color(26, 32, 44, 255)
            if self.hovered == i and action is not None:
                color = rl.Color(66, 72, 84, 255)
            rl.draw_rectangle_rounded(rect, 0.2, 4, color)
            size = rl.measure_text_ex(self.font, label, 24, 1)
            pos = rl.Vector2(rect.x + (rect.width - size.x) / 2, rect.y + (rect.height - size.y) / 2)
            rl.draw_text_ex(self.font, label, pos, 24, 1, rl.WHITE if action else rl.GRAY)
        if self.hovered is not None and self.ITEMS[self.hovered][1] is None:
            hint = "Not available yet"
            size = rl.measure_text_ex(self.font, hint, 18, 1)
            rl.draw_text_ex(self.font, hint, rl.Vector2((width-size.x)/2, buttons[-1].y+76), 18, 1, rl.GRAY)

class DeckBuilderState:
    """Edit a draft deck and return it only when the player saves."""

    def __init__(self, font, deck):
        from collections import Counter
        self.font = font
        self.catalog = CATALOG
        self.counts = Counter(deck)
        self.message = ""

    def deck(self):
        return tuple(self.counts.elements())

    def viewport(self):
        w, h = rl.get_screen_width(), rl.get_screen_height()
        scale = max(0.01, min(w / 860, h / 660))
        return (w - 860 * scale) / 2, (h - 660 * scale) / 2, scale

    def layout(self):
        for i, card in enumerate(self.catalog):
            col, row = divmod(i, 7)
            x, y = 35 + col * 420, 120 + row * 57
            yield card, x, y, rl.Rectangle(x + 238, y, 42, 42), rl.Rectangle(x + 330, y, 42, 42)

    def update(self):
        if rl.is_key_pressed(rl.KeyboardKey.KEY_ESCAPE):
            return "cancel"
        if not rl.is_mouse_button_released(rl.MouseButton.MOUSE_BUTTON_LEFT):
            return None
        x, y, scale = self.viewport()
        mouse = rl.get_mouse_position()
        p = rl.Vector2((mouse.x - x) / scale, (mouse.y - y) / scale)
        if rl.check_collision_point_rec(p, rl.Rectangle(35, 570, 130, 48)):
            return "cancel"
        if rl.check_collision_point_rec(p, rl.Rectangle(646, 570, 178, 48)) and sum(self.counts.values()) >= 3:
            return "save"
        for card, _, _, minus, plus in self.layout():
            if rl.check_collision_point_rec(p, minus) and self.counts[card]:
                self.counts[card] -= 1
            if rl.check_collision_point_rec(p, plus):
                self.counts[card] += 1
        return None

    def render(self):
        from rewrite.card_visual import text

        x, y, scale = self.viewport()
        rl.clear_background(rl.Color(16, 20, 28, 255))
        rl.begin_mode_2d(rl.Camera2D(rl.Vector2(x, y), rl.Vector2(0, 0), 0, scale))
        def button(rect, label, active=True):
            rl.draw_rectangle_rounded(rect, 0.18, 8, rl.Color(79, 91, 109, 255) if active else rl.Color(34, 41, 54, 255))
            width = rl.measure_text_ex(self.font, label, 22, 0.6).x
            text(self.font, label, rect.x + (rect.width - width) / 2, rect.y + (rect.height - 22) / 2,
                 22, rl.RAYWHITE if active else rl.GRAY)

        total = sum(self.counts.values())
        text(self.font, "Build your deck", 35, 30, 42, rl.RAYWHITE)
        text(self.font, f"{total} cards  /  minimum 3", 35, 84, 19, rl.LIGHTGRAY)
        if self.message:
            text(self.font, self.message, 180, 583, 19, rl.RAYWHITE)
        for card, x, y, minus, plus in self.layout():
            text(self.font, card[1].title(), x, y + 9, 21, rl.RAYWHITE)
            button(minus, "-", self.counts[card] > 0)
            text(self.font, str(self.counts[card]), x + 290, y + 9, 21, rl.RAYWHITE)
            button(plus, "+")
        button(rl.Rectangle(35, 570, 130, 48), "Cancel")
        button(rl.Rectangle(646, 570, 178, 48), "Save deck", total >= 3)
        rl.end_mode_2d()
