"""Raylib presentation of headless cards, with no match or StateManager dependency."""

import pyray as rl

from mathematics.products import element_typst
from mathcards.card_manager import CardPose
from mathcards.formula_renderer import TypstFormulaRenderer
from mathcards.headless.card import Card, InsightCard, OperatorCard, RecursionCard, RingElementCard

INK = rl.Color(40, 43, 40, 255)
PAPER = rl.Color(250, 244, 230, 255)
MUTED = rl.Color(119, 119, 103, 255)
type CardAppearance = tuple[str, str, str | None, str, tuple[int, int, int]]


def text(font, value, x, y, size, color=INK):
    rl.draw_text_ex(font, str(value), rl.Vector2(x, y), size, 0.6, color)


class Formula:
    """Compile in the existing worker pool, upload once on the render thread."""

    POINT_SIZE = 28
    PPI = 360

    def __init__(self, tfr: TypstFormulaRenderer, source: str, *, fill="#282b28", margin_pt=2.0, inline=False):
        header = f'#set page(width: auto, height: auto, margin: {margin_pt:g}pt, fill: none)\n'
        header += f'#set text(size: {self.POINT_SIZE}pt, fill: rgb("{fill}"))\n'
        header += '#set math.frac(style: "horizontal")\n'
        expression = f"${source}$" if inline else f"$ {source} $"
        self.future = tfr.queue_formula(expression, ppi=self.PPI, custom_header=header)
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

    def draw_bounds(self, x, y, width, height, *, align_left=False) -> rl.Rectangle | None:
        tex = self.texture
        if tex is None:
            return None
        scale = min(width / tex.width, height / tex.height)
        w, h = tex.width * scale, tex.height * scale
        return rl.Rectangle(x if align_left else x + (width - w) / 2, y + (height - h) / 2, w, h)

    def draw(self, x, y, width, height, *, align_left=False, tint=rl.WHITE):
        tex = self.texture
        bounds = self.draw_bounds(x, y, width, height, align_left=align_left)
        if tex is None or bounds is None:
            return
        rl.draw_texture_pro(
            tex, rl.Rectangle(0, 0, tex.width, tex.height),
            bounds, rl.Vector2(0, 0), 0, tint,
        )

    def unload(self):
        if self.texture is not None:
            rl.unload_texture(self.texture)
            self.texture = None


def appearance(card: Card) -> CardAppearance:
    """A value snapshot also detects in-place edits to mutable headless data."""
    if isinstance(card, RingElementCard):
        value = card.displayed_expression or element_typst(card.current_value)
        ring = card.ring.typst_str
        kind = type(card.current_value).__name__
        label, rgb = {
            "Frac": ("FRACTION", (54, 120, 181)),
            "Polynomial": ("POLYNOMIAL", (38, 122, 103)),
        }.get(kind, ("ELEMENT", (215, 91, 54)))
        return card.name, value, ring, label, rgb
    if isinstance(card, OperatorCard):
        return card.name, card.formula, None, "OPERATOR", (112, 85, 160)
    if isinstance(card, (InsightCard, RecursionCard)):
        return card.name, card.formula, None, "INSIGHT", (113, 81, 157)
    return card.name, card.formula, None, "MATH", (193, 139, 47)


class CardVisual:
    WIDTH, HEIGHT = 150, 225
    TEXTURE_SCALE = 2
    PADDING = 20  # Transparent room for the original shader's outer glow.
    texture_width, texture_height = WIDTH + 2 * PADDING, HEIGHT + 2 * PADDING
    SLOT_ROUNDNESS = 0.1
    FACE_ROUNDNESS = 0.1
    FORMULA_FILL = "#282b28"

    def describe(self, data: Card) -> CardAppearance:
        return appearance(data)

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
        signature = self.describe(data)
        if signature == self.signature:
            return
        for formula in (self.formula, self.ring_formula):
            if formula is not None:
                formula.unload()
        self.signature = signature
        self.formula = Formula(self.tfr, signature[1], fill=self.FORMULA_FILL, margin_pt=0.5)
        self.ring_formula = Formula(self.tfr, signature[2], fill=self.FORMULA_FILL) if signature[2] else None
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
        if label == "INSIGHT":
            self.formula.draw(10, 76, 130, 108)
        else:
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

    def _draw_texture(self, dx=0, dy=0, tint=rl.WHITE, width_scale=1.0):
        x, y, scale, angle = self.pose.x, self.pose.y, self.pose.scale, self.pose.angle
        width, height = self.texture_width * scale * width_scale, self.texture_height * scale
        origin = rl.Vector2(width / 2, height / 2)
        source = rl.Rectangle(0, 0, self.face.texture.width, -self.face.texture.height)
        rl.draw_texture_pro(self.face.texture, source, rl.Rectangle(x + dx, y + dy, width, height),
                            origin, angle, tint)

    def draw_shadow(self, *, width_scale=1.0):
        self._draw_texture(3, 6, rl.Color(0, 0, 0, 55), width_scale)

    def draw_face(self, *, width_scale=1.0):
        self._draw_texture(tint=rl.WHITE if self.playable else rl.Color(155, 164, 157, 255),
                           width_scale=width_scale)

    def draw(self, *, width_scale=1.0):
        self.draw_shadow(width_scale=width_scale)
        self.draw_face(width_scale=width_scale)

    def draw_highlight(self, color):
        pose = self.pose
        w, h = self.WIDTH * pose.scale + 7, self.HEIGHT * pose.scale + 7
        rl.draw_rectangle_pro(rl.Rectangle(pose.x, pose.y, w, h),
                              rl.Vector2(w / 2, h / 2), pose.angle, color)

    def unload(self):
        for formula in (self.formula, self.ring_formula):
            if formula is not None:
                formula.unload()
        rl.unload_render_texture(self.face)


