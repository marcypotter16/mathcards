"""Morphism construction on the same logical canvas as the game table."""
from typing import Any, Callable
import pyray as rl
from mathematics.base import CommUnitRing
from mathematics.ring import ZZn
from mathematics.ring_maps import RingMap, generators, ring_choices
from mathcards.card_visual import Formula, INK, PAPER, text
from mathcards.formula_renderer import TypstFormulaRenderer
from mathcards.ring_el_widget import RingElementConstructor
from mathcards.symbol_button import draw_symbol_button

GREEN = rl.Color(20, 52, 43, 255)
GOLD = rl.Color(224, 185, 112, 255)
MUTED = rl.Color(119, 119, 103, 255)
LINE = rl.Color(211, 199, 171, 255)


class MorphismConstructorState:
    def __init__(self, tfr: TypstFormulaRenderer, domain: CommUnitRing,
                 codomain: CommUnitRing, on_complete: Callable[[dict[Any, Any]], None] | None = None,
                 font: rl.Font | None = None, *, choose_ring=False):
        self.tfr, self.domain, self.codomain = tfr, domain, codomain
        self.font = font if font is not None else rl.get_font_default()
        self.on_complete = on_complete
        self.closed = False
        self.confirmed = False
        self.choose_ring = choose_ring
        self.entries = None
        self.rec: RingElementConstructor | None = None
        self.generators: list[Any] = []
        self.assigned_images: dict[int, Any] = {}
        self.formulas: list[Formula] = []
        self.gen_hitboxes: dict[int, rl.Rectangle] = {}
        self.options = ring_choices(domain)
        if codomain not in self.options:
            self.options.insert(0, codomain)
        self.option_index = self.options.index(codomain)
        self.is_valid = False
        self.validation_message = ""
        self.btn_exit = rl.Rectangle(1240, 170, 140, 46)
        self.btn_previous = rl.Rectangle(1080, 270, 50, 44)
        self.btn_next = rl.Rectangle(1320, 270, 50, 44)
        self.btn_mod_minus = rl.Rectangle(1080, 326, 50, 40)
        self.btn_mod_plus = rl.Rectangle(1320, 326, 50, 40)
        self.btn_reset = rl.Rectangle(220, 784, 160, 52)
        self.btn_confirm = rl.Rectangle(1110, 784, 270, 52)
        self.set_codomain(codomain)

    @property
    def choice(self) -> RingMap:
        return RingMap(self.domain, self.codomain,
                       tuple(self.assigned_images[i] for i in range(len(self.generators))))

    def set_codomain(self, ring):
        self.codomain = ring
        self.assigned_images.clear()
        try:
            self.generators = generators(self.domain)
            self.assigned_images[0] = ring.one
        except ValueError:
            self.generators = []
        self.rebuild_formula()

    def rebuild_formula(self):
        for formula in self.formulas:
            formula.unload()
        self.formulas = [Formula(self.tfr, f"{self.domain.typst_str} arrow.r {self.codomain.typst_str}")]
        self.gen_hitboxes.clear()
        for i, gen in enumerate(self.generators):
            image = self.assigned_images.get(i)
            source = getattr(gen, "typst_str", str(gen))
            destination = "?" if image is None else getattr(image, "typst_str", str(image))
            self.formulas.extend((Formula(self.tfr, source), Formula(self.tfr, destination)))
            self.gen_hitboxes[i] = rl.Rectangle(930, 430 + i * 120, 300, 82)
        self._validate_homomorphism()

    def _validate_homomorphism(self):
        self.is_valid = False
        if not self.generators:
            self.validation_message = "This source ring is not supported yet."
            return
        if len(self.assigned_images) != len(self.generators):
            self.validation_message = "Choose an image for each generator."
            return
        try:
            self.choice.build()
        except (ValueError, TypeError, ArithmeticError, NotImplementedError) as error:
            self.validation_message = str(error)
            return
        if self.choose_ring and self.domain == self.codomain:
            self.validation_message = "Choose a different destination ring."
            return
        self.is_valid = True
        self.validation_message = "The morphism respects the ring relations."

    def _open_element_constructor(self, index, rect):
        self.rec = RingElementConstructor(
            self.codomain, rect, str(self.generators[index]),
            self.assigned_images.get(index, self.codomain.zero),
            lambda value: self._on_image_confirmed(index, value),
            self._on_image_cancelled, self.tfr, self.font)

    def _on_image_confirmed(self, index, value):
        self.assigned_images[index] = value
        self._on_image_cancelled()
        self.rebuild_formula()

    def _on_image_cancelled(self):
        if self.rec is not None:
            self.rec.unload()
            self.rec = None

    def confirm(self):
        self._validate_homomorphism()
        if self.is_valid:
            if self.on_complete:
                self.on_complete(dict(zip(self.generators, self.choice.images)))
            self.closed = True
            self.confirmed = True

    def update(self, dt=None):
        for formula in self.formulas:
            formula.update()
        if self.rec is not None:
            self.rec.update(rl.get_frame_time() if dt is None else dt)
            return
        if rl.is_key_pressed(rl.KeyboardKey.KEY_ENTER):
            self.confirm()
            return
        if not rl.is_mouse_button_pressed(rl.MouseButton.MOUSE_BUTTON_LEFT):
            return
        point = rl.get_mouse_position()
        if rl.check_collision_point_rec(point, self.btn_exit):
            self.closed = True
        elif rl.check_collision_point_rec(point, self.btn_reset):
            self.assigned_images.clear()
            self.rebuild_formula()
        elif rl.check_collision_point_rec(point, self.btn_confirm):
            self.confirm()
        elif self.choose_ring and isinstance(self.codomain, ZZn) and (
                rl.check_collision_point_rec(point, self.btn_mod_minus)
                or rl.check_collision_point_rec(point, self.btn_mod_plus)):
            step = 1 if rl.check_collision_point_rec(point, self.btn_mod_plus) else -1
            self.set_codomain(ZZn(max(2, self.codomain.n + step)))
        elif self.choose_ring and (rl.check_collision_point_rec(point, self.btn_previous)
                                   or rl.check_collision_point_rec(point, self.btn_next)):
            step = 1 if rl.check_collision_point_rec(point, self.btn_next) else -1
            self.option_index = (self.option_index + step) % len(self.options)
            self.set_codomain(self.options[self.option_index])
        else:
            for index, rect in self.gen_hitboxes.items():
                if rl.check_collision_point_rec(point, rect):
                    self._open_element_constructor(index, rect)
                    break

    def _button(self, rect, label):
        hovered = rl.check_collision_point_rec(rl.get_mouse_position(), rect)
        color = rl.Color(231, 207, 159, 255) if hovered else LINE
        rl.draw_rectangle_rounded(rect, 0.14, 8, color)
        size = rl.measure_text_ex(self.font, label, 22, 0.6)
        text(self.font, label, rect.x + (rect.width-size.x)/2, rect.y+(rect.height-size.y)/2,
             22, INK)

    def render(self, logical_texture=None):
        rl.draw_rectangle(0, 0, 1600, 1000, rl.Color(9, 24, 21, 166))
        rl.draw_rectangle_rounded(rl.Rectangle(184, 144, 1240, 730), 0.035, 12, rl.Color(9, 24, 21, 110))
        panel = rl.Rectangle(180, 138, 1240, 730)
        rl.draw_rectangle_rounded(panel, 0.035, 12, PAPER)
        rl.draw_rectangle_rounded_lines_ex(panel, 0.035, 12, 2, GOLD)
        text(self.font, "Change ring" if self.choose_ring else "Morphism", 220, 175, 36, GREEN)
        text(self.font, "Choose the images of the generators.", 220, 224, 19, MUTED)
        self.formulas[0].draw(380, 278, 650, 72)
        if self.choose_ring:
            text(self.font, "Destination", 1155, 245, 17, MUTED)
            self._button(self.btn_previous, "<")
            self._button(self.btn_next, ">")
            text(self.font, f"{self.option_index+1} / {len(self.options)}", 1170, 282, 20, GREEN)
            if isinstance(self.codomain, ZZn):
                self._button(self.btn_mod_minus, "-")
                self._button(self.btn_mod_plus, "+")
                text(self.font, f"n = {self.codomain.n}", 1170, 335, 20, GREEN)
        rl.draw_line(220, 380, 1380, 380, LINE)
        for i, rect in self.gen_hitboxes.items():
            rl.draw_rectangle_rounded(rect, 0.12, 8, rl.Color(238, 229, 207, 255))
            rl.draw_rectangle_rounded_lines_ex(rect, 0.12, 8, 2, GOLD)
            self.formulas[1 + i*2].draw(400, rect.y+8, 220, 66)
            text(self.font, "to", 755, rect.y+25, 22, MUTED)
            self.formulas[2 + i*2].draw(rect.x+12, rect.y+8, rect.width-24, 66)
        text(self.font, self.validation_message, 220, 720, 19, GREEN if self.is_valid else MUTED)
        self._button(self.btn_reset, "Clear")
        point = rl.get_mouse_position()
        draw_symbol_button(self.font, self.btn_exit, "cancel", hover=rl.check_collision_point_rec(point, self.btn_exit))
        draw_symbol_button(self.font, self.btn_confirm, "confirm",
                           hover=rl.check_collision_point_rec(point, self.btn_confirm), enabled=self.is_valid)
        if self.rec is not None:
            self.rec.render(logical_texture)

    def draw(self):
        self.render()

    def unload(self):
        self._on_image_cancelled()
        for formula in self.formulas:
            formula.unload()
        self.formulas.clear()


