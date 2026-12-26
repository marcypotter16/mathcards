"""Inspect a recognized map and submit it through the normal action path."""

import pyray as rl

from mathematics.tensors import TensorRing
from mathcards.card_visual import PAPER, Formula, text
from mathcards.headless.actions import ApplyIsomorphismAction
from mathcards.morphism import GOLD, GREEN, LINE, MUTED
from mathcards.symbol_button import draw_symbol_button, hovered


class IsomorphismPanel:
    STEPS_PER_PAGE = 4

    def __init__(self, renderer):
        self.renderer = renderer
        self.options = renderer.isomorphisms
        self.index = 0
        self.closed = False
        self.pointer = None
        self.formulas = []
        self.cancel = rl.Rectangle(250, 722, 160, 55)
        self.confirm = rl.Rectangle(1070, 722, 270, 55)
        self.previous = rl.Rectangle(1104, 104, 48, 42)
        self.next = rl.Rectangle(1292, 104, 48, 42)
        self.previous_page = rl.Rectangle(1104, 375, 48, 36)
        self.next_page = rl.Rectangle(1292, 375, 48, 36)
        self._show_option()

    def _show_option(self):
        self.unload()
        option = self.options[self.index]
        source, target = option.choice.source, option.choice.target
        self.action = ApplyIsomorphismAction(self.renderer.viewer, option.choice)
        self.allowed, self.reason = self.action.can_apply(self.renderer.gs)
        self.page = 0
        self.steps = option.proof.steps
        self.pages = (len(self.steps) + self.STEPS_PER_PAGE - 1) // self.STEPS_PER_PAGE
        self.formulas = [Formula(self.renderer.tfr, value)
                         for value in (source.typst_str, target.typst_str, option.proof.element_map,
                                       *(step.statement for step in self.steps))]

    def update(
        self, position: tuple[float, float] | None, *, pressed: bool = False, enter: bool = False,
    ) -> ApplyIsomorphismAction | None:
        self.pointer = position
        for formula in self.formulas:
            formula.update()

        def hit(rect):
            return pressed and position is not None and rl.check_collision_point_rec(rl.Vector2(*position), rect)

        if hit(self.cancel):
            self.closed = True
        elif self.allowed and (enter or hit(self.confirm)):
            self.closed = True
            return self.action
        elif hit(self.previous_page) and self.page > 0:
            self.page -= 1
        elif hit(self.next_page) and self.page + 1 < self.pages:
            self.page += 1
        elif len(self.options) > 1:
            change = int(hit(self.next)) - int(hit(self.previous))
            if change:
                self.index = (self.index + change) % len(self.options)
                self._show_option()
        return None

    def draw(self):
        font = self.renderer.font
        rl.draw_rectangle(0, 0, 1600, 1000, rl.Color(9, 24, 21, 166))
        area = rl.Rectangle(200, 82, 1200, 725)
        rl.draw_rectangle_rounded(area, 0.05, 12, PAPER)
        rl.draw_rectangle_rounded_lines_ex(area, 0.05, 12, 2, GOLD)
        text(font, "Recognized isomorphism", 250, 104, 35, GREEN)
        text(font, "Active ring", 275, 162, 21, MUTED)
        text(font, "Recognized as", 855, 162, 21, MUTED)
        self.formulas[0].draw(275, 192, 505, 66)
        self.formulas[1].draw(855, 192, 460, 66)
        rl.draw_line(805, 162, 805, 256, LINE)
        rl.draw_line(250, 270, 1340, 270, LINE)
        text(font, "Element map", 250, 289, 22, GREEN)
        if isinstance(self.options[self.index].choice.source, TensorRing):
            text(font, "Extend by addition", 250, 318, 17, MUTED)
        self.formulas[2].draw(455, 280, 875, 70)
        rl.draw_line(250, 361, 1340, 361, LINE)
        text(font, "Recognition steps", 250, 378, 25, GREEN)
        start = self.page * self.STEPS_PER_PAGE
        for row, step in enumerate(self.steps[start:start + self.STEPS_PER_PAGE]):
            index = start + row
            y = 416 + 74 * row
            text(font, str(index + 1), 250, y + 6, 21, MUTED)
            self.formulas[3 + index].draw(305, y, 1010, 43, align_left=True)
            size = min(19, 1030 * 19 / rl.measure_text_ex(font, step.reason, 19, 0.6).x)
            text(font, step.reason, 305, y + 44, size, GREEN)
        if self.reason:
            text(font, self.reason.capitalize(), 435, 738, 18, MUTED)

        def button(rect, label, active=True):
            rl.draw_rectangle_rounded(rect, 0.2, 8, GOLD if active else LINE)
            width = rl.measure_text_ex(font, label, 22, 0.6).x
            text(font, label, rect.x+(rect.width-width)/2, rect.y+(rect.height-22)/2, 22, GREEN)

        if len(self.options) > 1:
            button(self.previous, "<")
            button(self.next, ">")
            text(font, f"{self.index+1} / {len(self.options)}", 1175, 113, 22, GREEN)
        if self.pages > 1:
            button(self.previous_page, "<", self.page > 0)
            button(self.next_page, ">", self.page + 1 < self.pages)
            text(font, f"{self.page+1} / {self.pages}", 1175, 381, 21, GREEN)
        draw_symbol_button(font, self.cancel, "cancel", hover=hovered(self.cancel, self.pointer))
        draw_symbol_button(font, self.confirm, "confirm", hover=hovered(self.confirm, self.pointer),
                           enabled=self.allowed)

    def unload(self):
        for formula in self.formulas:
            formula.unload()
        self.formulas.clear()