class ZenCardVisual(CardVisual):
    """A paper face with one central formula and an optional ring below it."""

    FACE_ROUNDNESS = 0.12

    def _draw_face_contents(self):
        assert self.signature is not None and self.formula is not None
        face = rl.Rectangle(0, 0, self.WIDTH, self.HEIGHT)
        rl.draw_rectangle_rounded(face, self.FACE_ROUNDNESS, 12, PAPER)
        rl.draw_rectangle_rounded_lines_ex(face, self.FACE_ROUNDNESS, 12, 1, rl.Color(211, 199, 175, 255))
        if self.signature[3] == "INSIGHT":
            self.formula.draw(9, 20, 132, 176)
        elif self.ring_formula is None:
            self.formula.draw(24, 53, 102, 119)
        else:
            self.formula.draw(18, 38, 114, 110)
            self.ring_formula.draw(18, 172, 114, 25)
        if self.formula.error or (self.ring_formula is not None and self.ring_formula.error):
            message = "Formula error"
            width = rl.measure_text_ex(self.font, message, 12, 0.6).x
            text(self.font, message, (self.WIDTH - width) / 2, 202, 12, MUTED)


class DarkCardVisual(ZenCardVisual):
    """A dark face whose formula, border, and hover glow share a type accent."""

    FACE_ROUNDNESS = SLOT_ROUNDNESS = 0.032
    FORMULA_FILL = "#ffffff"
    FACE_COLOR = (19, 28, 36)
    BORDER_BASE = FACE_COLOR
    ACCENTS = {
        "element": (244, 211, 94),  # #f4d35e
        "operator": (201, 203, 163),  # #c9cba3
        "insight": (217, 200, 255),  # #d9c8ff
        "math": (226, 109, 92),  # #e26d5c
    }

    def describe(self, data: Card) -> CardAppearance:
        name, value, ring, label, _ = super().describe(data)
        kind = {"OPERATOR": "operator", "INSIGHT": "insight", "MATH": "math"}.get(label, "element")
        return name, value, ring, label, self.ACCENTS[kind]

    def _draw_face_contents(self):
        assert self.signature is not None and self.formula is not None
        red, green, blue = self.signature[4]
        accent = rl.Color(red, green, blue, 255)
        border_red, border_green, border_blue = (
            round(base * 0.7 + channel * 0.3)
            for base, channel in zip(self.BORDER_BASE, (red, green, blue))
        )
        border = rl.Color(border_red, border_green, border_blue, 255)
        face = rl.Rectangle(0, 0, self.WIDTH, self.HEIGHT)
        face_red, face_green, face_blue = self.FACE_COLOR
        rl.draw_rectangle_rounded(face, self.FACE_ROUNDNESS, 8, rl.Color(face_red, face_green, face_blue, 255))
        rl.draw_rectangle_rounded_lines_ex(face, self.FACE_ROUNDNESS, 8, 1, border)
        if self.signature[3] == "INSIGHT":
            self.formula.draw(9, 20, 132, 176, tint=accent)
        else:
            self.formula.draw(16, 78, 118, 58, tint=accent)
        if self.ring_formula is not None:
            self.ring_formula.draw(18, 156, 114, 22, tint=accent)
        if self.formula.error or (self.ring_formula is not None and self.ring_formula.error):
            message = "Formula error"
            width = rl.measure_text_ex(self.font, message, 12, 0.6).x
            text(self.font, message, (self.WIDTH - width) / 2, 202, 12, accent)

    def draw_highlight(self, color):
        pose = self.pose
        w, h = self.WIDTH * pose.scale + 5, self.HEIGHT * pose.scale + 5
        rl.rl_push_matrix()
        try:
            rl.rl_translatef(pose.x, pose.y, 0)
            rl.rl_rotatef(pose.angle, 0, 0, 1)
            rl.draw_rectangle_rounded(rl.Rectangle(-w / 2, -h / 2, w, h), self.FACE_ROUNDNESS, 8, color)
        finally:
            rl.rl_pop_matrix()


class DarkPaletteOne(DarkCardVisual):
    BORDER_BASE = (13, 59, 102)  # #0d3b66
    ACCENTS = {
        "element": (244, 211, 94), "operator": (250, 240, 202),
        "insight": (250, 240, 202), "math": (244, 211, 94),
    }


class DarkPaletteTwo(DarkCardVisual):
    ACCENTS = {
        "element": (234, 215, 195), "operator": (220, 224, 217),
        "insight": (251, 246, 239), "math": (234, 215, 195),
    }


class DarkPaletteThree(DarkCardVisual):
    ACCENTS = {
        "element": (255, 225, 168), "operator": (201, 203, 163),
        "insight": (255, 225, 168), "math": (226, 109, 92),
    }


CARD_STYLES: dict[str, type[CardVisual]] = {
    "dark": DarkCardVisual,
    "dark-1": DarkPaletteOne,
    "dark-2": DarkPaletteTwo,
    "dark-3": DarkPaletteThree,
    "zen": ZenCardVisual,
    "classic": CardVisual,
}