def main() -> None:
    """Run the recovered constructor with ZZ as domain and ZZ/6 as codomain."""
    from mathematics.ring import ZZ, ZZn
    from mathcards.card_manager import canvas_viewport
    from mathcards.settings import CACHE_DIR, FONT_PATH

    rl.set_config_flags(rl.ConfigFlags.FLAG_WINDOW_RESIZABLE | rl.ConfigFlags.FLAG_MSAA_4X_HINT)
    rl.init_window(1280, 720, "Mathcards - Morphism constructor")
    rl.set_exit_key(0)
    rl.set_target_fps(60)
    font = rl.load_font_ex(FONT_PATH, 64, None, 0)
    rl.set_texture_filter(font.texture, rl.TextureFilter.TEXTURE_FILTER_BILINEAR)
    target = rl.load_render_texture(1600, 1000)
    rl.set_texture_filter(target.texture, rl.TextureFilter.TEXTURE_FILTER_BILINEAR)
    tfr = TypstFormulaRenderer(cache_directory=CACHE_DIR)
    state = MorphismConstructorState(tfr, ZZ(), ZZn(6), on_complete=print, font=font)
    try:
        while not rl.window_should_close() and not state.closed:
            x, y, scale = canvas_viewport((rl.get_screen_width(), rl.get_screen_height()), (1600, 1000))
            rl.set_mouse_offset(-int(x), -int(y))
            rl.set_mouse_scale(1 / scale, 1 / scale)
            if rl.is_key_pressed(rl.KeyboardKey.KEY_ESCAPE) and state.rec is None:
                state.closed = True
            state.update(rl.get_frame_time())
            rl.begin_texture_mode(target)
            rl.clear_background(rl.Color(16, 23, 30, 255))
            state.render()
            rl.end_texture_mode()
            rl.begin_drawing()
            rl.clear_background(rl.BLACK)
            rl.draw_texture_pro(target.texture, rl.Rectangle(0, 0, 1600, -1000),
                                rl.Rectangle(x, y, 1600 * scale, 1000 * scale),
                                rl.Vector2(0, 0), 0, rl.WHITE)
            rl.end_drawing()
    finally:
        state.unload()
        tfr.shutdown()
        rl.unload_render_texture(target)
        rl.unload_font(font)
        rl.close_window()


if __name__ == "__main__":
    main()
