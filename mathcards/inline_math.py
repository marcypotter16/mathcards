"""Wrap Raylib text and inline Typst formulas on the same lines."""

import re
from dataclasses import dataclass

import pyray as rl

from mathcards.card_visual import Formula, text
from mathcards.formula_renderer import TypstFormulaRenderer

INLINE_FORMULA = re.compile(r"(?<!\\)\$((?:\\.|[^\\$\n])+)\$")


@dataclass(frozen=True)
class MathRun:
    source: str
    formula: Formula


type InlineRun = str | MathRun
type Paragraphs = list[list[list[InlineRun]]]
type MeasuredRun = tuple[InlineRun, float, float]


class InlineMath:
    def __init__(self, tfr: TypstFormulaRenderer):
        self.tfr = tfr
        self.formulas: dict[str, MathRun] = {}

    def prepare(self, value: str) -> Paragraphs | None:
        if "$" not in value:
            return None
        paragraphs: Paragraphs = []
        for paragraph in value.split("\n"):
            words: list[list[InlineRun]] = []
            word: list[InlineRun] = []
            for index, part in enumerate(INLINE_FORMULA.split(paragraph)):
                if index % 2:
                    source = part.strip()
                    if not source:
                        word.append("$" + part + "$")
                        continue
                    if source not in self.formulas:
                        formula = Formula(self.tfr, source, fill="#ffffff", margin_pt=0.5, inline=True)
                        self.formulas[source] = MathRun(source, formula)
                    word.append(self.formulas[source])
                    continue
                for chunk in re.findall(r"\s+|\S+", part.replace(r"\$", "$")):
                    if not chunk.isspace():
                        word.append(chunk)
                    elif word:
                        words.append(word)
                        word = []
            if word:
                words.append(word)
            paragraphs.append(words)
        return paragraphs

    def update(self):
        for run in self.formulas.values():
            run.formula.update()

    def unload(self):
        for run in self.formulas.values():
            run.formula.unload()

    @staticmethod
    def _measure(run: InlineRun, font, size: float) -> MeasuredRun:
        if isinstance(run, MathRun):
            texture = run.formula.texture
            if texture is not None:
                scale = size * 72 / (Formula.PPI * Formula.POINT_SIZE)
                return run, texture.width * scale, texture.height * scale
            run = "$" + run.source + "$" if run.formula.error else "…"
        return run, rl.measure_text_ex(font, run, size, 0.6).x, size

    @staticmethod
    def _draw_line(line: list[MeasuredRun], font, x, y, size, color, line_spacing):
        height = max(size, max((h for _, _, h in line), default=0))
        for run, width, run_height in line:
            top = y + (height - run_height) / 2
            if isinstance(run, MathRun):
                run.formula.draw(x, top, width, run_height, tint=color)
            elif run != " ":
                text(font, run, x, top, run_height, color)
            x += width
        return y + height * line_spacing

    def draw(self, paragraphs: Paragraphs, font, x, y, width, size, color, line_spacing=1.35):
        space = self._measure(" ", font, size)
        for words in paragraphs:
            line: list[MeasuredRun] = []
            used = 0.0
            for word in words:
                measured = [self._measure(run, font, size) for run in word]
                word_width = sum(w for _, w, _ in measured)
                if word_width > width:
                    scale = width / word_width
                    measured = [(run, w * scale, h * scale) for run, w, h in measured]
                    word_width = width
                if line and used + space[1] + word_width > width:
                    y = self._draw_line(line, font, x, y, size, color, line_spacing)
                    line = []
                    used = 0.0
                if line:
                    line.append(space)
                    used += space[1]
                line.extend(measured)
                used += word_width
            y = self._draw_line(line, font, x, y, size, color, line_spacing)
        return y
