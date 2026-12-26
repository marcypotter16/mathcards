"""Modal views drawn above the blurred table in logical canvas coordinates."""

import pyray as rl

from mathcards.card_visual import text
from mathcards.inline_math import InlineMath, Paragraphs
from mathcards.rendering import present_overlay
from mathcards.symbol_button import draw_symbol_button, hovered


class CardDetail:
    """Inspect one visible card without advancing the underlying screen."""

    PANEL = (190, 186, 1220, 628)
    CLOSE = (1250, 218, 112, 42)
    LINE_SPACING = 1.35

    def __init__(self, data, tfr, font, card_visual, *, comment_font=None):
        self.font = font
        self.comment_font = font if comment_font is None else comment_font
        self.title = data.name
        self.description = data.description.strip() or "No description yet."
        self.comment = data.comment.strip()
        self.inline_math = InlineMath(tfr)
        self.description_math = self.inline_math.prepare(self.description)
        self.comment_math = self.inline_math.prepare(self.comment)
        self.inline_math.update()
        self.card = card_visual(0, data, tfr, font)
        self.card.set_layout(1110, 505, 2.0)
        self.card.update()
        self.close_hovered = False

    def update(self, position):
        self.close_hovered = position is not None and rl.check_collision_point_rec(
            rl.Vector2(*position), rl.Rectangle(*self.CLOSE),
        )
        if (rl.is_key_pressed(rl.KeyboardKey.KEY_ESCAPE)
                or rl.is_mouse_button_pressed(rl.MouseButton.MOUSE_BUTTON_RIGHT)
                or (self.close_hovered and rl.is_mouse_button_pressed(rl.MouseButton.MOUSE_BUTTON_LEFT))):
            return True
        self.card.update()
        self.inline_math.update()
        return False

    def _paragraph(self, value, x, y, width, size, color, *, font=None, inline: Paragraphs | None = None):
        font = self.font if font is None else font
        if inline is not None:
            return self.inline_math.draw(inline, font, x, y, width, size, color, self.LINE_SPACING)
        line_height = size * self.LINE_SPACING
        for paragraph in value.split("\n"):
            line = ""
            for word in paragraph.split():
                candidate = f"{line} {word}" if line else word
                if line and rl.measure_text_ex(font, candidate, size, 0.6).x > width:
                    text(font, line, x, y, size, color)
                    y += line_height
                    line = word
                else:
                    line = candidate
            text(font, line, x, y, size, color)
            y += line_height
        return y

    def draw(self):
        panel = rl.Rectangle(*self.PANEL)
        rl.draw_rectangle_rounded(panel, 0.035, 12, rl.Color(18, 26, 35, 255))
        rl.draw_rectangle_rounded_lines_ex(panel, 0.035, 12, 1, rl.Color(66, 79, 91, 255))
        draw_symbol_button(self.font, rl.Rectangle(*self.CLOSE), "cancel", hover=self.close_hovered)
        y = self._paragraph(self.title, 270, 325, 595, 52, rl.Color(246, 239, 222, 255))
        ink = rl.Color(183, 199, 212, 255)
        body_size = 27
        y = self._paragraph(self.description, 270, y + 22, 595, body_size, ink, inline=self.description_math)
        if self.comment:
            self._paragraph(self.comment, 270, y + body_size * self.LINE_SPACING, 595, body_size, ink,
                            font=self.comment_font, inline=self.comment_math)
        self.card.draw()

    def present(self, target, blur, window_size, canvas_size):
        present_overlay(target, blur, window_size, canvas_size, self.draw)

    def unload(self):
        self.inline_math.unload()
        self.card.unload()


