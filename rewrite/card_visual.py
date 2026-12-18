"""Raylib presentation of headless cards, with no match or StateManager dependency."""

import pyray as rl
from mathematics.products import element_typst

from rewrite.card_manager import CardPose
from rewrite.formula_renderer import TypstFormulaRenderer
from rewrite.headless.card import Card, OperatorCard, RingElementCard

INK = rl.Color(40, 43, 40, 255)
PAPER = rl.Color(250, 244, 230, 255)
MUTED = rl.Color(119, 119, 103, 255)


def text(font, value, x, y, size, color=INK):
    rl.draw_text_ex(font, str(value), rl.Vector2(x, y), size, 0.6, color)


class Formula:
    """Compile in the existing worker pool, upload once on the render thread."""

    def __init__(self, tfr: TypstFormulaRenderer, source: str):
        header = '#set page(width: auto, height: auto, margin: 2pt, fill: none)\n'
        header += '#set text(size: 28pt, fill: rgb("#282b28"))\n'
        header += '#set math.frac(style: "horizontal")\n'
        self.future = tfr.queue_formula(f"$ {source} $", ppi=360, custom_header=header)
        self.texture = None
        self.error = None

    def update(self):
        if self.future is not None and self.future.done():
            result = self.future.result()
            self.future = None
            if result.success:
                self.texture = rl.load_texture(str(result.png_path.resolve()))
                rl.set_texture_filter(self.texture, rl.TextureFilter.TEXTURE_FILTER_BILINEAR)
            else:
                self.error = result.stderr
                print(f"[formula error] {self.error}", flush=True)

    def draw(self, x, y, width, height, *, align_left=False):
        if self.texture is None:
            return
        tex = self.texture
        scale = min(width / tex.width, height / tex.height)
        w, h = tex.width * scale, tex.height * scale
        rl.draw_texture_pro(
            tex, rl.Rectangle(0, 0, tex.width, tex.height),
            rl.Rectangle(x if align_left else x + (width - w) / 2, y + (height - h) / 2, w, h),
            rl.Vector2(0, 0), 0, rl.WHITE,
        )

    def unload(self):
        if self.texture is not None:
            rl.unload_texture(self.texture)
            self.texture = None


def appearance(card: Card):
    """A value snapshot also detects in-place edits to mutable headless data."""
    if isinstance(card, RingElementCard):
        value = element_typst(card.current_value)
        ring = card.ring.typst_str
        kind = type(card.current_value).__name__
        label, rgb = {
            "Frac": ("FRACTION", (54, 120, 181)),
            "Polynomial": ("POLYNOMIAL", (38, 122, 103)),
        }.get(kind, ("ELEMENT", (215, 91, 54)))
        return card.name, value, ring, label, rgb
    if isinstance(card, OperatorCard):
        expression = {
            "addition": "+", "subtraction": "-", "multiplication": "times",
            "inversion": "x^(-1)",
        }.get(card.name, f'text("{card.name}")')
        return card.name, expression, None, "OPERATOR", (112, 85, 160)
    expression = {"localize": "R_x", "category cring": 'text("CRing")',
                  "change ring": "R arrow.r S", "quotient by": "R slash (a)",
                  "view as integers": "ZZ", "R x S": "R times S",
                  "Tensor Product": "R times.circle_ZZ S"}.get(card.name, 'star')
    return card.name, expression, None, "SPELL", (193, 139, 47)


