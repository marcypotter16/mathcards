from collections.abc import Callable
from typing import cast

from mathematics.base import CommUnitRing, Morphism
from mathematics.poly import Polynomial
from mathematics.products import ProductRing
from mathematics.ring_maps import scalar_map
from mathematics.tensors import TensorRing
from mathematics.ring import (
    QQ,
    ZZ,
    Frac,
    FractionField,
    LocalizationElement,
    LocalizationPrimeIdeal,
    PolyRing,
    RingQuot,
    ZZn,
)


class Conversion:
    _registry = []

    @classmethod
    def register(cls, 
                 condition: Callable[[CommUnitRing, CommUnitRing], bool], 
                 build_morphism: Callable[[CommUnitRing, CommUnitRing], Morphism]):
        cls._registry.append((condition, build_morphism))

    @classmethod
    def try_get(cls, 
                source: CommUnitRing, 
                target: CommUnitRing) -> Morphism | None:
        if isinstance(target, TensorRing):
            try:
                return scalar_map(source, target)
            except ValueError:
                return None
        if isinstance(target, ProductRing):
            try:
                return scalar_map(source, target)
            except ValueError:
                if source == target.left:
                    return Morphism(source, target, lambda value: (value, target.right.zero))
                if source == target.right:
                    return Morphism(source, target, lambda value: (target.left.zero, value))
                return None
        for condition, build_morphism in cls._registry:
            if condition(source, target):
                return build_morphism(source, target)
        # Follow the target's construction, composing only registered maps.
        if isinstance(target, (LocalizationElement, LocalizationPrimeIdeal, RingQuot)):
            intermediate = target.ring
        elif isinstance(target, PolyRing):
            intermediate = target.coefficient_ring
        else:
            return None
        first = cls.try_get(source, intermediate)
        if first is None:
            return None
        for condition, build_morphism in cls._registry:
            if condition(intermediate, target):
                second = build_morphism(intermediate, target)
                return Morphism(first.source, second.target, lambda value: second(first(value)))
        return None


Conversion.register(
    condition=lambda source, target: isinstance(target, RingQuot) and source == target.ring,
    build_morphism=lambda source, target: Morphism(source, target, cast(RingQuot, target).reduce_mod),
)


def _qq_to_integer_localization(value, target: CommUnitRing):
    """Convert a rational element when its denominator is inverted in target."""
    if not isinstance(target, LocalizationElement):
        raise TypeError("Expected an element localization")
    if not isinstance(value, Frac):
        raise TypeError(f"Expected a rational fraction, got {type(value).__name__}")
    if not target.validate_element(value):
        raise ValueError(f"{value} is not an element of {target}")
    return target.element(value.num, value.denom)


Conversion.register(
    condition=lambda source, target: isinstance(source, ZZ) and isinstance(target, ZZn),
    build_morphism=lambda source, target: Morphism(
        source,
        target,
        lambda value: value % target.n, # type: ignore
    ),
)

# This is a partial element conversion, not a ring homomorphism QQ -> Z[1/s].
# Only fractions whose denominators are invertible in the localization map.
Conversion.register(
    condition=lambda source, target: (
        isinstance(source, QQ)
        and isinstance(target, LocalizationElement)
        and isinstance(target.ring, ZZ)
    ),
    build_morphism=lambda source, target: Morphism(
        source,
        target,
        lambda value: _qq_to_integer_localization(value, target),
    ),
)

Conversion.register(
    condition=lambda source, target: isinstance(target, PolyRing) and source == target.coefficient_ring,
    build_morphism=lambda source, target: Morphism(
        source,
        target,
        lambda value: Polynomial({0: value}, source),
    )
)

Conversion.register(
    condition=lambda source, target: isinstance(target, 
                                                (LocalizationElement, 
                                                 LocalizationPrimeIdeal, 
                                                 FractionField)) 
                                                 and source == target.ring,
    build_morphism=lambda source, target: Morphism(
        source,
        target,
        lambda value: (target.element(value) if isinstance(target, LocalizationElement)
                       else Frac(value, source.one, source)),
    )
)

Conversion.register(
    condition=lambda source, target: isinstance(source, ZZ) and isinstance(target, QQ),
    build_morphism=lambda source, target: Morphism(
        source,
        target,
        lambda value: Frac(value, 1)
    )
)

if __name__ == "__main__":
    z = ZZ()
    zn = ZZn(5)
    mor = Conversion.try_get(z, zn)
    assert mor is not None
    print(mor(123))
    zx = PolyRing(z)
    embed = Conversion.try_get(z, zx)
    assert embed is not None
    print(embed(13))
    zxy = PolyRing(zx)
    embed2 = Conversion.try_get(zx, zxy)
    assert embed2 is not None
    print(embed2(Polynomial({1: 1}, zx))) # type: ignore

    x = Polynomial({1: 1}, z)
    one = Polynomial({0: 1}, z)
    localization = LocalizationElement(zx, x)
    localization_map = Conversion.try_get(zx, localization)
    assert localization_map is not None
    embedded_one = localization_map(one)
    embedded_x = localization_map(x)
    print(embedded_one)
    assert embedded_one == localization.element(one)
    assert embedded_x == localization.element(x)
    assert localization.validate_element(embedded_one)
    assert localization.validate_element(embedded_x)

    fraction_field = FractionField(zx)
    fraction_field_map = Conversion.try_get(zx, fraction_field)
    assert fraction_field_map is not None
    assert fraction_field_map(x) == Frac(x, zx.one, zx)

    composed = Conversion.try_get(ZZ(), localization)
    assert composed is not None
    assert composed(2) == localization.element(Polynomial({0: 2}, z))
