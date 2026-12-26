"""Choose Recursion's discard pile, operator, and number of copies."""

import pyray as rl

from mathcards.card_visual import text
from mathcards.headless.actions import PlayRecursionAction
from mathcards.symbol_button import draw_symbol_button, hovered
from mathcards.table_overlay import TableOverlay


class RecursionSelector(TableOverlay):
    CANCEL = (270, 790, 110, 50)
    BACK = (400, 790, 110, 50)
    CONFIRM = (1130, 790, 200, 50)
    MINUS = (620, 670, 60, 48)
    PLUS = (920, 670, 60, 48)

    def __init__(self, renderer, card_id):
        gs = renderer.gs
        assert gs is not None
        self.card_id = card_id
        self.stock = {owner: gs.discarded_operators(owner) for owner in gs.player_ids}
        self.piles = {owner: rl.Rectangle(385 + 440 * i, 382, 390, 128)
                      for i, owner in enumerate(gs.player_ids)}
        self.owner = None
        self.operator = None
        self.amount = 1
        self.limit = 0
        self.pointer = None
        self.closed = False
        super().__init__("Recursion", renderer, [], newest_first=False)

    def _show_cards(self, ids):
        self.ids = ids
        self.item_count = len(ids)
        self.page = 0
        self.load_page()
        for card in self.cards:
            card.update()

    def _choose_pile(self, owner):
        self.owner = owner
        self.operator = None
        self._show_cards([copies[0] for copies in self.stock[owner].values()])

    def pick(self, position, *, pressed=False, enter=False):
        self.pointer = position
        self.update()
        if pressed and hovered(rl.Rectangle(*self.CANCEL), position):
            self.closed = True
            return None
        if pressed and self.owner is not None and hovered(rl.Rectangle(*self.BACK), position):
            if self.operator is None:
                self.owner = None
                self._show_cards([])
            else:
                self._choose_pile(self.owner)
            return None
        if self.owner is None:
            if pressed:
                for owner, rect in self.piles.items():
                    if self.stock[owner] and hovered(rect, position):
                        self._choose_pile(owner)
                        break
        elif self.operator is None:
            cid = self.card_at(position) if pressed else None
            if cid is not None:
                gs = self.renderer.gs
                assert gs is not None
                self.operator = gs.all_cards[cid].name
                self.limit = len(self.stock[self.owner][self.operator])
                self.amount = 1
                self._show_cards([cid])
                self.cards[0].set_layout(800, 463, 1.15)
                self.cards[0].pose = self.cards[0].home
        else:
            if enter or (pressed and hovered(rl.Rectangle(*self.CONFIRM), position)):
                self.closed = True
                return PlayRecursionAction(self.renderer.viewer, self.card_id, self.owner, self.operator, self.amount)
            increase = rl.is_key_pressed(rl.KeyboardKey.KEY_UP) or (pressed and hovered(rl.Rectangle(*self.PLUS), position))
            decrease = rl.is_key_pressed(rl.KeyboardKey.KEY_DOWN) or (pressed and hovered(rl.Rectangle(*self.MINUS), position))
            self.amount = max(1, min(self.limit, self.amount + int(increase) - int(decrease)))
        return None

    def draw(self):
        font = self.renderer.font
        rl.draw_rectangle(0, 0, 1600, 1000, rl.Color(9, 24, 21, 166))
        panel = rl.Rectangle(224, 120, 1152, 758)
        rl.draw_rectangle_rounded(panel, 0.045, 8, rl.Color(18, 26, 35, 255))
        text(font, self.title, 270, 166, 42, rl.RAYWHITE)

        def centered(label, x, y, size, color=rl.RAYWHITE):
            width = rl.measure_text_ex(font, label, size, 0.6).x
            text(font, label, x - width / 2, y, size, color)

        def button(rect, active=True):
            fill = rl.Color(61, 72, 86, 255) if active and hovered(rect, self.pointer) else rl.Color(35, 46, 58, 255)
            rl.draw_rectangle_rounded(rect, 0.16, 8, fill)

        if self.owner is None:
            text(font, "Choose a discard pile", 270, 226, 23, rl.LIGHTGRAY)
            for owner, rect in self.piles.items():
                count = sum(map(len, self.stock[owner].values()))
                color = rl.RAYWHITE if count else rl.GRAY
                button(rect, count > 0)
                x = rect.x + rect.width / 2
                title = "Your discard pile" if owner == self.renderer.viewer else "Opponent's discard pile"
                centered(title, x, rect.y + 32, 27, color)
                centered(f"{count} operator{'s' if count != 1 else ''}", x, rect.y + 73, 21, color)
        elif self.operator is None:
            text(font, "Choose an operator", 270, 206, 23, rl.LIGHTGRAY)
            gs = self.renderer.gs
            assert gs is not None
            for card in self.cards:
                if card.pose.contains(self.pointer):
                    card.draw_highlight(rl.GOLD)
                card.draw()
                name = gs.all_cards[card.card_id].name
                centered(f"{name} · {len(self.stock[self.owner][name])}", card.pose.x, card.pose.y + 118, 20)
            if self.item_count > self.PAGE_SIZE:
                pages = (self.item_count + self.PAGE_SIZE - 1) // self.PAGE_SIZE
                centered(f"{self.page + 1} / {pages} · Scroll or use arrow keys", 800, 806, 17)
        else:
            text(font, "Choose how many copies to recover", 270, 226, 23, rl.LIGHTGRAY)
            self.cards[0].draw()
            centered(self.operator, 800, 604, 25)
            centered(f"{self.amount} / {self.limit}", 800, 678, 26)
            for bounds, label, active in ((self.MINUS, "-", self.amount > 1),
                                          (self.PLUS, "+", self.amount < self.limit)):
                rect = rl.Rectangle(*bounds)
                button(rect, active)
                centered(label, rect.x + rect.width / 2, rect.y + 9, 25, rl.RAYWHITE if active else rl.GRAY)
            confirm = rl.Rectangle(*self.CONFIRM)
            draw_symbol_button(font, confirm, "confirm", hover=hovered(confirm, self.pointer))
        cancel = rl.Rectangle(*self.CANCEL)
        draw_symbol_button(font, cancel, "cancel", hover=hovered(cancel, self.pointer))
        if self.owner is not None:
            back = rl.Rectangle(*self.BACK)
            draw_symbol_button(font, back, "back", hover=hovered(back, self.pointer))
