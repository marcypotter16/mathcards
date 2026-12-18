"""Binary products of commutative rings and their componentwise quotients."""

from typing import Any

from mathematics.base import CommUnitRing, DirectProduct
from mathematics.notation import Binding, binary_label, quotient_label
from mathematics.ring import IntegerIdeal, RingQuot, ZZn, is_zero_ideal

type Pair = tuple[Any, Any]


def element_typst(value) -> str:
    if isinstance(value, tuple):
        return "lr((" + ", ".join(map(element_typst, value)) + "))"
    return getattr(value, "typst_str", str(value))


class ZeroRing(ZZn):
    """The trivial ring, permitted as a factor of a nonzero game ring."""

    typst_binding = Binding.ATOM
    def __init__(self):
        self.n = 1
        self.zero = self.one = 0
        self.elements = {0}

    def is_field(self) -> bool:
        return False

    @property
    def typst_str(self) -> str:
        return "0"

    def __repr__(self) -> str:
        return "0"


class ProductRing(CommUnitRing[Pair]):
    typst_binding = Binding.PRODUCT

    def __init__(self, left: CommUnitRing, right: CommUnitRing):
        self.left, self.right = left, right
        self.zero = (left.zero, right.zero)
        self.one = (left.one, right.one)

    def iter_elements(self):
        return DirectProduct((self.left, self.right)).elements

    def add(self, e1: Pair, e2: Pair) -> Pair:
        return self.left.add(e1[0], e2[0]), self.right.add(e1[1], e2[1])

    def multiply(self, e1: Pair, e2: Pair) -> Pair:
        return self.left.multiply(e1[0], e2[0]), self.right.multiply(e1[1], e2[1])

    def neg(self, e1: Pair) -> Pair:
        return self.left.neg(e1[0]), self.right.neg(e1[1])

    def mult_inv(self, e1: Pair) -> Pair | None:
        left, right = self.left.mult_inv(e1[0]), self.right.mult_inv(e1[1])
        return (left, right) if left is not None and right is not None else None

    def divides(self, e1: Pair, e2: Pair) -> Pair | None:
        left, right = self.left.divides(e1[0], e2[0]), self.right.divides(e1[1], e2[1])
        return (left, right) if left is not None and right is not None else None

    def is_finite(self) -> bool:
        return self.left.is_finite() is True and self.right.is_finite() is True

    def is_domain(self) -> bool:
        if self.left.zero == self.left.one:
            return self.right.is_domain() is True
        if self.right.zero == self.right.one:
            return self.left.is_domain() is True
        return False

    def is_field(self) -> bool:
        if self.left.zero == self.left.one:
            return self.right.is_field() is True
        if self.right.zero == self.right.one:
            return self.left.is_field() is True
        return False

    def get_random_element(self) -> Pair:
        return self.left.get_random_element(), self.right.get_random_element()

    @property
    def typst_str(self) -> str:
        return binary_label(self.left, "times", self.right)

    def __repr__(self) -> str:
        return f"({self.left}) x ({self.right})"


class ProductQuotient(ProductRing):
    """A quotient by I x J with pairs of representatives internally."""

    typst_binding = Binding.QUOTIENT
    def __init__(self, base: ProductRing, left: tuple[int, ...], right: tuple[int, ...]):
        self.ring = base
        self.left_ideal = IntegerIdeal(set(left), base.left)
        self.right_ideal = IntegerIdeal(set(right), base.right)
        super().__init__(self._factor(self.left_ideal), self._factor(self.right_ideal))
        if self.zero == self.one:
            raise ValueError("The zero ring is not available yet")

    @staticmethod
    def _factor(ideal: IntegerIdeal) -> CommUnitRing:
        if is_zero_ideal(ideal):
            return ideal.ring
        from mathematics.ring import QQ
        if isinstance(ideal.ring, QQ):
            return ZeroRing()
        return RingQuot(ideal.ring, ideal, allow_zero=True)

    def reduce_mod(self, value: Pair) -> Pair:
        def reduce_factor(factor, component):
            if factor.zero == factor.one:
                return factor.zero
            return factor.reduce_mod(component) if isinstance(factor, (RingQuot, ZZn)) else component
        return reduce_factor(self.left, value[0]), reduce_factor(self.right, value[1])

    @property
    def typst_str(self) -> str:
        return quotient_label(self.ring, f"lr(({self.left_ideal.typst_str} times {self.right_ideal.typst_str}))")

    def __repr__(self) -> str:
        return f"({self.ring})/({self.left_ideal} x {self.right_ideal})"

class CornerRing(CommUnitRing):
    """The ring eR for a central idempotent e, with identity e."""

    def __init__(self, base: CommUnitRing, e):
        self.ring = base
        self.one = e
        self.zero = base.zero

    def project(self, value):
        return self.ring.multiply(self.one, value)

    def validate_element(self, element) -> bool:
        return self.project(element) == element

    def add(self, e1, e2):
        return self.ring.add(e1, e2)

    def multiply(self, e1, e2):
        return self.ring.multiply(e1, e2)

    def neg(self, e1):
        return self.ring.neg(e1)

    def mult_inv(self, e1):
        complement = self.ring.sub(self.ring.one, self.one)
        inverse = self.ring.mult_inv(self.ring.add(e1, complement))
        return None if inverse is None else self.project(inverse)

    def divides(self, e1, e2):
        value = self.ring.divides(e1, e2)
        return None if value is None else self.project(value)

    def is_finite(self):
        return self.ring.is_finite()

    def get_random_element(self):
        return self.project(self.ring.get_random_element())

    def iter_elements(self):
        return {self.project(value) for value in self.ring.elements}

    @property
    def typst_str(self):
        return f"lr(({element_typst(self.one)})) lr(({self.ring.typst_str}))"

    def __repr__(self):
        return f"({self.one})({self.ring})"