class CardVisual:
    WIDTH, HEIGHT = 150, 225
    TEXTURE_SCALE = 2
    PADDING = 20  # Transparent room for the original shader's outer glow.
    texture_width, texture_height = WIDTH + 2 * PADDING, HEIGHT + 2 * PADDING

    def __init__(self, card_id: int, data: Card, tfr: TypstFormulaRenderer, font):
        self.card_id = card_id
        self.tfr, self.font = tfr, font
        self.signature = None
        self.pose = self.home = CardPose(0, 0)
        self.positioned = False
        self.playable = True
        self.face = rl.load_render_texture(self.texture_width * self.TEXTURE_SCALE,
                                           self.texture_height * self.TEXTURE_SCALE)
        rl.set_texture_filter(self.face.texture, rl.TextureFilter.TEXTURE_FILTER_BILINEAR)
        self.formula = self.ring_formula = None
        self.dirty = True
        self.sync(data)

    def sync(self, data: Card):
        signature = appearance(data)
        if signature == self.signature:
            return
        for formula in (self.formula, self.ring_formula):
            if formula is not None:
                formula.unload()
        self.signature = signature
        self.formula = Formula(self.tfr, signature[1])
        self.ring_formula = Formula(self.tfr, signature[2]) if signature[2] else None
        self.dirty = True

    @property
    def ready(self):
        return all(f is None or f.future is None for f in (self.formula, self.ring_formula))

    def update(self):
        for formula in (self.formula, self.ring_formula):
            if formula is not None:
                pending = formula.future is not None
                formula.update()
                if pending and formula.future is None:
                    self.dirty = True
        if self.dirty:
            self._bake()

    def _bake(self):
        rl.begin_texture_mode(self.face)
        rl.clear_background(rl.BLANK)
        # Work in the same card coordinates while baking a higher-resolution face.
        rl.begin_mode_2d(rl.Camera2D(
            rl.Vector2(self.PADDING * self.TEXTURE_SCALE, self.PADDING * self.TEXTURE_SCALE),
            rl.Vector2(0, 0), 0, self.TEXTURE_SCALE,
        ))
        try:
            self._draw_face_contents()
        finally:
            rl.end_mode_2d()
            rl.end_texture_mode()
        self.dirty = False

    def _draw_face_contents(self):
        assert self.signature is not None and self.formula is not None
        name, _, _, label, rgb = self.signature
        accent = rl.Color(rgb[0], rgb[1], rgb[2], 255)
        rl.draw_rectangle_rounded(rl.Rectangle(0, 0, 150, 225), 0.1, 8, accent)
        rl.draw_rectangle_rounded(rl.Rectangle(5, 5, 140, 215), 0.08, 8, PAPER)
        rl.draw_rectangle(5, 46, 140, 2, accent)
        self.formula.draw(12, 12, 43, 25)
        if self.ring_formula:
            self.ring_formula.draw(68, 13, 65, 24)
        else:
            text(self.font, label, 66, 22, 10, accent)
        text(self.font, label, 15, 65, 11, accent)
        self.formula.draw(14, 88, 122, 84)
        if self.formula.error:
            text(self.font, "Formula error", 15, 125, 14, accent)
        elif self.formula.future:
            text(self.font, "Typesetting...", 15, 125, 14, MUTED)
        rl.draw_line(15, 190, 135, 190, rl.Color(215, 210, 194, 255))
        footer = name if label != "ELEMENT" else "Ring element"
        text(self.font, footer[:19], 15, 201, 12, accent)

    def set_layout(self, x, y, scale=1.0, angle=0.0):
        self.home = CardPose(x, y, scale, angle)
        if not self.positioned:
            self.pose = self.home
            self.positioned = True

    def _draw_texture(self, dx=0, dy=0, tint=rl.WHITE):
        x, y, scale, angle = self.pose.x, self.pose.y, self.pose.scale, self.pose.angle
        width, height = self.texture_width * scale, self.texture_height * scale
        origin = rl.Vector2(width / 2, height / 2)
        source = rl.Rectangle(0, 0, self.face.texture.width, -self.face.texture.height)
        rl.draw_texture_pro(self.face.texture, source, rl.Rectangle(x + dx, y + dy, width, height),
                            origin, angle, tint)

    def draw_shadow(self):
        self._draw_texture(3, 6, rl.Color(0, 0, 0, 55))

    def draw_face(self):
        self._draw_texture(tint=rl.WHITE if self.playable else rl.Color(155, 164, 157, 255))

    def draw(self):
        self.draw_shadow()
        self.draw_face()

    def unload(self):
        for formula in (self.formula, self.ring_formula):
            if formula is not None:
                formula.unload()
        rl.unload_render_texture(self.face)


class ZenCardVisual(CardVisual):
    """A paper face with one central formula and an optional ring below it."""

    def _draw_face_contents(self):
        assert self.formula is not None
        face = rl.Rectangle(0, 0, self.WIDTH, self.HEIGHT)
        rl.draw_rectangle_rounded(face, 0.12, 12, PAPER)
        rl.draw_rectangle_rounded_lines_ex(face, 0.12, 12, 1, rl.Color(211, 199, 175, 255))
        if self.ring_formula is None:
            self.formula.draw(24, 53, 102, 119)
        else:
            self.formula.draw(18, 38, 114, 110)
            self.ring_formula.draw(18, 172, 114, 25)
        if self.formula.error or (self.ring_formula is not None and self.ring_formula.error):
            message = "Formula error"
            width = rl.measure_text_ex(self.font, message, 12, 0.6).x
            text(self.font, message, (self.WIDTH - width) / 2, 202, 12, MUTED)
