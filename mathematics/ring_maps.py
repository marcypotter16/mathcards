"""Validated unital ring maps described by generator images."""

from dataclasses import dataclass
from typing import Any

from mathematics.base import CommUnitRing, Morphism
from mathematics.poly import Polynomial
from mathematics.products import ProductQuotient, ProductRing, element_typst
from mathematics.tensors import TensorRing
from mathematics.ring import QQ, ZZ, Frac, FractionField, LocalizationElement, PolyRing, PolyRingQuot, RingQuot, ZZn


def generators(ring: CommUnitRing) -> list[Any]:
    if isinstance(ring, PolyRing):
        return [ring.one, Polynomial({1: ring.coefficient_ring.one}, ring.coefficient_ring)]
    if isinstance(ring, (ZZ, ZZn, QQ, LocalizationElement, RingQuot, ProductRing)):
        return [ring.one]
    raise ValueError(f"Generator maps for {ring} are not supported yet")


def integer_image(value: int, target: CommUnitRing):
    if isinstance(target, PolyRing):
        return Polynomial({0: integer_image(value, target.coefficient_ring)}, target.coefficient_ring)
    if isinstance(target, QQ):
        return Frac(value, 1)
    result, power = target.zero, target.one
    count = abs(value)
    while count:
        if count & 1:
            result = target.add(result, power)
        power = target.add(power, power)
        count >>= 1
    return target.neg(result) if value < 0 else result


def valid_element(value, ring: CommUnitRing) -> bool:
    if isinstance(ring, TensorRing):
        return valid_element(value, ring.model)
    if isinstance(ring, ProductRing):
        return (isinstance(value, tuple) and len(value) == 2
                and valid_element(value[0], ring.left) and valid_element(value[1], ring.right))
    if isinstance(ring, PolyRing):
        return (isinstance(value, Polynomial) and value.ring == ring.coefficient_ring
                and all(valid_element(c, ring.coefficient_ring) for c in value.coefficients.values()))
    if isinstance(ring, QQ) or (isinstance(ring, FractionField) and isinstance(ring.ring, ZZ)):
        return isinstance(value, Frac) and value.parent == ZZ() and value.denom != 0
    if isinstance(ring, ZZn):
        return type(value) is int and 0 <= value < ring.n
    if isinstance(ring, RingQuot):
        return ring.validate_element(value)
    if isinstance(ring, LocalizationElement):
        return (ring.validate_element(value)
                and valid_element(value.num, ring.ring) and valid_element(value.denom, ring.ring))
    if isinstance(ring, ZZ):
        return type(value) is int
    if (elements := getattr(ring, "elements", None)) is not None:
        return value in elements
    return ring.validate_element(value) is True


def inverse(value, target: CommUnitRing) -> Any:
    if isinstance(target, LocalizationElement):
        result = target.mult_inv(value)
    elif isinstance(target, PolyRing):
        if value.deg != 0:
            raise ValueError(f"{value} must be a constant unit in {target}")
        return Polynomial({0: inverse(value.coefficients[0], target.coefficient_ring)}, target.coefficient_ring)
    else:
        result = target.mult_inv(value)
    if result is None:
        raise ValueError(f"{value} must be invertible in {target}")
    return result


def equal(left, right) -> bool:
    if isinstance(left, Frac) and isinstance(right, Frac):
        if left.localization is not None or right.localization is not None:
            return left == right
        return left.ring.multiply(left.num, right.denom) == left.ring.multiply(right.num, left.denom)
    return left == right


