"""Build a cyclic ideal or subgroup without selecting cards from the table."""

import pyray as rl

from mathematics.base import Category
from mathematics.products import ProductRing, ZeroRing
from mathematics.ring import QQ, ZZ, ZZn
from rewrite.card_visual import Formula, PAPER, text
from rewrite.headless.actions import PlayProductAction, PlayQuotientAction, PlayTensorAction
from rewrite.morphism import GREEN, GOLD, MUTED, LINE


class QuotientBuilderState:
    title = "Build a quotient"
    confirm_label = "Form quotient"
    default_input = ""
    input_characters = "0123456789-,; "
    inline_denominator = True

    def __init__(self, renderer, card_id):
        self.renderer = renderer
        self.card_id = card_id
        self.entries = None
        self.closed = self.confirmed = False
        self.is_valid = False
        self.generator_text = self.default_input
        self.replace_input = True
        self.editing = not self.inline_denominator
        self.formula = None
        self.numerator = (Formula(renderer.tfr, renderer.gs.active_ring.typst_str)
                          if self.inline_denominator else None)
        self.message = ""
        self.field = rl.Rectangle(520, 425, 560, 66) if self.inline_denominator else rl.Rectangle(420, 345, 760, 70)
        self.cancel_button = rl.Rectangle(230, 770, 160, 52)
        self.confirm_button = rl.Rectangle(1110, 770, 260, 52)
        self.rebuild()

    def action(self) -> PlayQuotientAction | PlayProductAction:
        left, separator, right = self.generator_text.partition(";")
        values = tuple(int(value.strip()) for value in left.split(","))
        other = tuple(int(value.strip()) for value in right.split(",")) if separator else None
        return PlayQuotientAction(self.renderer.viewer, self.card_id, values, other)

    def description(self) -> tuple[str, str]:
        if isinstance(self.renderer.gs.active_ring, ProductRing):
            return "Factor ideals", "Enter left and right generators separated by a semicolon, for example 4; 6."
        subgroup = self.renderer.gs.active_cat == Category.AbGp
        return ("Subgroup generators" if subgroup else "Ideal generators",
                "Enter integer generators separated by commas, for example 6, 9.")

    def preview(self, action):
        if isinstance(action, PlayProductAction):
            return action.construction(self.renderer.gs)
        return action.quotient(self.renderer.gs)

    def rebuild(self):
        if self.formula:
            self.formula.unload()
            self.formula = None
        self.is_valid = False
        self.message = ""
        if not self.generator_text.strip() and self.inline_denominator:
            return
        try:
            action = self.action()
            self.is_valid, reason = action.can_apply(self.renderer.gs)
            self.message = reason or ""
            if self.is_valid and not self.inline_denominator:
                choice = self.preview(action)
                self.formula = Formula(self.renderer.tfr, choice.typst_str)
        except ValueError:
            self.message = "Check your input."

    def confirm(self):
        self.rebuild()
        if self.is_valid:
            self.confirmed = self.closed = True

    def update(self):
        if self.numerator:
            self.numerator.update()
        if self.formula:
            self.formula.update()
        if rl.is_mouse_button_pressed(rl.MouseButton.MOUSE_BUTTON_LEFT):
            point = rl.get_mouse_position()
            if rl.check_collision_point_rec(point, self.cancel_button):
                self.closed = True
                return
            if rl.check_collision_point_rec(point, self.confirm_button):
                self.confirm()
                return
            if self.inline_denominator:
                self.editing = rl.check_collision_point_rec(point, self.denominator_bounds())
        changed = False
        character = rl.get_char_pressed()
        while character:
            symbol = chr(character)
            if self.editing and symbol in self.input_characters and len(self.generator_text) < 120:
                if self.replace_input:
                    self.generator_text = ""
                    self.replace_input = False
                self.generator_text += symbol
                changed = True
            character = rl.get_char_pressed()
        if self.editing and rl.is_key_pressed(rl.KeyboardKey.KEY_BACKSPACE):
            self.generator_text = "" if self.replace_input else self.generator_text[:-1]
            self.replace_input = False
            changed = True
        if changed:
            self.rebuild()
        if rl.is_key_pressed(rl.KeyboardKey.KEY_ENTER):
            if self.inline_denominator and self.editing:
                if self.is_valid:
                    self.editing = False
            else:
                self.confirm()

    def denominator_bounds(self):
        if self.editing or self.generator_text:
            return self.field
        return rl.Rectangle(758, self.field.y, 84, self.field.height)

    def draw(self):
        font = self.renderer.font
        label, hint = self.description()
        rl.draw_rectangle(0, 0, 1600, 1000, rl.Color(9, 24, 21, 166))
        rect = rl.Rectangle(180, 138, 1240, 730)
        rl.draw_rectangle_rounded(rect, 0.035, 12, PAPER)
        rl.draw_rectangle_rounded_lines_ex(rect, 0.035, 12, 2, GOLD)
        text(font, self.title, 230, 180, 36, GREEN)
        if self.inline_denominator:
            assert self.numerator is not None
            self.numerator.draw(450, 254, 700, 125)
            rl.draw_line_ex(rl.Vector2(450, 405), rl.Vector2(1150, 405), 3, GREEN)
            box = self.denominator_bounds()
            label = (self.generator_text + "|" if self.editing else
                     f"({self.generator_text})" if self.generator_text else "?")
            rl.draw_rectangle_rounded(box, 0.16, 8, GOLD if not self.generator_text and not self.editing else LINE)
            if self.editing:
                rl.draw_rectangle_rounded_lines_ex(box, 0.16, 8, 2, GOLD)
            width = rl.measure_text_ex(font, label, 28, 0.6).x
            size = min(28, 28 * (box.width - 24) / max(width, 1))
            width = rl.measure_text_ex(font, label, size, 0.6).x
            text(font, label, box.x + (box.width - width) / 2, box.y + (box.height - size) / 2, size, GREEN)
            if self.editing:
                text(font, hint, 420, 522, 19, MUTED)
        else:
            text(font, label, 420, 295, 23, GREEN)
            rl.draw_rectangle_rounded(self.field, 0.12, 8, rl.Color(238, 229, 207, 255))
            rl.draw_rectangle_rounded_lines_ex(self.field, 0.12, 8, 2, GOLD)
            text(font, self.generator_text or " ", 440, 363, 25, GREEN)
            text(font, hint, 420, 435, 19, MUTED)
        if self.formula:
            self.formula.draw(420, 490, 760, 170)
        text(font, self.message, 230, 710, 19, GREEN if self.is_valid else MUTED)
        for button, label in ((self.cancel_button, "Cancel"), (self.confirm_button, self.confirm_label)):
            rl.draw_rectangle_rounded(button, 0.14, 8,
                                      GOLD if button is self.confirm_button and self.is_valid else LINE)
            size = rl.measure_text_ex(font, label, 22, 0.6)
            text(font, label, button.x+(button.width-size.x)/2, button.y+(button.height-size.y)/2, 22, GREEN)

    def unload(self):
        if self.numerator:
            self.numerator.unload()
        if self.formula:
            self.formula.unload()
            self.formula = None


class ProductBuilderState(QuotientBuilderState):
    title = "Build a direct product"
    confirm_label = "Form product"
    default_input = "3"
    input_characters = "0123456789ZzQq "
    inline_denominator = False
    construction_action = PlayProductAction

    def description(self) -> tuple[str, str]:
        return "Choose the second factor S", "Enter ZZ, QQ, a modulus from 2 to 9999, or 0 for the zero ring."

    def action(self):
        value = self.generator_text.strip().upper()
        if value == "ZZ":
            factor = ZZ()
        elif value == "QQ":
            factor = QQ()
        else:
            n = int(value)
            if n != 0 and not 2 <= n <= 9999:
                raise ValueError("Choose a supported modulus")
            factor = ZeroRing() if n == 0 else ZZn(n)
        return self.construction_action(self.renderer.viewer, self.card_id, factor)


class TensorBuilderState(ProductBuilderState):
    title = "Tensor product over ZZ"
    confirm_label = "Form tensor product"
    construction_action = PlayTensorAction

    def description(self):
        return "Choose the second factor S", "Enter ZZ, QQ, or a modulus from 2 to 9999."

