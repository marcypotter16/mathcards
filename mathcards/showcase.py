"""A searchable view of the same card catalog used to build decks."""

import pyray as rl

from mathcards.card_manager import screen_to_canvas
from mathcards.card_visual import CardVisual, text
from mathcards.formula_renderer import TypstFormulaRenderer
from mathcards.headless.card_catalog import make_card
from mathcards.headless.new_game import CATALOG
from mathcards.symbol_button import draw_symbol_button


class ShowcaseState:
    WIDTH, HEIGHT = 1600, 1000
    COLUMNS = 6
    PAGE_SIZE = COLUMNS * 3
    FILTERS = (("All", ""), ("Math", "spells"), ("Insight", "insights"), ("Operator", "operators"))
    SEARCH = (64, 92, 520, 48)
    BACK = (1404, 30, 132, 46)
    PREVIOUS = (604, 936, 132, 42)
    NEXT = (864, 936, 132, 42)
    BACKGROUND = rl.Color(16, 20, 28, 255)
    CONTROL = rl.Color(29, 38, 51, 255)
    HOVER = rl.Color(54, 65, 81, 255)
    ACCENT = rl.Color(231, 193, 124, 255)
    MUTED = rl.Color(178, 189, 204, 255)

    def __init__(self, tfr: TypstFormulaRenderer, font, card_visual: type[CardVisual]):
        self.tfr, self.font, self.card_visual = tfr, font, card_visual
        self.entries = [(group, key, make_card(group, key)) for group, key in CATALOG]
        self.query = ""
        self.category = ""
        self.search_focused = True
        self.page = 0
        self.pages = 1
        self.result_count = 0
        self.pointer: tuple[float, float] | None = None
        self.visuals: dict[int, CardVisual] = {}
        self.visible: list[CardVisual] = []

    def matching_cards(self):
        query = self.query.strip().casefold()
        return [
            index for index, (group, key, card) in enumerate(self.entries)
            if (not self.category or group == self.category)
            and (query in card.name.casefold() or query in key.casefold())
        ]

    def card_at(self, position):
        return next((self.entries[card.card_id][2] for card in reversed(self.visible)
                     if card.pose.contains(position)), None)

    def _over(self, bounds):
        return self.pointer is not None and rl.check_collision_point_rec(
            rl.Vector2(*self.pointer), rl.Rectangle(*bounds),
        )

    def _filter_bounds(self, index):
        return (610 + index * 138, 92, 126, 48)

    def _read_search(self):
        previous = self.query
        if (rl.is_key_pressed(rl.KeyboardKey.KEY_BACKSPACE)
                or rl.is_key_pressed_repeat(rl.KeyboardKey.KEY_BACKSPACE)):
            self.query = self.query[:-1]
        code = rl.get_char_pressed()
        while code:
            char = chr(code)
            if char.isprintable() and len(self.query) < 80:
                self.query += char
            code = rl.get_char_pressed()
        if self.query != previous:
            self.page = 0

    def update(self) -> bool:
        """Return True when the player goes back to the main menu."""
        mouse = rl.get_mouse_position()
        self.pointer = screen_to_canvas(
            (mouse.x, mouse.y), (rl.get_screen_width(), rl.get_screen_height()), (self.WIDTH, self.HEIGHT),
        )
        clicked = rl.is_mouse_button_released(rl.MouseButton.MOUSE_BUTTON_LEFT)
        if rl.is_key_pressed(rl.KeyboardKey.KEY_ESCAPE) or (clicked and self._over(self.BACK)):
            return True
        if clicked:
            self.search_focused = self._over(self.SEARCH)
            for index, (_, category) in enumerate(self.FILTERS):
                if self._over(self._filter_bounds(index)):
                    self.category = category
                    self.page = 0
                    self.search_focused = True
                    break
        if self.search_focused:
            self._read_search()
        results = self.matching_cards()
        self.result_count = len(results)
        self.pages = max(1, (self.result_count + self.PAGE_SIZE - 1) // self.PAGE_SIZE)
        wheel = rl.get_mouse_wheel_move()
        next_page = wheel < 0 or (clicked and self._over(self.NEXT))
        prev_page = wheel > 0 or (clicked and self._over(self.PREVIOUS))
        self.page = max(0, min(self.pages - 1, self.page + int(next_page) - int(prev_page)))
        self.visible.clear()
        start = self.page * self.PAGE_SIZE
        for i, index in enumerate(results[start:start + self.PAGE_SIZE]):
            if index not in self.visuals:
                self.visuals[index] = self.card_visual(index, self.entries[index][2], self.tfr, self.font)
            visual = self.visuals[index]
            row, col = divmod(i, self.COLUMNS)
            visual.set_layout(210 + col * 236, 270 + row * 249, 0.96)
            visual.pose = visual.home
            visual.update()
            self.visible.append(visual)
        return False

    def _center(self, label, x, y, size, color=rl.RAYWHITE, *, max_width=220):
        width = rl.measure_text_ex(self.font, label, size, 0.6).x
        if width > max_width:
            size *= max_width / width
            width = rl.measure_text_ex(self.font, label, size, 0.6).x
        text(self.font, label, x - width / 2, y, size, color)

    def _button(self, label, bounds, *, selected=False, enabled=True):
        rect = rl.Rectangle(*bounds)
        fill = self.ACCENT if selected else self.HOVER if enabled and self._over(bounds) else self.CONTROL
        ink = self.BACKGROUND if selected else rl.RAYWHITE if enabled else self.MUTED
        rl.draw_rectangle_rounded(rect, 0.16, 8, fill)
        self._center(label, rect.x + rect.width / 2, rect.y + (rect.height - 20) / 2, 20, ink)

    def _draw_search(self):
        rect = rl.Rectangle(*self.SEARCH)
        rl.draw_rectangle_rounded(rect, 0.16, 8, self.CONTROL)
        border = self.ACCENT if self.search_focused else self.HOVER
        rl.draw_rectangle_rounded_lines_ex(rect, 0.16, 8, 1, border)
        label = self.query or "Search by name"
        width = rl.measure_text_ex(self.font, label, 22, 0.6).x
        while width > rect.width - 35 and label:
            label = label[1:]
            width = rl.measure_text_ex(self.font, label, 22, 0.6).x
        text(self.font, label, rect.x + 14, rect.y + 13, 22, rl.RAYWHITE if self.query else self.MUTED)
        if self.search_focused and int(rl.get_time() * 2) % 2 == 0:
            x = int(rect.x + 14 + (width if self.query else 0))
            rl.draw_line(x, int(rect.y + 12), x, int(rect.y + 36), self.ACCENT)

    def render(self):
        rl.clear_background(self.BACKGROUND)
        text(self.font, "{ cards }", 64, 29, 40, rl.RAYWHITE)
        draw_symbol_button(self.font, rl.Rectangle(*self.BACK), "back", hover=self._over(self.BACK))
        self._draw_search()
        for index, (label, category) in enumerate(self.FILTERS):
            self._button(label, self._filter_bounds(index), selected=self.category == category)
        count = "1 card" if self.result_count == 1 else f"{self.result_count} cards"
        self._center(count, 1470, 106, 20, self.MUTED)
        for visual in self.visible:
            visual.draw()
            name = self.entries[visual.card_id][2].name
            self._center(name, visual.pose.x, visual.pose.y + 113, 20)
        if not self.result_count:
            self._center("No matching cards", self.WIDTH / 2, 451, 30, self.MUTED, max_width=500)
        else:
            text(self.font, "Right-click a card for details", 64, 948, 18, self.MUTED)
        if self.pages > 1:
            self._button("Previous", self.PREVIOUS, enabled=self.page > 0)
            self._center(f"{self.page + 1} / {self.pages}", self.WIDTH / 2, 946, 20, self.MUTED)
            self._button("Next", self.NEXT, enabled=self.page < self.pages - 1)

    def unload(self):
        for visual in self.visuals.values():
            visual.unload()
        self.visuals.clear()
        self.visible.clear()
