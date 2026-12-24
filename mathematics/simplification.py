"""Recognize equivalent ring representations and construct maps in both directions."""

from collections.abc import Callable
from dataclasses import dataclass
from math import gcd, lcm, prod
from typing import Any, cast

from sympy import factorint

from mathematics.base import CommUnitRing, Morphism
from mathematics.products import CornerRing, ProductQuotient, ProductRing
from mathematics.recognition_proofs import (
    RecognitionProof,
    iso,
    product_localization_proof,
    product_quotient_proof,
    single_step,
    tensor_model_proof,
    zero_factor_step,
    zero_ideal_step,
)
from mathematics.ring import (
    QQ,
    ZZ,
    Frac,
    FractionField,
    IntegerIdeal,
    LocalizationElement,
    RingQuot,
    ZZn,
    is_zero_ideal,
)
from mathematics.ring_maps import integer_image, scalar_map
from mathematics.tensors import TensorRing


def radical(n):
    return prod(factorint(abs(n)).keys())


@dataclass(frozen=True)
class IsomorphismChoice:
    """Data for a player action or recorded representation change."""

    source: CommUnitRing
    target: CommUnitRing
    rule: str

    def resolve(self) -> RecognizedIsomorphism:
        for option in RingIsomorphismRegistry.recognize(self.source):
            if option.choice == self:
                return option
        raise ValueError("This representation change is not a recognized isomorphism")

    def build(self) -> Morphism:
        return self.resolve().forward

    @property
    def typst_str(self) -> str:
        return f"{self.source.typst_str} tilde.eq {self.target.typst_str}"


@dataclass(frozen=True)
class RecognizedIsomorphism:
    choice: IsomorphismChoice
    forward: Morphism
    backward: Morphism
    proof: RecognitionProof


class RingIsomorphismRegistry:
    _registry: dict[str, Callable[[CommUnitRing], RecognizedIsomorphism | None]] = {}

    @classmethod
    def register(cls, key: str):
        def register_rule(rule):
            if key in cls._registry:
                raise ValueError(f"Duplicate isomorphism rule {key}")
            cls._registry[key] = rule
            return rule
        return register_rule

    @classmethod
    def recognize(cls, ring: CommUnitRing) -> tuple[RecognizedIsomorphism, ...]:
        """Return distinct representations without following their targets."""
        return tuple(result for rule in cls._registry.values()
                     if (result := rule(ring)) is not None and result.choice.target != ring)

    @classmethod
    def simplify(cls, ring: CommUnitRing) -> CommUnitRing:
        """Explicitly request the first model for callers that only need a ring."""
        return next((option.choice.target for option in cls.recognize(ring)), ring)


@RingIsomorphismRegistry.register("zero-ideal-quotient")
def zero_ideal_quotient(source):
    if type(source) is not RingQuot or source.integer_model == source.ring or not is_zero_ideal(source.ideal):
        return None
    target = source.ring
    return explicit_isomorphism(source, target, "zero-ideal-quotient",
                                scalar_map(source.integer_model, target), source.reduce_mod,
                                RecognitionProof("[a] |-> a", (zero_ideal_step(source.ideal),)))


@RingIsomorphismRegistry.register("integer-quotient")
def integer_quotient(source):
    if type(source) is not RingQuot or not hasattr(source, "integer_model"):
        return None
    target = source.integer_model
    if isinstance(source.ring, ZZ) and isinstance(target, ZZn) and source.ideal.generators == {target.n}:
        # A positive single-generator integer quotient already displays this modulus.
        return None
    explanation = "Take the gcd of the integer relations to obtain the modulus of the quotient."
    if isinstance(source.ring, LocalizationElement):
        explanation = "Combine the integer relations, then remove prime factors already invertible in the base ring."
    proof = single_step(source, target, explanation, f"[a] |-> [a]_({target.n})" if isinstance(target, ZZn) else "[a] |-> a")
    if is_zero_ideal(source.ideal):
        steps = (zero_ideal_step(source.ideal),)
        if source.ring == target:
            proof = RecognitionProof("[a] |-> a", steps)
        else:
            proof = RecognitionProof(proof.element_map, steps + (iso(source.ring.typst_str, target.typst_str, explanation),))
    return RecognizedIsomorphism(
        IsomorphismChoice(source, target, "integer-quotient"),
        Morphism(source, target, source.reduce_mod),
        Morphism(target, source, source.reduce_mod),
        proof,
    )