def scalar_map(source: CommUnitRing, target: CommUnitRing) -> Morphism:
    if source == target:
        return Morphism(source, target, lambda value: value)
    if isinstance(source, TensorRing):
        return Morphism(source, target, scalar_map(source.model, target))
    if isinstance(target, TensorRing):
        return Morphism(source, target, scalar_map(source, target.model))
    if isinstance(target, ProductQuotient) and source == target.ring:
        return Morphism(source, target, target.reduce_mod)
    if isinstance(target, ProductRing):
        left, right = scalar_map(source, target.left), scalar_map(source, target.right)
        return Morphism(source, target, lambda value: (left(value), right(value)))
    if isinstance(source, ProductRing):
        if target == source.left:
            return Morphism(source, target, lambda value: value[0])
        if target == source.right:
            return Morphism(source, target, lambda value: value[1])
        raise ValueError("A map out of a product needs explicit factor images")
    if isinstance(target, LocalizationElement) and source == target.ring:
        return Morphism(source, target, target.element)
    if isinstance(source, RingQuot) and not isinstance(source, PolyRingQuot):
        model_map = scalar_map(source.integer_model, target)
        return Morphism(source, target, model_map)
    if isinstance(target, PolyRing) and source == target.coefficient_ring:
        return Morphism(source, target, lambda value: Polynomial({0: value}, target.coefficient_ring))
    if isinstance(source, (ZZ, ZZn)):
        if isinstance(source, ZZn) and integer_image(source.n, target) != target.zero:
            raise ValueError(f"The relation {source.n} = 0 does not hold in {target}")
        return Morphism(source, target, lambda value: integer_image(value, target))
    if isinstance(source, QQ):
        if isinstance(target, QQ):
            return Morphism(source, target, lambda value: value)
        if isinstance(target, PolyRing) and isinstance(target.coefficient_ring, QQ):
            return Morphism(source, target, lambda value: Polynomial({0: value}, QQ()))
        raise ValueError(f"All nonzero integers must be invertible in {target}")
    if isinstance(source, LocalizationElement):
        base = scalar_map(source.ring, target)
        inverse(base(source.inverted_el), target)
        return Morphism(source, target, lambda value: target.multiply(
            base(value.num), inverse(base(value.denom), target)))
    raise ValueError(f"Coefficient maps from {source} are not supported yet")


@dataclass(frozen=True)
class RingMap:
    source: CommUnitRing
    target: CommUnitRing
    images: tuple[Any, ...]

    def build(self) -> Morphism:
        if len(self.images) != len(generators(self.source)):
            raise ValueError("Assign an image to every generator")
        if not isinstance(self.target, (ZZ, ZZn, QQ, PolyRing, RingQuot, LocalizationElement, ProductRing)) or isinstance(self.target, PolyRingQuot):
            raise ValueError("Choose a supported target ring")
        for value in self.images:
            if not valid_element(value, self.target):
                raise ValueError(f"{value} is not an element of {self.target}")
        if not equal(self.images[0], self.target.one):
            raise ValueError("A unital ring morphism must send 1 to 1")
        if isinstance(self.source, PolyRing):
            source = self.source
            coefficients = scalar_map(source.coefficient_ring, self.target)
            image_x = self.images[1]

            def evaluate(value: Polynomial):
                result = self.target.zero
                for degree in range(value.deg, -1, -1):
                    result = self.target.add(self.target.multiply(result, image_x),
                                            coefficients(value.coefficients.get(degree, source.coefficient_ring.zero)))
                return result

            if isinstance(self.source, PolyRingQuot) and not equal(evaluate(self.source.ideal.generator), self.target.zero):
                raise ValueError("The chosen image does not satisfy the quotient relation")
            return Morphism[Any, Any](self.source, self.target, evaluate)
        return scalar_map(self.source, self.target)

    @property
    def typst_str(self) -> str:
        rows = [f"{self.source.typst_str}, ->, {self.target.typst_str}"]
        rows.extend(f"{element_typst(g)}, |->, {element_typst(v)}"
                    for g, v in zip(generators(self.source), self.images))
        return "mat(delim: #none, " + "; ".join(rows) + ")"


def suggested_map(source: CommUnitRing, target: CommUnitRing) -> RingMap:
    images = [target.one]
    if isinstance(source, PolyRing):
        images.append(target.zero)
    result = RingMap(source, target, tuple(images))
    result.build()
    return result


def ring_choices(source: CommUnitRing) -> list[CommUnitRing]:
    """Finite menu also used to enumerate the bot's legal spell actions."""
    rings: list[CommUnitRing] = [ZZ(), QQ(), *(ZZn(n) for n in (2, 3, 5, 6, 7, 12))]
    return [ring for ring in rings if ring != source]


@dataclass(frozen=True)
class ProductConstruction:
    source: CommUnitRing
    target: ProductRing

    def build(self) -> Morphism:
        try:
            return scalar_map(self.source, self.target)
        except ValueError:
            return Morphism(self.source, self.target, lambda value: (value, self.target.right.zero))

    @property
    def typst_str(self) -> str:
        origin = element_typst(self.source.one)
        image = element_typst(self.build()(self.source.one))
        return (f"mat(delim: #none, {self.source.typst_str}, ->, {self.target.typst_str}; "
                f"{origin}, |->, {image})")
