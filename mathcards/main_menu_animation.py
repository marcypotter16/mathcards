"""Falling Typst symbols that bounce off the title, buttons, and floor."""

from dataclasses import dataclass
from math import inf
from random import choice, randrange, uniform

import pyray as rl

from mathcards.card_visual import Formula
from mathcards.formula_renderer import TypstFormulaRenderer

SPAWNS_PER_MINUTE = 72
GRAVITY = 175.0
BOUNCE = 0.8
FLOOR_OFFSET = 10
GREEK = (
    "alpha", "beta", "gamma", "delta", "epsilon", "zeta", "eta", "theta",
    "iota", "kappa", "lambda", "mu", "nu", "xi", "omicron", "pi", "rho",
    "sigma", "tau", "upsilon", "phi", "chi", "psi", "omega",
)
SYMBOLS = ("=>", "times.circle", "times", "<=>", "->", "plus.circle", "forall", "exists", "infinity", "sum")
TINTS = (
    rl.Color(184, 203, 222, 125),
    rl.Color(244, 211, 94, 135),
    rl.Color(201, 203, 163, 145),
    rl.Color(217, 200, 255, 145),
)


def _axis_times(start, end, delta, low, high):
    if delta == 0:
        return (-inf, inf) if start < high and end > low else None
    a, b = (low - end) / delta, (high - start) / delta
    return min(a, b), max(a, b)


def _sweep(rect, dx, dy, obstacle):
    """Return contact time in [0, 1] and the axes of the hit faces."""
    x = _axis_times(rect.x, rect.x + rect.width, dx, obstacle.x, obstacle.x + obstacle.width)
    y = _axis_times(rect.y, rect.y + rect.height, dy, obstacle.y, obstacle.y + obstacle.height)
    if x is None or y is None:
        return None
    entry, exit_ = max(x[0], y[0]), min(x[1], y[1])
    if not 0 <= entry <= 1 or entry >= exit_:
        return None
    return entry, x[0] == entry, y[0] == entry


@dataclass
class MenuFormula:
    formula: Formula
    rect: rl.Rectangle
    vx: float
    vy: float
    tint: rl.Color
    age: float = 0
    entered: bool = False

    def _separate(self, obstacle):
        if not rl.check_collision_recs(self.rect, obstacle):
            return
        rect = self.rect
        dx, dy = min(
            (
                (obstacle.x - (rect.x + rect.width) - 0.001, 0),
                (obstacle.x + obstacle.width - rect.x + 0.001, 0),
                (0, obstacle.y - (rect.y + rect.height) - 0.001),
                (0, obstacle.y + obstacle.height - rect.y + 0.001),
            ),
            key=lambda shift: abs(shift[0]) + abs(shift[1]),
        )
        rect.x += dx
        rect.y += dy
        if dx * self.vx < 0:
            self.vx = -self.vx * BOUNCE
        if dy * self.vy < 0:
            self.vy = -self.vy * BOUNCE

    def advance(self, dt, obstacles):
        self.age += dt
        self.vy += GRAVITY * dt
        # A bobbing node can move into an otherwise clear particle between frames.
        for obstacle in obstacles:
            self._separate(obstacle)
        remaining = dt
        for _ in range(4):
            dx, dy = self.vx * remaining, self.vy * remaining
            contacts = (contact for obstacle in obstacles if (contact := _sweep(self.rect, dx, dy, obstacle)) is not None)
            hit = min(contacts, key=lambda contact: contact[0], default=None)
            if hit is None:
                self.rect.x += dx
                self.rect.y += dy
                return
            time, hit_x, hit_y = hit
            # Move to the first contact, reflect the hit components, then use the remaining time.
            self.rect.x += dx * time
            self.rect.y += dy * time
            if hit_x:
                self.rect.x += -0.001 if dx > 0 else 0.001
                self.vx = -self.vx * BOUNCE
            if hit_y:
                self.rect.y += -0.001 if dy > 0 else 0.001
                self.vy = -self.vy * BOUNCE
            remaining *= 1 - time
            if remaining <= 1e-6:
                return


class MainMenuAnimation:
    def __init__(self, tfr: TypstFormulaRenderer, spawns_per_minute=SPAWNS_PER_MINUTE):
        self.tfr = tfr
        self.spawn_interval = 60 / spawns_per_minute if spawns_per_minute > 0 else inf
        self.until_spawn = 0.0 if spawns_per_minute > 0 else inf
        self.formulas: dict[str, Formula] = {}
        self.waiting: list[Formula] = []
        self.particles: list[MenuFormula] = []

    def _queue_formula(self):
        group = randrange(3)
        if group == 0:
            source = choice(GREEK)
        elif group == 1:
            source = str(randrange(100))
        else:
            source = choice(SYMBOLS)
        if source not in self.formulas:
            self.formulas[source] = Formula(self.tfr, source, fill="#ffffff", margin_pt=0.5)
        self.waiting.append(self.formulas[source])

    def _spawn(self, formula, width, height):
        size = uniform(25, 45)
        rect = formula.draw_bounds(0, 0, size * 2.2, size)
        if rect is None:
            return
        edge = randrange(3)
        if edge == 0:
            rect.x = uniform(0, max(0, width - rect.width))
            rect.y = -rect.height - 16
            vx = choice((-1, 1)) * uniform(95, 220)
            vy = uniform(75, 160)
        else:
            rect.x = -rect.width - 16 if edge == 1 else width + 16
            rect.y = uniform(height * 0.08, height * 0.44)
            vx = uniform(175, 300) * (1 if edge == 1 else -1)
            vy = uniform(-55, 95)
        self.particles.append(MenuFormula(formula, rect, vx, vy, choice(TINTS)))

    def update(self, width, height, obstacles, dt):
        if width <= 0 or height <= FLOOR_OFFSET:
            return
        dt = min(dt, 0.05)
        self.until_spawn -= dt
        while self.until_spawn <= 0:
            self._queue_formula()
            self.until_spawn += self.spawn_interval

        pending = []
        for formula in self.waiting:
            formula.update()
            if formula.texture is not None:
                self._spawn(formula, width, height)
            elif formula.future is not None:
                pending.append(formula)
        self.waiting = pending

        floor = rl.Rectangle(0, height - FLOOR_OFFSET, width, FLOOR_OFFSET)
        solids = [*obstacles, floor]
        screen = rl.Rectangle(0, 0, width, height)
        active = []
        for particle in self.particles:
            particle.advance(dt, solids)
            on_screen = rl.check_collision_recs(particle.rect, screen)
            particle.entered |= on_screen
            if on_screen or (not particle.entered and particle.age < 2):
                active.append(particle)
        self.particles = active

    def draw(self):
        for particle in self.particles:
            rect = particle.rect
            particle.formula.draw(rect.x, rect.y, rect.width, rect.height, tint=particle.tint)

    def unload(self):
        for formula in self.formulas.values():
            formula.unload()
        self.formulas.clear()
        self.waiting.clear()
        self.particles.clear()
