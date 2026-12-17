"""Modal views drawn above the blurred table in logical canvas coordinates."""

import pyray as rl

from rewrite.card_visual import text


class TableOverlay:
    PAGE_SIZE = 10

    def __init__(self, title, renderer, card_ids=None, *, entries=None):
        self.title = title
        self.renderer = renderer
        self.ids = None if card_ids is None else list(reversed(card_ids))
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
