"""Exact tensor models for supported integer algebras and finite products."""

from dataclasses import dataclass
from itertools import product
from math import gcd

from mathematics.base import CommUnitRing, Morphism
from mathematics.notation import Binding, binary_label
from mathematics.products import CornerRing, ProductRing, ZeroRing
from mathematics.ring import (
    QQ,
    ZZ,
    LocalizationElement,
    RingQuot,
    ZZn,
    localized_modulus,
)


def scalar_data(ring):
    if isinstance(ring, RingQuot):
        return scalar_data(ring.integer_model)
    if isinstance(ring, CornerRing):
        data = scalar_data(ring.ring)
        if data and data[0] and isinstance(ring.one, int):
            return data[0] // gcd(data[0], ring.one), 1
    if isinstance(ring, ZZn):
        return ring.n, 1
    if isinstance(ring, ZZ):
        return 0, 1
    if isinstance(ring, QQ):
        return 0, 0  # Invert every nonzero integer.
    if isinstance(ring, LocalizationElement) and ring.integer_data is not None:
        return (ring.modulus, 1) if ring.modulus is not None else (0, abs(ring.integer_data[1]))
    raise ValueError(f"Tensor products with {ring} are not supported")


def scalar_tensor(left, right):
    n, s = scalar_data(left)
    m, t = scalar_data(right)
    modulus = gcd(n, m)
    if modulus:
        modulus = localized_modulus(modulus, s * t)
        return ZeroRing() if modulus == 1 else ZZn(modulus)
    inverted = s * t
    if not inverted:
        return QQ()
    return ZZ() if inverted == 1 else LocalizationElement(ZZ(), inverted)


def components(ring):
    if isinstance(ring, TensorRing):
        return ring.factors, ring.unpack
    if isinstance(ring, ProductRing):
        left, split_left = components(ring.left)
        right, split_right = components(ring.right)
        return left + right, lambda value: split_left(value[0]) + split_right(value[1])
    if isinstance(ring, LocalizationElement) and ring.factor_localizations is not None:
        left, split_left = components(ring.factor_localizations[0])
        right, split_right = components(ring.factor_localizations[1])
        def split(value):
            a, b = ring.split(value)
            return split_left(a) + split_right(b)
        return left + right, split
    return (ring,), lambda value: (value,)


def unpack_product(value, count):
    if count == 1:
        return (value,)
    return (value[0],) + unpack_product(value[1], count - 1)


class TensorRing(CommUnitRing):
    typst_binding = Binding.PRODUCT

    def __init__(self, left: CommUnitRing, right: CommUnitRing):
        self.left, self.right = left, right
        self.left_parts, self.split_left = components(left)
        self.right_parts, self.split_right = components(right)
        self.cells = tuple(scalar_tensor(a, b) for a, b in product(self.left_parts, self.right_parts))
        self.factors = tuple(ring for ring in self.cells if ring.zero != ring.one)
        if not self.factors:
            raise ValueError("This tensor product would be the zero ring")
        self.model = self.factors[-1]
        for factor in reversed(self.factors[:-1]):
            self.model = ProductRing(factor, self.model)
        self.zero, self.one = self.model.zero, self.model.one

    def unpack(self, value):
        return unpack_product(value, len(self.factors))

    def unpack_cells(self, value):
        values = iter(self.unpack(value))
        return tuple(ring.zero if ring.zero == ring.one else next(values) for ring in self.cells)

    def pack_cells(self, values):
        parts = [value for ring, value in zip(self.cells, values) if ring.zero != ring.one]
        value = parts.pop()
        for part in reversed(parts):
            value = (part, value)
        return value

    def pure(self, a, b):
        from mathematics.ring_maps import scalar_map
        values = []
        pairs = product(zip(self.left_parts, self.split_left(a)), zip(self.right_parts, self.split_right(b)))
        for ring, ((left, x), (right, y)) in zip(self.cells, pairs):
            if ring.zero == ring.one:
                values.append(ring.zero)
                continue
            def image(source, value):
                if isinstance(source, CornerRing):
                    modulus, _ = scalar_data(source)
                    return scalar_map(ZZn(modulus), ring)(value % modulus)
                return scalar_map(source, ring)(value)
            values.append(ring.multiply(image(left, x), image(right, y)))
        return self.pack_cells(values)

    def add(self, e1, e2):
        return self.model.add(e1, e2)

    def multiply(self, e1, e2):
        return self.model.multiply(e1, e2)

    def neg(self, e1):
        return self.model.neg(e1)

    def mult_inv(self, e1):
        return self.model.mult_inv(e1)

    def divides(self, e1, e2):
        return self.model.divides(e1, e2)

    def is_finite(self):
        return self.model.is_finite()

    def is_domain(self):
        return self.model.is_domain()

    def get_random_element(self):
        return self.model.get_random_element()

    @property
    def typst_str(self):
        return binary_label(self.left, "times.circle_ZZ", self.right)

    def __repr__(self):
        return f"({self.left}) tensor_ZZ ({self.right})"


@dataclass(frozen=True)
class TensorConstruction:
    source: CommUnitRing
    target: TensorRing

    def build(self):
        return Morphism(self.source, self.target, lambda value: self.target.pure(value, self.target.right.one))

    @property
    def typst_str(self):
        return f"{self.source.typst_str} arrow.r {self.target.typst_str}"