@RingIsomorphismRegistry.register("cyclic-localization")
def cyclic_localization(source):
    if not isinstance(source, LocalizationElement) or source.modulus is None or source.modulus <= 1:
        return None
    target = ZZn(source.modulus)
    return RecognizedIsomorphism(
        IsomorphismChoice(source, target, "cyclic-localization"),
        scalar_map(source, target),
        scalar_map(target, source),
        single_step(source, target, f"Remove the prime factors shared with the inverted element. Evaluate fractions modulo {target.n}.",
                    f"frac(a,b) |-> [a b^(-1)]_({target.n})"),
    )


@RingIsomorphismRegistry.register("unit-localization")
def unit_localization(source):
    if not isinstance(source, LocalizationElement) or source.modulus == 1:
        return None
    target = source.ring
    if isinstance(target, ZZn):
        return None  # The cyclic rule already gives this model.
    try:
        unit_inverse = target.mult_inv(source.inverted_el)
    except (AttributeError, NotImplementedError):
        return None
    if unit_inverse is None:
        return None
    return RecognizedIsomorphism(
        IsomorphismChoice(source, target, "unit-localization"),
        Morphism(source, target, lambda value: target.multiply(value.num, target.mult_inv(value.denom))),
        Morphism(target, source, source.element),
        single_step(source, target, "The inverted element is already a unit. Evaluate each fraction in the base ring.",
                    "frac(a,b) |-> a b^(-1)"),
    )


@RingIsomorphismRegistry.register("combined-localization")
def combined_localization(source):
    if (not isinstance(source, LocalizationElement)
            or not isinstance(source.ring, LocalizationElement)
            or source.integer_data is None or source.modulus is not None):
        return None
    _, inverted = source.integer_data
    target = LocalizationElement(ZZ(), abs(inverted))
    return RecognizedIsomorphism(
        IsomorphismChoice(source, target, "combined-localization"),
        scalar_map(source, target),
        scalar_map(target, source),
        single_step(source, target, "Inverting the product makes both factors invertible. Flatten the nested fraction.",
                    "frac(a slash b, c slash d) |-> frac(a d,b c)"),
    )


@RingIsomorphismRegistry.register("power-localization")
def power_localization(source):
    if not isinstance(source, LocalizationElement) or not isinstance(source.ring, ZZ):
        return None
    inverted = abs(source.inverted_el)
    if inverted <= 1:
        return None
    root = radical(inverted)
    if root == inverted:
        return None
    target = LocalizationElement(source.ring, root)
    return RecognizedIsomorphism(
        IsomorphismChoice(source, target, "power-localization"),
        scalar_map(source, target),
        scalar_map(target, source),
        single_step(source, target, f"{inverted} and {root} have the same prime factors, so they permit the same denominators.",
                    "frac(a,b) |-> frac(a,b)"),
    )


@RingIsomorphismRegistry.register("rational-fraction-field")
def rational_fraction_field(source):
    if not isinstance(source, FractionField) or not isinstance(source.ring, ZZ):
        return None
    target = QQ()
    return RecognizedIsomorphism(
        IsomorphismChoice(source, target, "rational-fraction-field"),
        Morphism(source, target, lambda value: value),
        Morphism(target, source, lambda value: Frac(value.num, value.denom)),
        single_step(source, target, "Fractions over the integers are rational numbers.", "frac(a,b) |-> a slash b"),
    )


