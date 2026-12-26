"""Title menu recovered from shaders:states/menu.py for the current renderer."""

from json import dumps, loads
from math import hypot, sin

import pyray as rl

from mathcards.card_visual import Formula
from mathcards.headless.new_game import CATALOG, DEFAULT_DECK
from mathcards.main_menu_animation import MainMenuAnimation
from mathcards.rules_overlay import RULES_LABEL
from mathcards.settings import CACHE_DIR
from mathcards.symbol_button import draw_symbol_button, draw_tooltip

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
    TITLE_SOURCE = "MM forall T scr(H) tilde CC forall RR^d (Sigma)"
    # Each entry is (action, Typst math expression, optional tooltip).
    # Write formulas without dollar delimiters. {style} inserts the current card style as Typst text.
    ITEMS = (
        ("play", 'exists "play"', None),
        ("deck", 'plus.circle "build"', "Build deck"),
        ("showcase", '{ "cards" }', None),
        ("rules", RULES_LABEL, None),
        ("style", "ast.o {style}", "Settings"),
        ("quit", 'times.circle "quit"', None),
    )
    NODE_SIZE = (308, 68)
    BOB_HEIGHT = 6
    BOB_SPEED = 1.65  # Radians per second.
    # Horizontal offset, vertical offset, and bobbing phase.
    NODE_POSITIONS = {
        "play": (30, 0, 0.2),
        "deck": (-309, 118, 1.5),
        "showcase": (267, 152, 2.8),
        "rules": (-345, 19, 3.5),
        "style": (-210, 267, 4.1),
        "quit": (244, 302, 5.3),
    }
    # Source, destination, and signed bend away from the straight edge.
    EDGES = (
        ("play", "deck", 30),
        ("play", "showcase", -28),
        ("play", "rules", 17),
        ("deck", "showcase", 35),
        ("deck", "style", 44),
        ("style", "showcase", 55),
        ("style", "quit", 61),
    )

    def __init__(self, font, card_style, tfr):
        self.font = font
        self.card_style = card_style
        self.tfr = tfr
        self.hovered = None
        self.node_time = 0.0
        self.title = Formula(tfr, self.TITLE_SOURCE, fill="#ffffff")
        self.labels: dict[str, Formula] = {}
        self.animation = MainMenuAnimation(tfr)
        self._update_labels()

    def _label(self, source):
        source = source.replace("{style}", dumps(self.card_style, ensure_ascii=False))
        if source not in self.labels:
            self.labels[source] = Formula(self.tfr, source, fill="#ffffff", margin_pt=0.5)
        return self.labels[source]

    def _update_labels(self):
        for _, source, _ in self.ITEMS:
            self._label(source).update()

    def _graph_layout(self, width, height):
        scale = max(0.01, min(1.0, width / 1024, height / 650))
        graph_height = self.NODE_SIZE[1] + max(y for _, y, _ in self.NODE_POSITIONS.values())
        top = (height - graph_height * scale) / 2 + 52 * scale
        return scale, top

    def buttons(self, width, height):
        scale, top = self._graph_layout(width, height)
        node_width, node_height = (size * scale for size in self.NODE_SIZE)
        rects = []
        for action, _, _ in self.ITEMS:
            x, y, phase = self.NODE_POSITIONS[action]
            bob = self.BOB_HEIGHT * sin(self.BOB_SPEED * self.node_time + phase)
            rects.append(rl.Rectangle((width - node_width) / 2 + x * scale, top + (y + bob) * scale,
                                      node_width, node_height))
        return rects

    @staticmethod
    def _edge_endpoint(rect, dx, dy):
        scale = 0.5 / max(abs(dx) / rect.width, abs(dy) / rect.height)
        return rl.Vector2(rect.x + rect.width / 2 + dx * scale, rect.y + rect.height / 2 + dy * scale)

    def _draw_edges(self, buttons):
        nodes = {action: rect for (action, _, _), rect in zip(self.ITEMS, buttons)}
        for source, target, bend in self.EDGES:
            first, second = nodes[source], nodes[target]
            x, y = first.x + first.width / 2, first.y + first.height / 2
            dx, dy = second.x - first.x, second.y - first.y
            offset = bend * first.width / self.NODE_SIZE[0] / hypot(dx, dy)
            control_x, control_y = dx / 2 - dy * offset, dy / 2 + dx * offset
            start = self._edge_endpoint(first, control_x, control_y)
            end = self._edge_endpoint(second, control_x - dx, control_y - dy)
            rl.draw_spline_segment_bezier_quadratic(
                start, rl.Vector2(x + control_x, y + control_y), end, 1.5, rl.Color(216, 225, 238, 195),
            )

    @staticmethod
    def _title_area(width, first_button_y):
        title_width = min(width * 0.9, 850)
        return (width - title_width) / 2, max(10, first_button_y - 152), title_width, 95

    @property
    def title_bounds(self) -> rl.Rectangle | None:
        """The fitted title rectangle in screen coordinates, once its texture is ready."""
        width, height = rl.get_screen_width(), rl.get_screen_height()
        _, top = self._graph_layout(width, height)
        return self.title.draw_bounds(*self._title_area(width, top))

    def update(self):
        self.title.update()
        self._update_labels()
        width, height = rl.get_screen_width(), rl.get_screen_height()
        dt = rl.get_frame_time()
        self.node_time += min(dt, 0.05)
        buttons = self.buttons(width, height)
        title = self.title_bounds
        obstacles = [*buttons, title] if title is not None else buttons
        self.animation.update(width, height, obstacles, dt)
        mouse = rl.get_mouse_position()
        self.hovered = None
        for i, rect in enumerate(buttons):
            if rl.check_collision_point_rec(mouse, rect):
                self.hovered = i
                if rl.is_mouse_button_released(rl.MouseButton.MOUSE_BUTTON_LEFT):
                    return self.ITEMS[i][0]
        if rl.is_key_pressed(rl.KeyboardKey.KEY_ESCAPE):
            return "quit"
        return None

    def render(self):
        width, height = rl.get_screen_width(), rl.get_screen_height()
        buttons = self.buttons(width, height)
        rl.clear_background(rl.Color(16, 20, 28, 255))
        self.animation.draw()
        _, top = self._graph_layout(width, height)
        self.title.draw(*self._title_area(width, top))
        self._draw_edges(buttons)
        for i, ((_, source, _), rect) in enumerate(zip(self.ITEMS, buttons)):
            thickness = 2.6 if self.hovered == i else 1.4
            rl.draw_rectangle_lines_ex(rect, thickness, rl.RAYWHITE)
            self._label(source).draw(
                rect.x + rect.width * 0.08, rect.y + rect.height * 0.22, rect.width * 0.84, rect.height * 0.56,
            )
        if self.hovered is not None:
            _, _, tooltip = self.ITEMS[self.hovered]
            if tooltip:
                draw_tooltip(self.font, buttons[self.hovered], tooltip, beside=True)

    def unload(self):
        self.animation.unload()
        self.title.unload()
        for label in self.labels.values():
            label.unload()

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
        from mathcards.card_visual import text

        x, y, scale = self.viewport()
        mouse = rl.get_mouse_position()
        point = rl.Vector2((mouse.x - x) / scale, (mouse.y - y) / scale)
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
        cancel = rl.Rectangle(35, 570, 130, 48)
        confirm = rl.Rectangle(646, 570, 178, 48)
        draw_symbol_button(self.font, cancel, "cancel", hover=rl.check_collision_point_rec(point, cancel))
        draw_symbol_button(self.font, confirm, "confirm", hover=rl.check_collision_point_rec(point, confirm),
                           enabled=total >= 3)
        rl.end_mode_2d()