class TableOverlay:
    PAGE_SIZE = 10

    def __init__(self, title, renderer, card_ids=None, *, entries=None, newest_first=True):
        self.title = title
        self.renderer = renderer
        self.ids = None if card_ids is None else list(card_ids)
        if self.ids is not None and newest_first:
            self.ids.reverse()
        self.entries = None if entries is None else list(reversed(entries))
        self.item_count = len(self.ids or self.entries or [])
        self.page = 0
        self.cards = []
        self.load_page()

    def load_page(self):
        self.unload()
        if self.ids is None:
            return
        start = self.page * self.PAGE_SIZE
        for i, cid in enumerate(self.ids[start:start+self.PAGE_SIZE]):
            card = self.renderer.card_visual(cid, self.renderer.gs.all_cards[cid],
                                             self.renderer.tfr, self.renderer.font)
            card.set_layout(400 + (i % 5) * 200, 345 + (i // 5) * 260)
            self.cards.append(card)

    def update(self):
        if self.item_count > self.PAGE_SIZE:
            scroll = rl.get_mouse_wheel_move()
            delta = int(scroll < 0 or rl.is_key_pressed(rl.KeyboardKey.KEY_RIGHT))
            delta -= int(scroll > 0 or rl.is_key_pressed(rl.KeyboardKey.KEY_LEFT))
            page = max(0, min((self.item_count-1)//self.PAGE_SIZE, self.page + delta))
            if page != self.page:
                self.page = page
                self.load_page()
        for card in self.cards:
            card.update()

    def card_at(self, position):
        return next((card.card_id for card in reversed(self.cards) if card.pose.contains(position)), None)

    def draw(self):
        rl.draw_rectangle(0, 0, 1600, 1000, rl.Color(9, 24, 21, 166))
        font = self.renderer.font
        def centered(label, y, size):
            width = rl.measure_text_ex(font, label, size, 0.6).x
            text(font, label, (1600-width)/2, y, size, rl.RAYWHITE)
        if self.ids is None and self.entries is None:
            centered(self.title, 432, 46)
            centered("Esc to resume", 514, 21)
            return
        centered(self.title, 132, 38)
        for card in self.cards:
            card.draw()
        if self.entries is not None:
            start = self.page * self.PAGE_SIZE
            for i, entry in enumerate(self.entries[start:start+self.PAGE_SIZE]):
                size = 23
                width = rl.measure_text_ex(font, entry, size, 0.6).x
                if width > 1100:
                    size *= 1100 / width
                text(font, entry, 250, 225 + i * 54, size, rl.RAYWHITE)
        if not self.item_count:
            centered("No conversions yet" if self.entries is not None else "Empty pile", 450, 25)
        pages = max(1, (self.item_count+self.PAGE_SIZE-1)//self.PAGE_SIZE)
        hint = f"Page {self.page+1} / {pages}     Scroll or use arrow keys     " if pages > 1 else ""
        centered(hint + "Esc or right-click to close", 825, 20)

    def unload(self):
        for card in self.cards:
            card.unload()
        self.cards.clear()


class CardSelector(TableOverlay):
    """Select a fixed number of cards from any ordered group."""

    def __init__(self, title, renderer, card_ids, count):
        self.count = count
        self.selected = []
        self.confirm = rl.Rectangle(680, 865, 240, 52)
        self.cancel = rl.Rectangle(540, 865, 120, 52)
        self.pointer = None
        self.closed = False
        super().__init__(title, renderer, card_ids, newest_first=False)

    def visible_choices(self):
        assert self.ids is not None
        start = self.page * self.PAGE_SIZE
        return zip(self.ids[start:start + self.PAGE_SIZE], self.cards)

    @staticmethod
    def bounds(card):
        return rl.Rectangle(card.pose.x - card.WIDTH / 2, card.pose.y - card.HEIGHT / 2,
                            card.WIDTH, card.HEIGHT)

    def pick(self, position, *, pressed=False, enter=False):
        self.pointer = position
        self.update()
        if pressed and position is not None:
            point = rl.Vector2(*position)
            if rl.check_collision_point_rec(point, self.cancel):
                self.closed = True
                return None
            if rl.check_collision_point_rec(point, self.confirm):
                enter = True
            else:
                for cid, card in self.visible_choices():
                    if rl.check_collision_point_rec(point, self.bounds(card)):
                        if cid in self.selected:
                            self.selected.remove(cid)
                        elif len(self.selected) < self.count:
                            self.selected.append(cid)
                        break
        if enter and len(self.selected) == self.count:
            return tuple(self.selected)
        return None

    def draw(self):
        super().draw()
        for cid, card in self.visible_choices():
            if cid in self.selected:
                rl.draw_rectangle_rounded_lines_ex(self.bounds(card), card.FACE_ROUNDNESS, 8, 3, rl.GOLD)
        ready = len(self.selected) == self.count
        font = self.renderer.font
        label = f"{len(self.selected)} / {self.count}"
        width = rl.measure_text_ex(font, label, 22, 0.6).x
        text(font, label, self.confirm.x + self.confirm.width + 24 - width / 2,
             self.confirm.y + 15, 22, rl.RAYWHITE)
        draw_symbol_button(font, self.cancel, "cancel", hover=hovered(self.cancel, self.pointer))
        draw_symbol_button(font, self.confirm, "confirm", hover=hovered(self.confirm, self.pointer), enabled=ready)