def explicit_isomorphism(source, target, key, forward, backward, proof):
    return RecognizedIsomorphism(
        IsomorphismChoice(source, target, key),
        Morphism(source, target, forward),
        Morphism(target, source, backward),
        proof,
    )


def coprime_factors(modulus):
    powers = sorted(int(p ** exponent) for p, exponent in factorint(modulus).items())
    return (powers[0], modulus // powers[0]) if len(powers) >= 2 else None


def crt_maps(n, m):
    modulus = n * m
    right_weight = n * pow(n, -1, m)
    left_weight = (1 - right_weight) % modulus

    def combine(pair):
        a, b = pair
        return (a * left_weight + b * right_weight) % modulus

    def split(value):
        return value % n, value % m

    return combine, split, left_weight, right_weight


@RingIsomorphismRegistry.register("product-crt")
def product_crt(source):
    if type(source) is not ProductRing:
        return None
    left = source.left.integer_model if type(source.left) is RingQuot else source.left
    right = source.right.integer_model if type(source.right) is RingQuot else source.right
    if not isinstance(left, ZZn) or not isinstance(right, ZZn):
        return None
    n, m = left.n, right.n
    if min(n, m) <= 1 or gcd(n, m) != 1:
        return None

    modulus = lcm(n, m)
    combine, split, left_weight, right_weight = crt_maps(n, m)
    target = ZZn(modulus)
    return explicit_isomorphism(
        source, target, "product-crt", combine, split,
        single_step(source, target, f"The moduli {n} and {m} are coprime. These coefficients select the two coordinates.",
                    f"(a,b) |-> [{left_weight} a + {right_weight} b]_({modulus})"),
    )


@RingIsomorphismRegistry.register("crt-residues")
def crt_residues(source):
    model = source.integer_model if type(source) is RingQuot else source
    if not isinstance(model, ZZn):
        return None
    factors = coprime_factors(model.n)
    if factors is None:
        return None
    n, m = factors
    target = ProductRing(ZZn(n), ZZn(m))
    combine, split, _, _ = crt_maps(n, m)
    return explicit_isomorphism(source, target, "crt-residues", split, combine,
                                single_step(source, target, f"Coprimality of {n} and {m} makes the pair of residues determine a unique class modulo {model.n}.",
                                            f"[x]_({model.n}) |-> (x mod {n}, x mod {m})"))


@RingIsomorphismRegistry.register("product-symmetry")
def product_symmetry(source):
    if type(source) is not ProductRing or source.left == source.right:
        return None

    def swap(value):
        return value[1], value[0]

    target = ProductRing(source.right, source.left)
    return explicit_isomorphism(source, target, "product-symmetry", swap, swap,
                                single_step(source, target, "Swap the two coordinates.", "(a,b) |-> (b,a)"))


@RingIsomorphismRegistry.register("product-zero-ideal")
def product_zero_ideal(source):
    if type(source) is not ProductRing:
        return None
    inputs, factors, steps = [], [], []
    for name, factor in zip(("a", "b"), (source.left, source.right)):
        if type(factor) is RingQuot and is_zero_ideal(factor.ideal):
            factors.append(factor.ring)
            inputs.append(f"[{name}]")
            steps.append(zero_ideal_step(factor.ideal))
        else:
            factors.append(factor)
            inputs.append(name)
    if not steps:
        return None
    target = ProductRing(*factors)
    left, right = scalar_map(source.left, target.left), scalar_map(source.right, target.right)
    back_left, back_right = scalar_map(target.left, source.left), scalar_map(target.right, source.right)
    proof = RecognitionProof(f"({', '.join(inputs)}) |-> (a, b)", tuple(steps))
    return explicit_isomorphism(source, target, "product-zero-ideal",
                                lambda v: (left(v[0]), right(v[1])),
                                lambda v: (back_left(v[0]), back_right(v[1])), proof)


@RingIsomorphismRegistry.register("product-associativity")
def product_associativity(source):
    if type(source) is not ProductRing or type(source.left) is not ProductRing:
        return None
    target = ProductRing(source.left.left, ProductRing(source.left.right, source.right))
    return explicit_isomorphism(
        source, target, "product-associativity",
        lambda v: (v[0][0], (v[0][1], v[1])),
        lambda v: ((v[0], v[1][0]), v[1][1]),
        single_step(source, target, "Regroup the coordinates while keeping their order.", "((a,b),c) |-> (a,(b,c))"),
    )


@RingIsomorphismRegistry.register("product-quotient")
def product_quotient(source):
    if not isinstance(source, ProductQuotient):
        return None
    return explicit_isomorphism(
        source, ProductRing(source.left, source.right), "product-quotient",
        lambda value: value, lambda value: value,
        product_quotient_proof(source),
    )


@RingIsomorphismRegistry.register("product-zero-factor")
def product_zero_factor(source):
    if type(source) is not ProductRing or source.zero == source.one:
        return None
    if source.left.zero == source.left.one:
        return explicit_isomorphism(
            source, source.right, "product-zero-factor",
            lambda v: v[1], lambda v: (source.left.zero, v),
            RecognitionProof("(0,b) |-> b", (zero_factor_step(source.left, source.right, drop_left=True),)),
        )
    if source.right.zero == source.right.one:
        return explicit_isomorphism(
            source, source.left, "product-zero-factor",
            lambda v: v[0], lambda v: (v, source.right.zero),
            RecognitionProof("(a,0) |-> a", (zero_factor_step(source.left, source.right, drop_left=False),)),
        )
    return None


@RingIsomorphismRegistry.register("product-localization")
def product_localization(source):
    if not isinstance(source, LocalizationElement) or source.factor_localizations is None:
        return None
    if source.zero == source.one:
        return None
    target = ProductRing(*source.factor_localizations)

    def join(value):
        left, right = value
        return source.element((left.num, right.num), (left.denom, right.denom))

    return explicit_isomorphism(
        source, target, "product-localization", source.split, join,
        product_localization_proof(source, target),
    )


@RingIsomorphismRegistry.register("idempotent-decomposition")
def idempotent_decomposition(source):
    if isinstance(source, ProductRing):
        return None
    model = source.integer_model if type(source) is RingQuot else source
    if isinstance(model, ZZn) and model.n > 1:
        factors = coprime_factors(model.n)
        if factors is None:
            return None
        m, n = factors
        e = n * pow(n, -1, m) % model.n
    elif source.is_finite() is True:
        candidates = sorted(getattr(source, "elements", ()), key=repr)
        e = next((value for value in candidates if value not in (source.zero, source.one)
                  and source.multiply(value, value) == value), None)
        if e is None:
            return None
    else:
        return None
    other = source.sub(source.one, e)
    left, right = CornerRing(source, e), CornerRing(source, other)
    target = ProductRing(left, right)
    return explicit_isomorphism(
        source, target, "idempotent-decomposition",
        lambda value: (left.project(value), right.project(value)),
        lambda value: source.add(*value),
        single_step(source, target, f"The idempotent {e} and its complement project onto the two factors.",
                    "x |-> (e x, (1-e)x)" if not isinstance(e, int) else f"x |-> ({e} x, {other} x)"),
    )

@RingIsomorphismRegistry.register("tensor-model")
def tensor_model(source):
    if not isinstance(source, TensorRing):
        return None
    return explicit_isomorphism(source, source.model, "tensor-model", lambda v: v, lambda v: v,
                                tensor_model_proof(source))


@RingIsomorphismRegistry.register("tensor-symmetry")
def tensor_symmetry(source):
    if not isinstance(source, TensorRing) or source.left == source.right:
        return None
    target = TensorRing(source.right, source.left)

    def swap(origin, destination, value):
        rows, cols = len(origin.left_parts), len(origin.right_parts)
        cells = origin.unpack_cells(value)
        return destination.pack_cells(cells[i * cols + j] for j in range(cols) for i in range(rows))

    return explicit_isomorphism(source, target, "tensor-symmetry",
                               lambda v: swap(source, target, v), lambda v: swap(target, source, v),
                               single_step(source, target, "Exchange the factors in each pure tensor.", "a times.circle b |-> b times.circle a"))


@RingIsomorphismRegistry.register("tensor-associativity")
def tensor_associativity(source):
    if not isinstance(source, TensorRing) or not isinstance(source.left, TensorRing):
        return None
    inner = source.left
    try:
        grouped = TensorRing(inner.right, source.right)
    except ValueError:
        return None
    target = TensorRing(inner.left, grouped)

    def live_pairs(tensor):
        width = len(tensor.right_parts)
        return [divmod(i, width) for i, cell in enumerate(tensor.cells) if cell.zero != cell.one]

    left_keys = [(i, j, k) for i, j in live_pairs(inner) for k in range(len(source.right_parts))]
    right_keys = [(i, j, k) for i in range(len(target.left_parts)) for j, k in live_pairs(grouped)]

    def regroup(origin, destination, origin_keys, destination_keys, value):
        indexed = dict(zip(origin_keys, origin.unpack_cells(value)))
        return destination.pack_cells(indexed.get(key, cell.zero)
                                      for key, cell in zip(destination_keys, destination.cells))

    return explicit_isomorphism(source, target, "tensor-associativity",
                               lambda v: regroup(source, target, left_keys, right_keys, v),
                               lambda v: regroup(target, source, right_keys, left_keys, v),
                               single_step(source, target, "Regroup pure tensors while keeping the factor order.",
                                           "(a times.circle b) times.circle c |-> a times.circle (b times.circle c)"))

@RingIsomorphismRegistry.register("tensor-quotient-base-change")
def tensor_quotient_base_change(source):
    if not isinstance(source, TensorRing) or not isinstance(source.model, ZZn):
        return None
    for generator_ring, base in ((source.left, source.right), (source.right, source.left)):
        if not isinstance(generator_ring, (ZZn, RingQuot)) or not isinstance(base, (ZZn, RingQuot, LocalizationElement)):
            continue
        model = generator_ring.integer_model if isinstance(generator_ring, RingQuot) else generator_ring
        if not isinstance(model, ZZn):
            continue
        try:
            target = RingQuot(base, IntegerIdeal({model.n}, cast(CommUnitRing[Any], base)))
        except ValueError:
            continue
        if target.integer_model == source.model:
            pure = "[n] times.circle a" if generator_ring is source.left else "a times.circle [n]"
            return explicit_isomorphism(source, target, "tensor-quotient-base-change",
                                       target.reduce_mod, source.model.reduce_mod,
                                       single_step(source, target, f"Impose the relation {model.n} = 0 in the other factor.",
                                                   f"{pure} |-> [n a]"))
    return None


@RingIsomorphismRegistry.register("tensor-localization-base-change")
def tensor_localization_base_change(source):
    if not isinstance(source, TensorRing):
        return None
    for localized, base in ((source.left, source.right), (source.right, source.left)):
        if not isinstance(localized, LocalizationElement) or not isinstance(localized.ring, ZZ):
            continue
        if not isinstance(base, (ZZn, RingQuot, LocalizationElement)):
            continue
        target = LocalizationElement(cast(CommUnitRing[Any], base), integer_image(localized.inverted_el, base))
        try:
            forward = scalar_map(source.model, target)
            backward = scalar_map(target, source.model)
        except ValueError:
            continue
        pure = "frac(n,s) times.circle a" if localized is source.left else "a times.circle frac(n,s)"
        return explicit_isomorphism(source, target, "tensor-localization-base-change", forward, backward,
                                    single_step(source, target, "Invert the same integer in the other factor.",
                                                f"{pure} |-> frac(n a,s)"))
    return None
