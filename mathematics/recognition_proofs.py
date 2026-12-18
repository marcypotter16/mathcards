"""Short mathematical certificates for the representation changes offered in play.

Expressions are Typst math. A step may rewrite a factor of the surrounding ring.
"""

from dataclasses import dataclass
from itertools import product

from mathematics.notation import binary_label, quotient_label
from mathematics.products import CornerRing, ProductQuotient, ProductRing
from mathematics.ring import QQ, ZZ, LocalizationElement, RingQuot, ZZn, is_zero_ideal
from mathematics.tensors import TensorRing, scalar_data


@dataclass(frozen=True)
class ProofStep:
    statement: str
    reason: str


@dataclass(frozen=True)
class RecognitionProof:
    element_map: str
    steps: tuple[ProofStep, ...]


def iso(left, right, reason):
    return ProofStep(f"{left} tilde.eq {right}", reason)


def single_step(source, target, reason, element_map):
    return RecognitionProof(element_map, (iso(source.typst_str, target.typst_str, reason),))


def zero_ideal_step(ideal):
    base = ideal.ring
    model = base.integer_model if type(base) is RingQuot else base
    modulus = model.n if isinstance(model, ZZn) else getattr(model, "modulus", None)
    if modulus and type(ideal.generator) is int:
        reason = f"{ideal.generator} is zero modulo {modulus}, so the ideal adds no relation."
    else:
        reason = "The generator is already zero in the base ring, so the quotient preserves every element."
    return iso(quotient_label(base, ideal.typst_str), base.typst_str, reason)


def zero_factor_step(left, right, *, drop_left):
    return iso(binary_label(left, "times", right), (right if drop_left else left).typst_str,
               "Project away the zero factor. Its only coordinate is zero.")


def product_quotient_proof(source: ProductQuotient):
    ideals = (source.left_ideal, source.right_ideal)
    quotients = [quotient_label(ideal.ring, ideal.typst_str) for ideal in ideals]
    steps = [iso(source.typst_str, " times ".join(quotients),
                 "A quotient by a product of ideals reduces each coordinate separately.")]
    images = []
    for name, ideal, quotient, factor in zip(("a", "b"), ideals, quotients, (source.left, source.right)):
        if is_zero_ideal(ideal):
            steps.append(zero_ideal_step(ideal))
            images.append(name)
        elif factor.zero == factor.one:
            reason = (f"{ideal.generator} is a nonzero rational, so its ideal contains 1."
                      if isinstance(ideal.ring, QQ) else f"{ideal.generator} is a unit in {ideal.ring}. Its ideal contains 1.")
            steps.append(iso(quotient, "0", reason))
            images.append("0")
        else:
            images.append(f"[{name}]")
    return RecognitionProof(f"[(a,b)] |-> ({', '.join(images)})", tuple(steps))


def product_localization_proof(source, target):
    return single_step(source, target, "Localize each factor at its corresponding coordinate.",
                       "frac((a,b),(s,t)) |-> (frac(a,s), frac(b,t))")


def _unit_reductions(ring, cells, steps, *, zero_explained=False):
    """Follow the original presentation, consuming scalar tensor cells in factor order."""
    if isinstance(ring, TensorRing):
        steps.extend(tensor_model_proof(ring).steps)
        ring = ring.model
    if isinstance(ring, LocalizationElement) and ring.factor_localizations is not None:
        split = ProductRing(*ring.factor_localizations)
        steps.extend(product_localization_proof(ring, split).steps)
        ring = split
    if isinstance(ring, ProductRing):
        if isinstance(ring, ProductQuotient):
            steps.extend(product_quotient_proof(ring).steps)
        left = _unit_reductions(ring.left, cells, steps, zero_explained=isinstance(ring, ProductQuotient))
        right = _unit_reductions(ring.right, cells, steps, zero_explained=isinstance(ring, ProductQuotient))
        if left.zero == left.one or right.zero == right.one:
            steps.append(zero_factor_step(left, right, drop_left=left.zero == left.one))
            return right if left.zero == left.one else left
        return ProductRing(left, right)

    model = next(cells)
    if model.typst_str != ring.typst_str:
        if type(ring) is RingQuot:
            if zero_explained and ring.zero == ring.one:
                return model
            if is_zero_ideal(ring.ideal):
                steps.append(zero_ideal_step(ring.ideal))
                if ring.ring.typst_str == model.typst_str:
                    return model
                ring = ring.ring
            reason = "Combine the integer relations and cancel factors already invertible in the base."
        elif isinstance(ring, CornerRing):
            reason = "Reduce the idempotent summand modulo the additive order of its identity."
        else:
            reason = "Evaluate the fractions in the scalar ring where their denominators are units."
        steps.append(iso(ring.typst_str, model.typst_str, reason))
    return model


