"""Short in-game reference for turns, actions, and selling zeros."""

import pyray as rl

from mathcards.card_visual import text
from mathcards.inline_math import InlineMath
from mathcards.symbol_button import draw_symbol_button, hovered

RULES_LABEL = 'forall "rules"'


class RulesOverlay:
    CLOSE = (1215, 147, 100, 42)
    GOAL = "Forge and sell three $0$ cards."
    TURN = (
        "Draw a random element of the active ring and one card from your deck "
        "(operator, math, or insight). You have $3$ actions each turn."
    )
    ACTIONS = (
        "Draw one card from your deck.",
        "Play an element to an empty board slot.",
        "Play an operator, math, or insight card.",
        "Discard 3 hand cards and draw 2 from your deck.",
    )
    CASH_IN = (
        "Get creative about making $0$. Spend an action to drag a $0$ from your board into Cash in.",
        "It stays there through your opponent's turn. If it is still there at the start of your next turn, "
        "you sell it for $5$ coins and $1$ point.",
        "Coins have no use yet. Reach $3$ points to win.",
    )

    def __init__(self, tfr, font):
        self.font = font
        self.pointer = None
        self.math = InlineMath(tfr)
        self.goal = self.math.prepare(self.GOAL)
        self.turn = self.math.prepare(self.TURN)
        self.cash_in = [self.math.prepare(paragraph) for paragraph in self.CASH_IN]

    def update(self, position):
        self.pointer = position
        self.math.update()
        return (rl.is_key_pressed(rl.KeyboardKey.KEY_ESCAPE)
                or rl.is_mouse_button_pressed(rl.MouseButton.MOUSE_BUTTON_RIGHT)
                or (rl.is_mouse_button_pressed(rl.MouseButton.MOUSE_BUTTON_LEFT)
                    and hovered(rl.Rectangle(*self.CLOSE), position)))

    def draw(self):
        panel = rl.Rectangle(220, 118, 1160, 764)
        rl.draw_rectangle_rounded(panel, 0.035, 12, rl.Color(18, 26, 35, 255))
        rl.draw_rectangle_rounded_lines_ex(panel, 0.035, 12, 1, rl.Color(66, 79, 91, 255))
        title_ink = rl.Color(246, 239, 222, 255)
        ink = rl.Color(183, 199, 212, 255)
        accent = rl.Color(231, 193, 124, 255)

        text(self.font, "Rules", 282, 157, 50, title_ink)
        assert self.goal is not None and self.turn is not None
        self.math.draw(self.goal, self.font, 282, 229, 1000, 31, accent)
        rl.draw_line(282, 289, 1318, 289, rl.Color(66, 79, 91, 255))

        text(self.font, "On your turn", 282, 330, 32, title_ink)
        y = self.math.draw(self.turn, self.font, 282, 382, 482, 24, ink)
        y += 22
        text(self.font, "Spend one action to", 282, y, 27, title_ink)
        y += 44
        for action in self.ACTIONS:
            rl.draw_circle(286, int(y + 13), 3, accent)
            text(self.font, action, 303, y, 22, ink)
            y += 39
        text(self.font, "Every card costs one action.", 282, y + 10, 22, ink)

        text(self.font, "Cash in a zero", 834, 330, 32, title_ink)
        y = 382
        for paragraph in self.cash_in:
            assert paragraph is not None
            y = self.math.draw(paragraph, self.font, 834, y, 484, 24, ink) + 22

        close = rl.Rectangle(*self.CLOSE)
        draw_symbol_button(self.font, close, "cancel", hover=hovered(close, self.pointer))

    def unload(self):
        self.math.unload()