def _operand_pattern(ring, variables):
    if isinstance(ring, ProductRing):
        pair = f"({_operand_pattern(ring.left, variables)}, {_operand_pattern(ring.right, variables)})"
        return f"[{pair}]" if isinstance(ring, ProductQuotient) else pair
    return next(variables)


def _coordinates(ring, parts, variable):
    names = [variable] if len(parts) == 1 else [f"{variable}_{i+1}" for i in range(len(parts))]
    # A nested tensor or localized product has coordinates in its component model.
    # Its arbitrary element can be named without claiming it is a pure tensor.
    def explicit(r):
        if isinstance(r, ProductRing):
            return explicit(r.left) and explicit(r.right)
        return not isinstance(r, TensorRing) and not (isinstance(r, LocalizationElement) and r.factor_localizations)

    pattern = _operand_pattern(ring, iter(names)) if explicit(ring) else variable
    return pattern, names


def _component_steps(ring):
    if isinstance(ring, TensorRing):
        yield from tensor_model_proof(ring).steps
    elif isinstance(ring, ProductRing):
        if isinstance(ring, ProductQuotient):
            yield from product_quotient_proof(ring).steps
        yield from _component_steps(ring.left)
        yield from _component_steps(ring.right)
    elif isinstance(ring, LocalizationElement) and ring.factor_localizations is not None:
        split = ProductRing(*ring.factor_localizations)
        yield from product_localization_proof(ring, split).steps
        yield from _component_steps(split)


def tensor_model_proof(source: TensorRing):
    left, xs = _coordinates(source.left, source.left_parts, "k" if isinstance(source.left, ZZ) else "a")
    right, ys = _coordinates(source.right, source.right_parts, "k" if isinstance(source.right, ZZ) and left != "k" else "b")
    values = []
    for cell, (x, y) in zip(source.cells, product(xs, ys)):
        if cell.zero != cell.one:
            value = f"{x} {y}"
            values.append(f"[{value}]_({cell.n})" if isinstance(cell, ZZn) else value)
    image = values[-1]
    for value in reversed(values[:-1]):
        image = f"({value}, {image})"
    mapping = f"{left} times.circle {right} |-> {image}"
    steps = []
    if isinstance(source.left, ZZ) or isinstance(source.right, ZZ):
        operand = source.right if isinstance(source.left, ZZ) else source.left
        steps.append(iso(source.typst_str, operand.typst_str,
                         "The integers are the tensor unit. The integer acts by scalar multiplication."))
        reduced = _unit_reductions(operand, iter(source.cells), steps)
        if reduced.typst_str != source.model.typst_str:
            steps.append(iso(reduced.typst_str, source.model.typst_str, "Regroup the surviving coordinates in order."))
    else:
        steps.extend(_component_steps(source.left))
        steps.extend(_component_steps(source.right))
        pairs = list(product(source.left_parts, source.right_parts))
        if len(pairs) > 1:
            steps.append(ProofStep("A times.circle_ZZ B tilde.eq product_(i,j) (A_i times.circle_ZZ B_j)",
                                   "Distribute over the product coordinates. Each output uses one coordinate from each input."))
        for (a, b), cell in zip(pairs, source.cells):
            n, s = scalar_data(a)
            m, t = scalar_data(b)
            if (n or m) and not (s and t):
                reason = "Rationalization kills this torsion factor because its annihilator becomes invertible."
            elif n or m:
                reason = f"Both integer relations hold. Take gcd({n}, {m}) and remove factors inverted in either ring."
            else:
                reason = "Both sets of denominators become invertible in the tensor product."
            step = iso(binary_label(a, "times.circle_ZZ", b), cell.typst_str, reason)
            if step not in steps:
                steps.append(step)
        if len(pairs) > 1 and len(values) < len(pairs):
            steps.append(ProofStep("R times 0 tilde.eq R", "Drop each zero coordinate and keep the surviving factors in order."))
    return RecognitionProof(mapping, tuple(steps))
